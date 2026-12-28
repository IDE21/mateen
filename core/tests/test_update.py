"""A new version: told only with permission, and taken only if it was signed."""

import hashlib
import importlib.util
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from mateen import fetch, update
from mateen.app import App
from mateen.update import Offer, newest, public

SETUP = b"MZ" + bytes(5000)
spec = importlib.util.spec_from_file_location("release", Path(__file__).parents[1] / "packaging" / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


@pytest.fixture
def site(tmp_path, monkeypatch):
    class Reply(BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.asked.append((self.path, dict(self.headers)))
            body = self.server.files.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Reply)
    s.asked, s.key, base = [], Ed25519PrivateKey.generate(), f"http://127.0.0.1:{s.server_port}"
    s.offer = {"version": "9.0.0", "notes": "أسرع", "url": f"{base}/setup", "size": len(SETUP), "sha256": hashlib.sha256(SETUP).hexdigest()}
    s.files = {"/update.json": release.signed(s.offer, s.key), "/setup": SETUP}
    threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True).start()
    monkeypatch.setattr(update, "FEED", f"{base}/update.json")
    monkeypatch.setattr(update, "KEY", public(s.key))
    monkeypatch.setattr(fetch, "WAIT", 0.01)
    monkeypatch.setattr(fetch, "SPARE", 0)
    yield s
    s.shutdown()
    s.server_close()


def test_a_newer_version_is_found(site):
    assert newest("0.1.0") == Offer(**site.offer)


@pytest.mark.parametrize("mine", ["9.0.0", "9.0.1", "10.0"])
def test_the_same_or_an_older_version_is_not_offered(site, mine):
    assert newest(mine) is None


def test_versions_are_numbers_not_text(site):
    site.files["/update.json"] = release.signed(site.offer | {"version": "0.10.0"}, site.key)
    assert newest("0.9.0") and newest("0.10.0") is None


def tampered(site):
    doc = json.loads(site.files["/update.json"])
    return json.dumps(doc | {"signed": doc["signed"].replace("9.0.0", "9.0.1")}).encode()


@pytest.mark.parametrize("reply", [
    None, b"", b"<html>Sign in</html>", b"[]", b'{"signed": 1}', b"{}", b"x" * 200_000,
    lambda s: release.signed(s.offer, Ed25519PrivateKey.generate()), tampered,
    lambda s: release.signed({"version": "9.0.0"}, s.key), lambda s: release.signed(s.offer | {"version": "new"}, s.key),
    lambda s: release.signed(s.offer | {"version": "../../9"}, s.key), lambda s: release.signed(s.offer | {"size": "1"}, s.key),
])  # fmt: skip
def test_anything_else_is_no_offer(site, reply):
    site.files["/update.json"] = reply(site) if callable(reply) else reply
    assert newest("0.1.0") is None


def test_no_key_or_no_network_is_no_offer(site, monkeypatch):
    monkeypatch.setattr(update, "FEED", "http://127.0.0.1:9/update.json")
    assert newest("0.1.0") is None
    monkeypatch.setattr(update, "KEY", "")
    assert not update.possible()


# --- From the window


@pytest.fixture
def window(site, tmp_path, monkeypatch):
    monkeypatch.setattr(update, "possible", lambda: True)
    monkeypatch.setattr(update, "installs", lambda: True)
    monkeypatch.setattr(update, "VERSION", "0.1.0")
    made = []

    def make():
        app = App(memory=tmp_path / "settings.json")
        app._quit = lambda: made.append("quit")
        app._look_for_update()
        return app

    make.made = made
    return make


def until(app, test):
    end = time.monotonic() + 10
    while not test(app.status()["update"]):
        assert time.monotonic() < end, app.status()["update"]
        time.sleep(0.01)
    return app.status()["update"]


def test_nothing_is_asked_of_the_network_without_permission(window, site):
    app = window()
    assert app.status()["update"] == {"version": "0.1.0", "able": True, "installs": True, "ask": True, "on": False, "new": "", "notes": "", "done": 0, "all": 0, "state": "", "trouble": ""}
    app.look_for_updates(False)
    time.sleep(0.1)
    assert not site.asked and not app.status()["update"]["ask"]
    window()
    time.sleep(0.1)
    assert not site.asked  # the answer is kept


def test_with_permission_it_is_told_now_and_at_the_next_opening(window, site):
    app = window()
    app.look_for_updates(True)
    assert until(app, lambda u: u["new"])["new"] == "9.0.0"
    assert until(window(), lambda u: u["new"])["notes"] == "أسرع"
    sent = repr(site.asked)
    assert "0.1.0" not in sent and "settings" not in sent  # not even which version this is
    app.look_for_updates(False)
    assert app.status()["update"]["new"] == ""


