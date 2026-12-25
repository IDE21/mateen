"""For installer-test.ps1 only: a release signed with a key made for this run, served from this computer.  update-test.py SETUP FOLDER"""

import functools
import hashlib
import http.server
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from release import signed

from mateen import update

setup, folder = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(setup.parent)))
base, key = f"http://127.0.0.1:{server.server_port}", Ed25519PrivateKey.generate()
offer = {
    "version": "9.9.9", "notes": "نسخة تجربة", "url": f"{base}/{setup.name}",
    "size": setup.stat().st_size, "sha256": hashlib.sha256(setup.read_bytes()).hexdigest(),
}  # fmt: skip
(setup.parent / "update.json").write_bytes(signed(offer, key))
(folder / "update-test.json").write_text(json.dumps({"feed": f"{base}/update.json", "key": update.public(key)}), encoding="utf-8")
server.serve_forever()
