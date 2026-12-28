"""The courses the instructor worked on: where each stands, so that Mateen can go on from there.

Kept in the settings on this computer: places and names of files, never a student and no mark.
"""

import hashlib
from pathlib import Path

from .files import stamp

MOST = 60  # courses


def sign(*about: str) -> str:
    return hashlib.sha1("|".join(about).encode()).hexdigest()[:12]


def there(place: object) -> Path | None:
    return path if isinstance(place, str) and place and (path := Path(place)).is_file() else None


def held(kept: object) -> list[dict]:
    """The entries that can be used. The settings are a file that anyone can edit."""
    return [e for e in kept if isinstance(e, dict) and isinstance(e.get("path"), str) and e["path"]][:MOST] if isinstance(kept, list) else []


def put(entries: list[dict], entry: dict, now: float) -> list[dict] | None:
    """With the entry in the place of the one it replaces. None: it is there already, just so."""
    old = next((e for e in entries if e["path"] == entry["path"]), None)
    if old and {k: v for k, v in old.items() if k != "edited"} == entry:
        return None
    return [entry | {"edited": now}, *(e for e in entries if e is not old)][:MOST]


def as_saved(path: Path | None) -> list[int] | None:
    try:
        return list(stamp(path)) if path else None
    except OSError:
        return None


def approved(entry: dict) -> bool:
    """The check is as it was when the instructor approved it."""
    return entry.get("approved") is not None and entry.get("approved") == as_saved(there(entry["path"]))


def reported(entry: dict) -> dict | None:
    """The report, when it stands in its folder and was made of the course and marks as they are now."""
    report = entry.get("report")
    if not isinstance(report, dict) or not approved(entry):
        return None
    try:
        out, outputs = Path(report["out"]), dict(report["outputs"])
        whole = bool(outputs) and all((out / name).is_file() for name in outputs)
        return report if whole and report["used"] == [as_saved(there(p)) for p in inputs(entry)] else None
    except (KeyError, TypeError, ValueError, OSError):
        return None


def inputs(entry: dict) -> list[str]:
    return [entry["path"], entry.get("grades") or "", *(p for _, p in entry.get("sections") or [])]


def told(entry: dict) -> dict:
    """What the page shows of it: names, never places."""
    here = there(entry["path"]) is not None
    step = "check" if not approved(entry) else "marks" if not reported(entry) else "done" if entry.get("signed") is True else "results"
    word = lambda key: str(entry.get(key) or "")  # noqa: E731
    left, edited = entry.get("open"), entry.get("edited")
    return {
        "id": sign(entry["path"]), "here": here, "file": Path(entry["path"]).name, "folder": Path(entry["path"]).parent.name, "title": word("title"), "code": word("code"), "section": word("section"),
        "step": step, "open": left if type(left) is int else 0, "marks": there(entry.get("grades")) is not None, "edited": edited if isinstance(edited, (int, float)) else 0,
    }  # fmt: skip
