#!/usr/bin/env python3
"""Authenticated encryption wrapper for the SQLite state snapshot.

OpenSSL encrypts with AES-256-CBC/PBKDF2; an independent HMAC-SHA256 is verified
before decryption (encrypt-then-MAC). The passphrase is supplied only via environment.
"""
import argparse
import hashlib
import hmac
import os
import subprocess
import tempfile
from pathlib import Path

MAGIC = b"PASTATE1"
ITERATIONS = 600_000


def _key():
    value = os.environ.get("DB_ENCRYPTION_KEY", "")
    if len(value) < 24:
        raise SystemExit("DB_ENCRYPTION_KEY must be at least 24 characters")
    return value


def _mac_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, ITERATIONS, dklen=32)


def encrypt(source: Path, destination: Path):
    passphrase = _key()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".state-", dir=destination.parent)
    os.close(fd)
    temp = Path(temp_name)
    try:
        subprocess.run([
            "openssl", "enc", "-aes-256-cbc", "-salt", "-pbkdf2",
            "-iter", str(ITERATIONS), "-md", "sha256",
            "-pass", "env:DB_ENCRYPTION_KEY", "-in", str(source), "-out", str(temp)
        ], check=True, env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        payload = temp.read_bytes()
        if len(payload) < 32 or payload[:8] != b"Salted__":
            raise SystemExit("OpenSSL returned an unexpected encrypted payload")
        salt = payload[8:16]
        tag = hmac.new(_mac_key(passphrase, salt), payload, hashlib.sha256).digest()
        destination.write_bytes(MAGIC + salt + tag + payload)
        os.chmod(destination, 0o600)
    finally:
        temp.unlink(missing_ok=True)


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
    fd, temp_name = tempfile.mkstemp(prefix=".state-plain-", dir=destination.parent)
    os.close(fd)
    temp = Path(temp_name)
    try:
        temp.write_bytes(payload)
        subprocess.run([
            "openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2",
            "-iter", str(ITERATIONS), "-md", "sha256",
            "-pass", "env:DB_ENCRYPTION_KEY", "-in", str(temp), "-out", str(destination)
        ], check=True, env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        os.chmod(destination, 0o600)
    finally:
        temp.unlink(missing_ok=True)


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
