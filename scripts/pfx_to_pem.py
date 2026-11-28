# /// script
# requires-python = ">=3.10"
# dependencies = ["cryptography>=42"]
# ///
"""Convert a .pfx/.p12 client certificate to an unencrypted PEM file.

Made for the McMaster-Carr API certificate, which this tool needs as PEM. Unlike
OpenSSL 3, this also reads older .pfx files that use RC2-40 encryption, without
needing OpenSSL's legacy provider.

Usage:
    uv run scripts/pfx_to_pem.py path/to/cert.pfx [-o path/to/cert.pem] [--force]

The .pfx import password is asked for interactively and is not echoed.
"""

import argparse
import getpass
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    pkcs12,
)


def pfx_to_pem(pfx_data: bytes, password: bytes | None) -> bytes:
    """Return the private key, certificate and any chain certificates as PEM."""
    key, cert, extra_certs = pkcs12.load_key_and_certificates(pfx_data, password)
    if key is None or cert is None:
        raise ValueError("the .pfx file must contain both a private key and a certificate")

    pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    pem += cert.public_bytes(Encoding.PEM)
    for extra in extra_certs:
        pem += extra.public_bytes(Encoding.PEM)
    return pem


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert a .pfx/.p12 certificate to an unencrypted PEM file."
    )
    parser.add_argument("pfx", type=Path, help="path to the .pfx or .p12 file")
    parser.add_argument(
        "-o", "--output", type=Path, help="output .pem path (default: next to the .pfx)"
    )
    parser.add_argument("--force", action="store_true", help="overwrite the output file")
    args = parser.parse_args()

    pfx_path: Path = args.pfx.expanduser()
    out_path: Path = (args.output or pfx_path.with_suffix(".pem")).expanduser()

    if not pfx_path.is_file():
        print(f"error: '{pfx_path}' not found", file=sys.stderr)
        return 1
    if out_path.exists() and not args.force:
        print(f"error: '{out_path}' already exists (use --force to overwrite)", file=sys.stderr)
        return 1

    password = getpass.getpass(".pfx import password (Enter if none): ")
    try:
        pem = pfx_to_pem(pfx_path.read_bytes(), password.encode() if password else None)
    except ValueError as e:
        print(f"error: could not read '{pfx_path}': {e}", file=sys.stderr)
        print("check the import password; it is usually not your API password", file=sys.stderr)
        return 1

    # Create the file owner-only from the start where the OS supports it (no-op on Windows).
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)

    print(f"wrote {out_path}")
    print("this file contains your private key without a password: keep it private")
    print(f"use this path for the McMaster-Carr 'cert' setting: {out_path.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