def test_the_update_is_fetched_checked_and_run_after_mateen_ends(window, tmp_path, monkeypatch):
    run = []
    monkeypatch.setattr(update.subprocess, "Popen", lambda command, **k: run.append(command))
    app = window()
    app.look_for_updates(True)
    until(app, lambda u: u["new"])
    app.update()
    until(app, lambda u: u["state"] == "ready")
    assert window.made == ["quit"] and not run
    app._close()
    app._start_update()
    assert Path(run[0][0]).read_bytes() == SETUP and Path(run[0][0]).name == "Mateen-setup-9.0.0.exe"
    assert "/SILENT" in run[0] and "/update=yes" in run[0]


def test_a_setup_changed_after_the_check_is_not_run(window, monkeypatch):
    run = []
    monkeypatch.setattr(update.subprocess, "Popen", lambda command, **k: run.append(command))
    app = window()
    app.look_for_updates(True)
    until(app, lambda u: u["new"])
    app.update()
    until(app, lambda u: u["state"] == "ready")
    app._update_file.write_bytes(b"MZ" + bytes(4999) + b"!")
    app._start_update()
    assert not run


def test_a_setup_that_is_not_the_signed_one(window, site):
    site.files["/setup"] = SETUP[:-1] + b"!"
    app = window()
    app.look_for_updates(True)
    until(app, lambda u: u["new"])
    app.update()
    assert "not the expected" in until(app, lambda u: u["trouble"])["trouble"] and not window.made


def test_no_update_in_the_middle_of_work(window, site):
    app = window()
    app.look_for_updates(True)
    until(app, lambda u: u["new"])
    app._phase = "working"
    app.update()
    assert app.status()["update"]["state"] == "" and [p for p, _ in site.asked] == ["/update.json"]


def test_the_old_setup_is_cleared_after_the_update(window, tmp_path, monkeypatch):
    monkeypatch.setattr(update, "VERSION", "9.0.0")
    old = tmp_path / "update" / "Mateen-setup-9.0.0.exe"
    old.parent.mkdir()
    old.write_bytes(SETUP)
    window()
    assert not old.exists()


# --- On a Mac: told of it, and it is fetched by hand


@pytest.mark.parametrize("system, frozen, told, alone", [
    ("win32", True, True, True), ("darwin", True, True, False), ("linux", True, False, False), ("darwin", False, False, False), ("win32", False, False, False),
])  # fmt: skip
def test_who_is_told_and_who_can_replace_itself(monkeypatch, system, frozen, told, alone):
    monkeypatch.setattr(update.sys, "platform", system)
    monkeypatch.setattr(update.sys, "frozen", frozen, raising=False)
    assert (update.possible(), update.installs()) == (told, alone)


def test_on_a_mac_the_button_opens_the_page_and_fetches_nothing(window, site, monkeypatch):
    opened = []
    monkeypatch.setattr(update, "installs", lambda: False)
    monkeypatch.setattr("mateen.app.webbrowser.open", opened.append)
    app = window()
    app.update()
    assert not opened  # nothing new is known yet
    app.look_for_updates(True)
    until(app, lambda u: u["new"])
    app._phase = "working"  # a page in the browser does not disturb the work
    said = app.update()["update"]
    assert opened == ["https://github.com/IDE21/mateen/releases/latest"]  # ours, not an address from the file
    assert said["state"] == "" and not said["installs"] and not window.made and [p for p, _ in site.asked] == ["/update.json"]


# --- Making a release


def test_a_release_is_what_mateen_accepts(site, tmp_path, monkeypatch):
    key = tmp_path / "keys" / "mateen.key"
    text = release.make_key(key)
    monkeypatch.setattr(update, "KEY", text)
    setup = tmp_path / "Mateen-setup.exe"
    setup.write_bytes(SETUP)
    site.files["/update.json"] = release.make_release(key, setup, "3.0.0", "جديد").read_bytes()
    offer = newest("0.1.0")
    assert (offer.version, offer.notes, offer.size) == ("3.0.0", "جديد", len(SETUP)) and offer.url.endswith("/v3.0.0/Mateen-setup.exe")
    with pytest.raises(SystemExit, match="already"):
        release.make_key(key)  # a lost key means no update ever reaches anyone
    monkeypatch.setattr(update, "KEY", public(Ed25519PrivateKey.generate()))
    with pytest.raises(SystemExit, match="would refuse"):
        release.make_release(key, setup, "3.0.0", "")
