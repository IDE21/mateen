"""Look for a new version of Mateen, if the instructor allowed it, and take only one that Mateen's maker signed.

The question sends nothing: it reads one public file, the same for everyone. Whoever takes over the site still cannot
give Mateen a program to run, because the key that signs is not there.
"""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

RELEASES = "https://github.com/IDE21/mateen/releases"
PAGE = f"{RELEASES}/latest"  # for people
FEED = f"{RELEASES}/latest/download/update.json"
# Made by "packaging/release.py key". Empty: this Mateen looks for no updates.
KEY = "PiBmu+JZeCi0P8aTPqfpYNP3e4DgN+IrQ0xY4HvgHHs="
LIMIT = 100_000  # characters in the file that tells of a new version

try:
    VERSION = version("mateen")
except PackageNotFoundError:
    VERSION = "0"


@dataclass(frozen=True)
class Offer:
    version: str
    notes: str
    url: str
    size: int
    sha256: str


def possible() -> bool:
    """Whether this Mateen can tell of a new version: the program for Windows or for the Mac, and not the source code."""
    return bool(KEY) and sys.platform in ("win32", "darwin") and bool(getattr(sys, "frozen", False))


def installs() -> bool:
    """Only the installed Windows program can replace itself. On a Mac the instructor fetches the new one."""
    return possible() and sys.platform == "win32"


def public(key) -> str:
    """The half of a private key that goes into Mateen."""
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()


def _parts(text: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d{1,5}(\.\d{1,5}){1,3}", text):
        raise ValueError(text)
    numbers = [int(n) for n in text.split(".")]
    return tuple(numbers + [0] * (4 - len(numbers)))


def read(reply: bytes) -> Offer:
    """The offer in update.json. Raises an error unless it was signed with Mateen's key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    outer = json.loads(reply)
    signed = outer["signed"].encode()
    Ed25519PublicKey.from_public_bytes(base64.b64decode(KEY)).verify(base64.b64decode(outer["signature"]), signed)
    inner = json.loads(signed)
    offer = Offer(**{name: inner[name] for name in Offer.__dataclass_fields__})
    _parts(offer.version)
    if not all(isinstance(t, str) for t in (offer.notes, offer.url, offer.sha256)) or type(offer.size) is not int:
        raise ValueError("not an offer")
    return offer


def newest(mine: str) -> Offer | None:
    """A version after this one. Any trouble is no offer: an instructor at work is not told that a site was down."""
    try:
        with urllib.request.urlopen(FEED, timeout=15) as reply:
            offer = read(reply.read(LIMIT))
        return offer if _parts(offer.version) > _parts(mine) else None
    except Exception:
        return None


def start(setup: Path, offer: Offer) -> None:
    """Run the installer. It waits until this Mateen has ended, replaces it, and opens the new one."""
    with setup.open("rb") as f:  # it lay on the disk since it was checked
        if hashlib.file_digest(f, "sha256").hexdigest() != offer.sha256:
            return
    # The new Mateen is opened by the installer, and must not take itself for a part of this one.
    subprocess.Popen([str(setup), "/SILENT", "/NORESTART", "/update=yes"], env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
