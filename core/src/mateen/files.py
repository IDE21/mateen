"""Open the instructor's files with care, and write new ones whole or not at all."""

import os
import tempfile
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

from openpyxl import Workbook, load_workbook

MOST_BYTES = 200_000_000  # unpacked, pictures included
MOST_TEXT = 40_000_000  # of it text and cells: a real course file is far smaller

ABANDONED = 60  # seconds: saving takes far less


class TooLarge(Exception):
    """The file unpacks to more than any course file holds."""


def check_size(path: Path) -> None:
    """Office files are zip files, and a small one can unpack to more than the computer's memory."""
    with zipfile.ZipFile(path) as z:
        parts = z.infolist()
    if sum(p.file_size for p in parts) > MOST_BYTES:
        raise TooLarge
    if sum(p.file_size for p in parts if p.filename.lower().endswith((".xml", ".rels", ".vml"))) > MOST_TEXT:
        raise TooLarge


def open_book(path: Path, **how) -> Workbook:
    check_size(path)
    return load_workbook(path, **how)


def sheet_names(path: Path) -> set[str]:
    """Empty when the file is not a workbook."""
    try:
        book = open_book(path, read_only=True)
    except Exception:  # openpyxl raises many types for damaged files
        return set()
    try:
        return set(book.sheetnames)
    finally:
        book.close()


def new_file(beside: Path, name: str, kind: str = ".xlsx") -> Path:
    """name.xlsx, or name 2.xlsx: an earlier file is never replaced."""
    n, path = 1, beside / f"{name}{kind}"
    while path.exists():
        n += 1
        path = beside / f"{name} {n}{kind}"
    return path


def stamp(path: Path) -> tuple[int, int]:
    """Changes when the file is saved again."""
    s = path.stat()
    return s.st_mtime_ns, s.st_size


def _whole(path: Path, write: Callable[[Path], None], put: Callable[[Path], None]) -> None:
    for left in path.parent.glob(".mateen-*.*"):  # by a Mateen that was killed while saving; it may hold names
        try:
            if left.is_file() and time.time() - left.stat().st_mtime > ABANDONED:
                left.unlink()
        except OSError:
            pass
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".mateen-", suffix=path.suffix)
    os.close(handle)
    made = Path(name)
    try:
        write(made)
        with open(made, "rb+") as f:  # on the disk before it takes the place of anything
            os.fsync(f.fileno())
        put(made)
    finally:
        made.unlink(missing_ok=True)


def save_new(path: Path, write: Callable[[Path], None]) -> None:
    """A new file, complete from the moment it can be seen. FileExistsError: an earlier file is never replaced."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def put(made: Path) -> None:
        if os.name == "nt":
            os.rename(made, path)  # refuses an existing file
            return
        try:
            os.link(made, path)  # refuses an existing file
        except FileExistsError:
            raise
        except OSError:  # a USB stick without links
            if path.exists():
                raise FileExistsError(path) from None
            os.replace(made, path)

    if path.exists():
        raise FileExistsError(path)
    _whole(path, write, put)


def save_over(path: Path, write: Callable[[Path], None]) -> None:
    """Put the whole new file in place, or leave the old one."""
    path = Path(path)
    mode = path.stat().st_mode & 0o777

    def put(made: Path) -> None:
        made.chmod(mode)  # mkstemp makes a file that only its owner can read
        os.replace(made, path)

    _whole(path, write, put)


def save_own(path: Path, write: Callable[[Path], None]) -> None:
    """A file for Mateen itself, whole or not at all. Only this user can read it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _whole(path, write, lambda made: os.replace(made, path))


def keep(saved: tuple[Path, tuple[int, int]] | None, folder: Path, name: str, write: Callable[[Path], None]) -> tuple[Path, tuple[int, int]]:
    """Save again what Mateen saved before, or in a new file when someone changed that one. PermissionError: it is open in Excel."""
    path, seen = saved or (None, None)
    if path and (path.parent / f"~${path.name}").exists():
        raise PermissionError
    if not path or path.exists() and stamp(path) != seen:
        path = new_file(folder, name)
    (save_over if path.exists() else save_new)(path, write)
    return path, stamp(path)
