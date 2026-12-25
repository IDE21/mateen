"""Make a release that Mateen will accept as an update. For the maker of Mateen only.

  uv run python packaging/release.py key                       once: makes the signing key and puts its public half in Mateen
  uv run python packaging/release.py sign SETUP.exe "What is new"    writes update.json beside the installer

Then publish both files, with these names, as the GitHub release of tag v<version>.
The private key stays on your computer. Keep a second copy somewhere safe: without it no installed Mateen can ever be updated,
and whoever gets it can send a program to every instructor.
"""

import base64
import hashlib
import json
import os
import re
import sys
import tomllib
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from mateen import update

CORE = Path(__file__).resolve().parents[1]
KEY = Path.home() / ".mateen-release" / "mateen.key"
NAME = "Mateen-setup.exe"


def signed(offer: dict, key: Ed25519PrivateKey) -> bytes:
    text = json.dumps(offer, ensure_ascii=False)
    return json.dumps({"signed": text, "signature": base64.b64encode(key.sign(text.encode())).decode()}, ensure_ascii=False).encode()


def make_key(path: Path) -> str:
    """Returns the public half."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(base64.b64encode(key.private_bytes_raw()))
    except FileExistsError:
        raise SystemExit(f"There is already a key at {path}. Installed copies of Mateen know only that one.") from None
    return update.public(key)


def make_release(key: Path, setup: Path, version: str, notes: str) -> Path:
    private = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key.read_bytes()))
    data = setup.read_bytes()
    offer = {
        "version": version, "notes": notes, "url": f"{update.RELEASES}/download/v{version}/{NAME}",
        "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
    }  # fmt: skip
    reply = signed(offer, private)
    try:
        update.read(reply)
    except Exception:
        raise SystemExit("Mateen would refuse this release: the key in src/mateen/update.py is not the public half of yours.") from None
    path = setup.parent / "update.json"
    path.write_bytes(reply)
    return path


if __name__ == "__main__":
    if sys.argv[1:] == ["key"]:
        text, place = make_key(KEY), CORE / "src" / "mateen" / "update.py"
        place.write_text(re.sub(r'^KEY = ".*"$', f'KEY = "{text}"', place.read_text(encoding="utf-8"), flags=re.MULTILINE), encoding="utf-8")
        print(f"The private key is in {KEY}. Keep a second copy somewhere safe, and never share it.\nIts public half is now in {place}.")
    elif len(sys.argv) == 4 and sys.argv[1] == "sign":
        number = tomllib.loads((CORE / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        print(f"{make_release(KEY, Path(sys.argv[2]), number, sys.argv[3])} is ready for version {number}.")
    else:
        sys.exit(__doc__)
