"""Getting the model file, from a server on this computer that behaves badly in the ways the internet does."""

import json
import hashlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mateen import fetch
from mateen.app import App
from mateen.fetch import Fetch, FetchError

DATA = bytes(range(256)) * 12000  # 3 MB


@pytest.fixture
def server():
    class Reply(BaseHTTPRequestHandler):
        def do_GET(self):
            s, begin = self.server, 0
            s.asked.append(self.headers.get("Range"))
            if s.mode == "refuse":
                return self.send_error(403)
            body = b"<html>Sign in to the network</html>" if s.mode == "sign-in" else s.data
            if s.asked[-1] and s.mode not in ("whole", "sign-in"):
                begin = int(s.asked[-1].removeprefix("bytes=").rstrip("-"))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {begin}-{len(body) - 1}/{len(body)}")
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(len(body) - begin))
            self.end_headers()
            end = len(body)
            if s.cuts:
                s.cuts -= 1
                end = begin + 1_000_000
            try:
                self.wfile.write(body[begin:end])
                if s.mode == "hang":
                    s.free.wait(20)
            except OSError:
                pass

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Reply)
    s.data, s.mode, s.cuts, s.asked, s.free = DATA, "", 0, [], threading.Event()
    threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True).start()
    yield s
    s.free.set()
    s.shutdown()
    s.server_close()


@pytest.fixture
def get(server, tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "WAIT", 0.01)
    monkeypatch.setattr(fetch, "SPARE", 0)
    return lambda **k: Fetch(
        tmp_path / "ملفات" / "model",
        **{"url": f"http://127.0.0.1:{server.server_port}/m", "name": "m.gguf", "size": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest()} | k,
    )


def parts(f):
    return sorted(p.name for p in f.folder.iterdir()) if f.folder.is_dir() else []


def test_the_file_arrives_whole(get, server):
    f = get()
    assert f.run().read_bytes() == DATA
    assert parts(f) == ["m.gguf"] and f.done == len(DATA)
    assert get().run() == f.path and len(server.asked) == 1  # there already


def test_a_lost_connection_goes_on_where_it_stopped(get, server):
    server.cuts = 2
    assert get().run().read_bytes() == DATA
    assert server.asked == [None, "bytes=1000000-", "bytes=2000000-"]


def test_the_next_day_goes_on_where_it_stopped(get, server):
    f = get()
    f.folder.mkdir(parents=True)
    f.part.write_bytes(DATA[:700])
    assert get().done == 700
    assert get().run().read_bytes() == DATA and server.asked == ["bytes=700-"]


def test_a_server_that_only_sends_the_whole_file(get, server):
    f = get()
    f.folder.mkdir(parents=True)
    f.part.write_bytes(DATA[:700])
    server.mode = "whole"
    assert f.run().read_bytes() == DATA


def test_a_file_that_is_not_the_expected_one_is_not_kept(get):
    f = get(sha256="0" * 64)
    with pytest.raises(FetchError, match="not the expected"):
        f.run()
    assert parts(f) == []


@pytest.mark.parametrize("mode", ["refuse", "sign-in"])
def test_a_network_that_does_not_let_it_through(get, server, mode):
    f = get()
    f.folder.mkdir(parents=True)
    f.part.write_bytes(DATA[:700])
    server.mode = mode
    with pytest.raises(FetchError, match="did not give"):
        f.run()
    assert f.part.read_bytes() == DATA[:700]  # what came before is not lost


def test_a_stop_lets_go_of_the_file_at_once(get, server):
    """Windows does not rename a file that is still open, and the connection can stay silent for half a minute."""
    server.mode, server.cuts = "hang", 1
    f = get()
    t = threading.Thread(target=f.run)
    t.start()
    while f.done < 1_000_000:
        time.sleep(0.01)
    f.stop()
    assert f._file.closed and t.is_alive()
    server.free.set()
    t.join(20)
    assert f.part.stat().st_size == 1_000_000


def test_a_file_held_for_a_moment_is_still_saved(get, monkeypatch):
    real, tries = fetch.os.replace, []

    def replace(a, b):  # as when an antivirus is reading the new file
        tries.append(a)
        if len(tries) < 3:
            raise PermissionError(13, "in use")
        real(a, b)

    monkeypatch.setattr(fetch.os, "replace", replace)
    assert get().run().read_bytes() == DATA


def test_no_connection(get):
    with pytest.raises(FetchError, match="connection"):
        get(url="http://127.0.0.1:9/m").run()


def test_a_full_disk_is_said_before_anything_is_fetched(get, server, monkeypatch):
    monkeypatch.setattr(fetch, "SPARE", 10**18)
    with pytest.raises(FetchError, match="free space"):
        get().run()
    assert not server.asked


def test_two_windows_do_not_write_into_one_file(get, server):
    server.mode, server.cuts = "hang", 1
    f = get()
    seen = []
    t = threading.Thread(target=lambda: seen.append(pytest.raises(FetchError, f.run)))
    t.start()
    while f.done < 1_000_000:
        time.sleep(0.01)
    with f.part.open("ab") as other:
        other.write(b"x")
    server.mode, server.cuts = "", 0
    server.free.set()
    t.join(20)
    assert "another window" in str(seen[0].value)


