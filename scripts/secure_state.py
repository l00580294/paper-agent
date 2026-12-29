#!/usr/bin/env python3
"""Compress and authenticate-encrypt the SQLite state snapshot.

SQLite WAL is checkpointed before snapshotting. The database is gzip-compressed, then
encrypted with OpenSSL AES-256-CBC/PBKDF2 and authenticated with HMAC-SHA256 (encrypt-then-MAC).
The MAC key is derived independently with domain separation from the AES key.
The passphrase is supplied only via environment.
"""
import argparse
import gzip
import hashlib
import hmac
import os
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

MAGIC = b"PASTATE1"
ITERATIONS = 600_000
MAX_GIT_BLOB_BYTES = 95 * 1024 * 1024


def _key():
    value = os.environ.get("DB_ENCRYPTION_KEY", "")
    if len(value) < 24:
        raise SystemExit("DB_ENCRYPTION_KEY must be at least 24 characters")
    return value


def _mac_key(passphrase: str, salt: bytes) -> bytes:
    # Domain separation is essential: never reuse the AES encryption key as the HMAC key.
    return hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode("utf-8"), b"paper-agent-state-hmac-v1:" + salt,
        ITERATIONS, dklen=32
    )


def _checkpoint_sqlite(source: Path):
    with source.open("rb") as f:
        if f.read(16) != b"SQLite format 3\\x00":
            raise SystemExit("Input is not a valid SQLite database; refusing to snapshot it")
    conn = sqlite3.connect(str(source), timeout=30)
    try:
        result = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if result and result[0] != 0:
            raise SystemExit(f"SQLite WAL checkpoint is busy; refusing incomplete snapshot: {result}")
        check = conn.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise SystemExit(f"SQLite integrity check failed before snapshot: {check}")
    finally:
        conn.close()


def encrypt(source: Path, destination: Path):
    passphrase = _key()
    _checkpoint_sqlite(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, compressed_name = tempfile.mkstemp(prefix=".state-gzip-", dir=destination.parent)
    os.close(fd)
    compressed = Path(compressed_name)
    fd, encrypted_name = tempfile.mkstemp(prefix=".state-cipher-", dir=destination.parent)
    os.close(fd)
    encrypted = Path(encrypted_name)
    fd, output_name = tempfile.mkstemp(prefix=".state-final-", dir=destination.parent)
    os.close(fd)
    output = Path(output_name)
    try:
        with source.open("rb") as src, compressed.open("wb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=6, mtime=0) as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
        subprocess.run([
            "openssl", "enc", "-aes-256-cbc", "-salt", "-pbkdf2",
            "-iter", str(ITERATIONS), "-md", "sha256",
            "-pass", "env:DB_ENCRYPTION_KEY", "-in", str(compressed), "-out", str(encrypted)
        ], check=True, env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        payload = encrypted.read_bytes()
        if len(payload) < 32 or payload[:8] != b"Salted__":
            raise SystemExit("OpenSSL returned an unexpected encrypted payload")
        salt = payload[8:16]
        tag = hmac.new(_mac_key(passphrase, salt), payload, hashlib.sha256).digest()
        with output.open("wb") as f:
            f.write(MAGIC + salt + tag + payload)
        if output.stat().st_size > MAX_GIT_BLOB_BYTES:
            raise SystemExit(f"Encrypted database is {output.stat().st_size:,} bytes; GitHub's 100 MB file limit is too close. Reduce retained paper full text or move state storage.")
        os.chmod(output, 0o600)
        os.replace(output, destination)
    finally:
        compressed.unlink(missing_ok=True)
        encrypted.unlink(missing_ok=True)
        output.unlink(missing_ok=True)


def decrypt(source: Path, destination: Path):
    passphrase = _key()
    blob = source.read_bytes()
    if len(blob) < len(MAGIC) + 8 + 32 + 32 or blob[:8] != MAGIC:
        raise SystemExit("Invalid encrypted state file format")
    salt, tag, payload = blob[8:16], blob[16:48], blob[48:]
    if payload[:8] != b"Salted__" or payload[8:16] != salt:
        raise SystemExit("Encrypted state salt/header mismatch")
    expected = hmac.new(_mac_key(passphrase, salt), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise SystemExit("Encrypted state authentication failed: wrong key or modified snapshot")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, cipher_name = tempfile.mkstemp(prefix=".state-cipher-", dir=destination.parent)
    os.close(fd)
    cipher = Path(cipher_name)
    fd, compressed_name = tempfile.mkstemp(prefix=".state-gzip-", dir=destination.parent)
    os.close(fd)
    compressed = Path(compressed_name)
    fd, output_name = tempfile.mkstemp(prefix=".state-plain-", dir=destination.parent)
    os.close(fd)
    output = Path(output_name)
    try:
        cipher.write_bytes(payload)
        subprocess.run([
            "openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2",
            "-iter", str(ITERATIONS), "-md", "sha256",
            "-pass", "env:DB_ENCRYPTION_KEY", "-in", str(cipher), "-out", str(compressed)
        ], check=True, env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with gzip.open(compressed, "rb") as src, output.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
        os.chmod(output, 0o600)
        os.replace(output, destination)
    finally:
        cipher.unlink(missing_ok=True)
        compressed.unlink(missing_ok=True)
        output.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("encrypt", "decrypt"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.action == "encrypt":
        encrypt(args.input, args.output)
    else:
        decrypt(args.input, args.output)


if __name__ == "__main__":
    main()
