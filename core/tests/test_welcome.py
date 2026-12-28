"""The tour that Mateen offers, and the rating that the instructor sends by hand. Nothing leaves this computer by itself."""

import hashlib
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest

import mateen.app as module
from mateen.app import App, page
from mateen.update import VERSION

FORM = "1FAIpQLSet2-N1yyjuG62RnMsBk4gI5yJgmaW0rpbwnxIY3RuhKdqXFg"


@pytest.fixture
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(module.webbrowser, "open", lambda url: seen.append(url) or True)
    return seen


def test_the_tour_is_offered_until_there_is_an_answer(tmp_path):
    memory = tmp_path / "s.json"
    app = App(memory=memory)
    assert app.status()["tour"] and App(memory=memory).status()["tour"]
    app.tour_seen()
    assert not app.status()["tour"] and not App(memory=memory).status()["tour"]


def test_without_a_memory_nothing_is_offered():
    status = App().status()
    assert not status["tour"] and not status["rate"]


def test_a_rating_opens_a_page_that_the_instructor_sends(tmp_path, opened):
    app = App(memory=tmp_path / "s.json")
    assert app.status()["rate"] and not opened
    assert app.rate(4, "التقرير ممتاز & سريع #1") == ""
    url = urlsplit(opened[0])
    asked = parse_qs(url.query)
    assert (url.scheme, url.netloc, url.path) == ("https", "docs.google.com", f"/forms/d/e/{FORM}/viewform")  # the form to read, not the one that takes answers
    assert asked == {"usp": ["pp_url"], "entry.2097667647": ["4"], "entry.14712370": ["التقرير ممتاز & سريع #1"], "entry.1260058610": [VERSION]}
    assert not App(memory=tmp_path / "s.json").status()["rate"]


def test_the_rating_tells_nothing_of_the_course_or_the_computer(tmp_path, opened, files):
    app = App(memory=tmp_path / "s.json")
    app._files.update(course=files.course, grades=files.grades)
    app.rate(5, "")
    assert not any(x in opened[0] for x in (str(tmp_path), files.course.name, files.grades.name, tmp_path.name))


@pytest.mark.parametrize("text", ["الطالب 441200111 غلط", "الطالب ٤٤١٢٠٠١١١ غلط", "راسلني a@example.edu"])
def test_what_may_name_a_student_is_not_sent(tmp_path, opened, text):
    app = App(memory=tmp_path / "s.json")
    assert app.rate(3, text) == "private" and not opened and app.status()["rate"]


@pytest.mark.parametrize("stars", [0, 6, "5", None, True, 4.5])
def test_only_one_to_five(tmp_path, opened, stars):
    assert App(memory=tmp_path / "s.json").rate(stars, "") == "stars" and not opened


def test_a_long_comment_is_refused_and_not_cut(tmp_path, opened):
    assert App(memory=tmp_path / "s.json").rate(5, "ا" * 601) == "long" and not opened


def test_no_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(module.webbrowser, "open", lambda url: False)
    app = App(memory=tmp_path / "s.json")
    assert app.rate(5, "") == "browser" and app.status()["rate"]


def test_who_does_not_want_to_rate_is_not_asked_again(tmp_path, opened):
    app = App(memory=tmp_path / "s.json")
    app.rate_later()
    assert not app.status()["rate"] and not opened
    assert "stars" not in json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))


def test_the_tour_ends_with_the_duty_to_check():
    text = page()
    steps = re.search(r"const TOUR=\[(.*?)\n\];", text, re.DOTALL)[1]
    assert steps.count("title:") >= 7
    last = steps[steps.rindex("title:") :]
    assert "راجع" in last and "أغلط" in last and "القرار" in last
    for at in re.findall(r"at:'([^']+)'", steps):  # what it points to is on the page
        assert at.startswith(("nav ", "#")), at  # the body has the stage too, and would be found first
        key = re.search(r"data-stage=(\w+)|#([\w-]+)", at)
        assert (f'data-stage="{key[1]}"' if key[1] else f'id="{key[2]}"') in text, at


def test_the_code_for_the_camera_is_of_the_same_form():
    """The drawing was made from this address and read back. A new form needs a new drawing."""
    code = re.search(r'<svg id="ratecode".*?</svg>', page(), re.DOTALL)[0]
    assert re.search(r'data-for="([^"]+)"', code)[1] == module.RATINGS
    drawn = re.search(r'fill="#000" d="([^"]+)"', code)[1]
    assert hashlib.sha256(drawn.encode()).hexdigest()[:16] == "9ed6ce9c18d7f1bb"
    assert 'fill="#fff"' in code and 'role="img"' in code  # dark on light also in the dark theme, or cameras miss it