# --- From the window


@pytest.fixture
def window(get, tmp_path, monkeypatch):
    monkeypatch.setattr("mateen.app.Fetch", lambda folder: get())
    app = App(memory=tmp_path / "settings.json")
    yield app
    app._close()


def wait(app, test):
    end = time.monotonic() + 20
    while not test(app.status()):
        assert time.monotonic() < end, app.status()["getting"]
        time.sleep(0.01)
    return app.status()


def test_making_the_program_fetches_nothing(window, server):
    window.status()
    assert not server.asked and window.status()["getting"] == {"state": "", "done": 0, "all": len(DATA), "trouble": "", "alone": False}


def test_the_button_brings_the_model_and_it_is_remembered(window, tmp_path):
    window.get_model()
    status = wait(window, lambda s: "model" in s["files"])
    assert status["files"]["model"] == "m.gguf" and status["getting"]["state"] == ""
    assert str(tmp_path) not in repr(status)
    (tmp_path / "settings.json").unlink()
    assert App(memory=tmp_path / "settings.json").status()["files"] == {"model": "m.gguf"}  # settings lost, model kept


def test_stopping_keeps_what_came(window, server):
    server.mode, server.cuts = "hang", 1
    window.get_model()
    wait(window, lambda s: s["getting"]["done"] >= 1_000_000)
    begun = time.monotonic()
    window.stop_getting()
    status = wait(window, lambda s: s["getting"]["state"] == "")
    assert time.monotonic() - begun < 5 and status["getting"] == {"state": "", "done": 1_000_000, "all": len(DATA), "trouble": "", "alone": False}
    server.mode = ""
    window.get_model()
    wait(window, lambda s: "model" in s["files"])


def test_trouble_is_told_and_the_button_works_again(window, server):
    server.mode = "refuse"
    window.get_model()
    assert "did not give" in wait(window, lambda s: s["getting"]["trouble"])["getting"]["trouble"]
    server.mode = ""
    window.get_model()
    assert wait(window, lambda s: "model" in s["files"])["getting"]["trouble"] == ""


def test_a_model_chosen_meanwhile_stays(window, server, tmp_path):
    server.mode, server.cuts = "hang", 1
    window.get_model()
    wait(window, lambda s: s["getting"]["done"])
    mine = tmp_path / "mine.gguf"
    mine.write_bytes(b"GGUF")
    window._ask = lambda kind: str(mine)
    window.pick("model")
    server.mode = ""
    server.free.set()
    wait(window, lambda s: s["getting"]["state"] == "")
    assert window.status()["files"]["model"] == "mine.gguf"


# --- By itself, the first time


def test_the_model_comes_by_itself(window):
    window._first_model()
    assert window.status()["getting"]["alone"]
    assert wait(window, lambda s: "model" in s["files"])["files"]["model"] == "m.gguf"


def test_it_goes_on_by_itself_after_mateen_was_closed(window, server, tmp_path):
    server.mode, server.cuts = "hang", 1
    window._first_model()
    wait(window, lambda s: s["getting"]["done"] >= 1_000_000)
    window._close()
    server.mode = ""
    again = App(memory=tmp_path / "settings.json")
    again._first_model()
    wait(again, lambda s: "model" in s["files"])
    again._close()


def test_who_stopped_it_is_not_asked_again(window, server, tmp_path):
    server.mode, server.cuts = "hang", 1
    window._first_model()
    wait(window, lambda s: s["getting"]["done"])
    window.stop_getting()
    server.mode = ""
    again = App(memory=tmp_path / "settings.json")
    again._first_model()
    assert again.status()["getting"]["state"] == "" and not again.status()["getting"]["alone"]
    again.get_model()  # the button goes on, and from then on it comes by itself again
    assert json.loads((tmp_path / "settings.json").read_text())["fetch"] is True
    wait(again, lambda s: "model" in s["files"])
    again._close()


def test_who_has_or_had_a_model_gets_none(server, get, tmp_path, monkeypatch):
    monkeypatch.setattr("mateen.app.Fetch", lambda folder: get())
    mine = tmp_path / "mine.gguf"
    mine.write_bytes(b"GGUF")
    (tmp_path / "settings.json").write_text(json.dumps({"model": str(mine)}))
    for _ in range(2):  # there, and then on a disk that is not connected
        app = App(memory=tmp_path / "settings.json")
        app._first_model()
        assert app.status()["getting"]["state"] == "" and not server.asked
        app._close()
        mine.unlink(missing_ok=True)


def test_a_chosen_model_stops_the_download(window, server, tmp_path):
    server.mode, server.cuts = "hang", 1
    window._first_model()
    wait(window, lambda s: s["getting"]["done"])
    mine = tmp_path / "mine.gguf"
    mine.write_bytes(b"GGUF")
    window._ask = lambda kind: str(mine)
    status = window.pick("model")
    assert status["getting"]["state"] == "" and status["files"]["model"] == "mine.gguf"


def test_nothing_is_fetched_without_a_place_for_the_settings(get, server, monkeypatch):
    monkeypatch.setattr("mateen.app.Fetch", lambda folder: get())
    app = App()
    app._first_model()
    assert app.status()["getting"]["state"] == "" and not server.asked
