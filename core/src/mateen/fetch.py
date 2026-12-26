"""Get the model files, once, when the instructor asks for it.

This is the only place where Mateen reaches another computer. It asks for one public file and sends nothing about the course.
"""

import errno
import hashlib
import http.client
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

# The model Mateen is measured with (Apache-2.0). A fixed version: a file that is not exactly this one is refused.
URL = "https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/8d43d974efc48399cb58957ad49c8b26bf5a109c/Qwen3.5-4B-Q4_K_M.gguf"
NAME = "Qwen3.5-4B-Q4_K_M.gguf"
SIZE = 3032091584
SHA256 = "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14"

# For reading handwriting (Apache-2.0): the eyes of the model above, then the reader made for Arabic and its eyes.
READERS = (
    ("https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/mmproj-BF16.gguf",
     "Qwen3.5-4B-mmproj-BF16.gguf", 675569344, "302b92d565080b9cc0281186979ae75a7429ec23d14f6f7607a035539b21f3a6"),
    ("https://huggingface.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF/resolve/65f1372ac46f891145b453606af0659fd87e5913/nuqta-ocr-0.8b-Q8_0.gguf",
     "nuqta-ocr-0.8b-Q8_0.gguf", 872607744, "9e668a31aaaa0262134737262298d53f8240f390004f5ff72270334acc90532c"),
    ("https://huggingface.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF/resolve/65f1372ac46f891145b453606af0659fd87e5913/nuqta-ocr-0.8b-mmproj-f16.gguf",
     "nuqta-ocr-0.8b-mmproj-f16.gguf", 204986688, "ca24aaf3a572147676411ba661f754eeadb66aa1daf8d133dc001e556370ed41"),
)  # fmt: skip

SPARE = 10**9  # left free on the disk for everything else
TRIES = 6  # in a row that bring nothing
WAIT = 2  # seconds before the second try, then twice as long each time
SILENCE = 30  # seconds without a byte
PIECE = 1 << 20


class FetchError(Exception):
    pass


class Fetch:
    """run() returns the file. What came before a stop or a lost connection is kept in a .part file, and the next run goes on from there."""

    def __init__(self, folder: Path, url: str = URL, name: str = NAME, size: int = SIZE, sha256: str = SHA256):
        self.folder, self.url, self.size, self.sha256 = Path(folder), url, size, sha256
        self.path = self.folder / name
        self.part = self.folder / f"{name}.part"
        self.checking = False
        self.done = self._have()
        self._stop = threading.Event()
        self._file = None

    def ready(self) -> bool:
        """Only a file that was checked has this name."""
        return self.path.is_file() and self.path.stat().st_size == self.size

    def stop(self) -> None:
        self._stop.set()
        if self._file:  # its reader may wait for the network a while longer, and Windows does not rename an open file
            self._file.close()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def _have(self) -> int:
        try:
            return self.part.stat().st_size
        except OSError:
            return 0

    def run(self) -> Path | None:
        """None: it was stopped."""
        if self.ready():
            self.done = self.size
            return self.path
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if self._have() > self.size:
                self.part.unlink()
            self.done = self._have()
            need = self.size - self.done + SPARE
            if shutil.disk_usage(self.folder).free < need:
                raise FetchError(f"Not enough free space for the model: {need / 1e9:.1f} GB are needed.")
            if not self._all():
                return None
            self.checking = True
            with self.part.open("rb") as f:
                found = hashlib.file_digest(f, "sha256").hexdigest()
            if found != self.sha256:
                self.part.unlink()
                self.done = 0
                raise FetchError("The file that came is not the expected model, so it was not kept.")
            self._name()
        except OSError as e:
            raise FetchError(f"The model could not be saved: {e.strerror}") from None
        finally:
            self.checking = False
        return self.path

    def _name(self) -> None:
        for _ in range(20):  # an antivirus may be reading the new file
            try:
                return os.replace(self.part, self.path)
            except PermissionError:
                time.sleep(WAIT / 2)
        os.replace(self.part, self.path)

    def _all(self) -> bool:
        failed = 0
        while self.done < self.size:
            before = self.done
            try:
                self._some()
            except urllib.error.HTTPError as e:
                if e.code < 500 and e.code not in (408, 429):
                    raise FetchError(f"The network or the site did not give the model file ({e.code}).") from None
            except _Lost:
                pass
            if self.stopped:
                return False
            if self.done < self.size:
                failed = 0 if self.done > before else failed + 1
                if failed == TRIES:
                    raise FetchError("The connection to the model's site was lost.")
                if self._stop.wait(WAIT * 2**failed):
                    return False
        return True

    def _some(self) -> None:
        """One connection, for as long as it lasts."""
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={self.done}-"} if self.done else {})
        try:
            reply = urllib.request.urlopen(request, timeout=SILENCE)
        except urllib.error.HTTPError:
            raise
        except (OSError, http.client.HTTPException):
            raise _Lost from None
        with reply:
            goes_on = reply.status == 206 and reply.headers.get("Content-Range", "").startswith(f"bytes {self.done}-")
            coming = int(reply.headers.get("Content-Length") or 0)
            if coming != self.size - (self.done if goes_on else 0):  # a page of the network, asking to sign in
                raise FetchError("The network or the site did not give the model file (another page came).")
            with self.part.open("ab" if goes_on else "wb", buffering=0) as f:
                self._file = f
                if not goes_on:
                    self.done = 0
                while self.done < self.size:
                    try:
                        piece = reply.read1(PIECE)
                    except (OSError, http.client.HTTPException):
                        raise _Lost from None
                    if not piece or self.stopped:
                        return
                    try:
                        if os.fstat(f.fileno()).st_size != self.done:
                            raise FetchError("The model is already being fetched in another window.")
                        written = f.write(piece)
                    except ValueError:  # closed by stop
                        return
                    self.done += written
                    if written < len(piece):
                        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


class Bundle:
    """Several files, one after the other, shown as one."""

    def __init__(self, parts: list[Fetch]):
        self.parts = parts
        self.size = sum(p.size for p in parts)
        self.stopped = False

    @property
    def done(self) -> int:
        return sum(p.size if p.ready() else p.done for p in self.parts)

    @property
    def checking(self) -> bool:
        return any(p.checking for p in self.parts)

    def ready(self) -> bool:
        return all(p.ready() for p in self.parts)

    def stop(self) -> None:
        self.stopped = True
        for p in self.parts:
            p.stop()

    def run(self) -> bool:
        """False: it was stopped."""
        folder = next((f for f in (self.parts[0].folder, *self.parts[0].folder.parents) if f.is_dir()), Path())
        need = self.size - self.done + SPARE
        if not self.ready() and shutil.disk_usage(folder).free < need:
            raise FetchError(f"Not enough free space for the model: {need / 1e9:.1f} GB are needed.")
        return all(not self.stopped and p.run() is not None for p in self.parts)


def readers(folder: Path) -> Bundle:
    return Bundle([Fetch(folder, *part) for part in READERS])


class _Lost(Exception):
    pass
