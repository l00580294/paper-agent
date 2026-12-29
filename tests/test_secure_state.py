import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "secure_state.py"


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_round_trip(tmp_path):
    source = tmp_path / "source.db"
    encrypted = tmp_path / "state.enc"
    restored = tmp_path / "restored.db"
    source.write_bytes(b"SQLite-like test payload\x00with binary bytes")
    env = {**os.environ, "DB_ENCRYPTION_KEY": "test-key-that-is-at-least-24-chars"}
    subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source),
                    "--output", str(encrypted)], check=True, env=env)
    assert source.read_bytes() not in encrypted.read_bytes()
    subprocess.run([sys.executable, str(SCRIPT), "decrypt", "--input", str(encrypted),
                    "--output", str(restored)], check=True, env=env)
    assert restored.read_bytes() == source.read_bytes()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="OpenSSL is required")
def test_secure_state_rejects_tampering_before_decrypt(tmp_path):
    source = tmp_path / "source.db"
    encrypted = tmp_path / "state.enc"
    restored = tmp_path / "restored.db"
    source.write_bytes(b"database")
    env = {**os.environ, "DB_ENCRYPTION_KEY": "test-key-that-is-at-least-24-chars"}
    subprocess.run([sys.executable, str(SCRIPT), "encrypt", "--input", str(source),
                    "--output", str(encrypted)], check=True, env=env)
    blob = bytearray(encrypted.read_bytes())
    blob[-1] ^= 0x01
    encrypted.write_bytes(blob)
    result = subprocess.run([sys.executable, str(SCRIPT), "decrypt", "--input", str(encrypted),
                             "--output", str(restored)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "authentication failed" in result.stderr
    assert not restored.exists()
