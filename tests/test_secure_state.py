import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "secure_state.py"
KEY = "test-key-that-is-at-least-24-chars"


def make_db(path: Path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE papers (id INTEGER PRIMARY KEY, title TEXT)")
    conn.execute("INSERT INTO papers(title) VALUES ('private paper metadata')")
    conn.commit()
    conn.close()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_round_trip(tmp_path):
    source, encrypted, restored = tmp_path / "source.db", tmp_path / "state.enc", tmp_path / "restored.db"
    make_db(source)
    env = {**os.environ, "DB_ENCRYPTION_KEY": KEY}
    subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source), "--output", str(encrypted)],
                   check=True, env=env)
    assert b"private paper metadata" not in encrypted.read_bytes()
    subprocess.run([sys.executable, str(SCRIPT), "decrypt", "--input", str(encrypted), "--output", str(restored)],
                   check=True, env=env)
    conn = sqlite3.connect(restored)
    assert conn.execute("SELECT title FROM papers").fetchone()[0] == "private paper metadata"
    conn.close()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_rejects_tampering_before_decrypt(tmp_path):
    source, encrypted, restored = tmp_path / "source.db", tmp_path / "state.enc", tmp_path / "restored.db"
    make_db(source)
    env = {**os.environ, "DB_ENCRYPTION_KEY": KEY}
    subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source), "--output", str(encrypted)],
                   check=True, env=env)
    blob = bytearray(encrypted.read_bytes())
    blob[-1] ^= 0x01
    encrypted.write_bytes(blob)
    result = subprocess.run([sys.executable, str(SCRIPT), "decrypt", "--input", str(encrypted), "--output", str(restored)],
                            env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "authentication failed" in result.stderr
    assert not restored.exists()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_rejects_wrong_key(tmp_path):
    source, encrypted, restored = tmp_path / "source.db", tmp_path / "state.enc", tmp_path / "restored.db"
    make_db(source)
    good = {**os.environ, "DB_ENCRYPTION_KEY": KEY}
    bad = {**os.environ, "DB_ENCRYPTION_KEY": "different-key-that-is-also-long-enough"}
    subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source), "--output", str(encrypted)],
                   check=True, env=good)
    result = subprocess.run([sys.executable, str(SCRIPT), "decrypt", "--input", str(encrypted), "--output", str(restored)],
                            env=bad, capture_output=True, text=True)
    assert result.returncode != 0
    assert "authentication failed" in result.stderr
    assert not restored.exists()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_rejects_non_sqlite_input(tmp_path):
    source, encrypted = tmp_path / "not-a-db", tmp_path / "state.enc"
    source.write_text("not a database")
    env = {**os.environ, "DB_ENCRYPTION_KEY": KEY}
    result = subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source), "--output", str(encrypted)],
                            env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "not a valid SQLite database" in result.stderr
    assert not encrypted.exists()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_checkpoints_sqlite_wal_before_encrypting(tmp_path):
    source, encrypted, restored = tmp_path / "live.db", tmp_path / "state.enc", tmp_path / "restored.db"
    conn = sqlite3.connect(source)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE papers (id INTEGER PRIMARY KEY, title TEXT)")
    conn.execute("INSERT INTO papers(title) VALUES ('latest committed paper')")
    conn.commit()
    assert Path(str(source) + "-wal").exists()
    env = {**os.environ, "DB_ENCRYPTION_KEY": KEY}
    subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source), "--output", str(encrypted)],
                   check=True, env=env)
    conn.close()
    subprocess.run([sys.executable, str(SCRIPT), "decrypt", "--input", str(encrypted), "--output", str(restored)],
                   check=True, env=env)
    check = sqlite3.connect(restored)
    assert check.execute("SELECT title FROM papers").fetchone()[0] == "latest committed paper"
    check.close()
