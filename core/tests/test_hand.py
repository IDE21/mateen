"""Handwritten answers: two models read a picture, and the instructor approves the text."""

import hashlib
import json
import sys
import threading
import time
from base64 import b64decode
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import load_workbook
from PIL import Image, ImageDraw

from mateen import fetch, hand
from mateen.app import App
from mateen.engine import EngineError, LocalModel
from mateen.fetch import Bundle, Fetch, FetchError
from mateen.sheet import rows, sheet


def shown(pieces):
    return "".join(f"[{t}]" if doubt else t for t, doubt in pieces)


# --- What the two readings make together


def test_words_that_differ_are_marked():
    main = "واجه هؤلاء المستشعرون للذهب"
    assert shown(hand.compare(main, "واجه هؤلاء المستكشفون للذهب")) == "واجه هؤلاء [المستشعرون] للذهب"


def test_nothing_of_the_text_is_lost():
    main = "  int max(int[] a){\n    return m;\n\n}"
    assert "".join(t for t, _ in hand.compare(main, "x y")) == main


def test_letter_forms_and_vowel_marks_are_not_a_difference():
    assert shown(hand.compare("أسئلةً إلى المدينة، ثم", "اسئله الي المدينه ثم")) == "أسئلةً إلى المدينة، ثم"


def test_spaces_in_code_are_not_a_difference_but_signs_are():
    assert shown(hand.compare("for(int i=0;i<n;i++)", "for (int i = 0; i < n; i++)", signs=True)) == "for(int i=0;i<n;i++)"
    assert shown(hand.compare("if (a <= b) x", "if (a < b) x", signs=True)) == "if (a [<=] b) x"


def test_a_word_only_the_other_model_saw_marks_its_neighbour():
    assert shown(hand.compare("return m; done", "return m; } done", signs=True)) == "return m; [done]"
    assert shown(hand.compare("one two", "one two three")) == "one [two]"


def test_the_arabic_reader_leads_on_arabic_and_mateens_model_on_the_rest():
    lead, pieces = hand.join(("نص من نموذج متين", True), ("نص من نموذج نقطة", True))
    assert lead == "nuqta" and "نقطة" in shown(pieces)
    lead, pieces = hand.join(("return a <= b", True), ("return a < b", True))
    assert lead == "mateen" and shown(pieces) == "return a [<=] b"


def test_an_arabic_answer_with_english_terms_is_arabic():
    assert hand.join(("المكدس stack يعمل بطريقة LIFO", True), ("المكدس stack يعمل بطريقة LIFO", True))[0] == "nuqta"


def test_a_page_without_writing():
    assert hand.join(("| |", True), ("", True)) == ("", [])


def test_when_only_one_model_saw_writing_all_of_it_is_in_doubt():
    lead, pieces = hand.join(("", True), ("نص عربي", True))
    assert lead == "nuqta" and shown(pieces) == "[نص] [عربي]"
    lead, pieces = hand.join(("hello there", True), ("", True))
    assert lead == "mateen" and shown(pieces) == "[hello] [there]"


def test_a_reading_that_was_cut_does_not_lead():
    lead, pieces = hand.join(("نص كامل هنا", True), ("نص نص نص نص", False))
    assert lead == "mateen" and shown(pieces) == "[نص] [كامل] [هنا]"
    with pytest.raises(hand.TooLong):
        hand.join(("نص", False), ("نص", False))


def test_a_fence_around_code_is_not_part_of_the_answer():
    assert hand.clean("```java\nint x = 1;\n```") == "int x = 1;"
    assert hand.clean("a ```b``` c") == "a ```b``` c"


# --- The picture


def picture(path, size=(300, 80), **k):
    Image.new("RGB", size, "white").save(path, **k)
    return path


def test_a_photo_is_turned_upright_and_made_small(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # the phone was held on its side
    png = hand.prepare(picture(tmp_path / "a.jpg", (4000, 3000), exif=exif))
    small = Image.open(BytesIO(png))
    assert small.format == "PNG" and small.height > small.width and small.width == hand.WIDTH
    assert b"Exif" not in png  # nor where the photo was taken


def test_a_very_long_picture_still_fits_the_model(tmp_path):
    small = Image.open(BytesIO(hand.prepare(picture(tmp_path / "a.png", (1000, 9000)))))
    assert small.width * small.height <= hand.AREA


@pytest.mark.parametrize("name", ["a.jpg", "a.png"])
def test_a_file_that_is_not_a_picture(tmp_path, name):
    (tmp_path / name).write_bytes(b"not a picture")
    with pytest.raises(OSError):
        hand.prepare(tmp_path / name)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS reads these")
def test_the_photos_of_an_iphone(tmp_path):
    page = Image.open(BytesIO(hand.prepare(Path(__file__).parent / "phone.heic")))
    assert page.height > page.width  # taken with the phone on its side
    (tmp_path / "bad.heic").write_bytes(b"x")
    with pytest.raises(OSError):
        hand.prepare(tmp_path / "bad.heic")


# --- Arabic is read several times


def test_a_word_is_changed_when_most_readings_agree_on_another():
    assert hand.vote(["واجه المستشعرون، هنا", "واجه المستكشفون هنا", "واجه المستكشفون هنا"]) == "واجه المستكشفون، هنا"
    assert hand.vote(["ا ب ج", "ا د ج", "ا ه ج"]) == "ا ب ج"  # no two agree
    assert hand.vote(["ا ب", "ا د"]) == "ا ب"
    assert hand.vote(["سطر\nثاني", "سطر ثاني", "سطر ثاني"]) == "سطر\nثاني"


def test_a_word_that_most_readings_do_not_see_goes_and_its_place_is_marked():
    seen = [("نص زايد هنا", True), ("نص هنا", True), ("نص هنا", True)]
    assert shown(hand.join(("نص هنا", True), *seen)[1]) == "نص  [هنا]"


def test_what_the_readings_differ_on_is_marked_even_where_mateens_model_agrees():
    said = hand.join(("قال العلم نور", True), ("قال العلم نور", True), ("قال القلم نور", True), ("قال العلم نور", True))
    assert said[0] == "nuqta" and shown(said[1]) == "قال [العلم] نور"


def test_a_reading_that_was_cut_has_no_vote():
    lead, pieces = hand.join(("نص كامل", True), ("نص نص نص", False), ("نص كامل", True), ("نص كامل", True))
    assert lead == "nuqta" and shown(pieces) == "نص كامل"


def test_a_weak_reading_is_told():
    assert hand.weak([("كلمة " * 9, True), ("كلمة", False)])
    assert not hand.weak([("كلمة " * 5, True), ("كلمة " * 5, False)])
    assert not hand.weak([("كلمة كلمة", True)])  # two words say nothing about the photo


# --- The sheet in a photo, and its rows


def written(size=(1000, 700), count=4):
    page = Image.new("L", size, 235)
    draw = ImageDraw.Draw(page)
    for n in range(count):
        for x in range(120, size[0] - 120, 60):
            draw.line([(x, 120 + n * 130), (x + 25, 160 + n * 130), (x + 40, 118 + n * 130)], fill=40, width=5)
    return page


def on_a_table(page, turn=4):
    photo = Image.new("L", (1500, 1100), 70)
    mask = Image.new("L", page.size, 255).rotate(turn, expand=True)
    photo.paste(page.rotate(turn, expand=True), (200, 150), mask)
    return photo


def test_the_sheet_is_cut_out_of_the_photo_and_made_straight():
    found = sheet(on_a_table(written()))
    assert abs(found.width - 1000) < 40 and abs(found.height - 700) < 40
    assert found.crop((0, 0, found.width, 60)).getextrema()[0] > 180  # no table left at the edge
    assert len(rows(found)) == 4


def test_a_page_that_fills_the_picture_is_left_as_it_is():
    assert sheet(written()) is None
    assert sheet(Image.new("L", (900, 900), 255)) is None


def test_a_shadow_across_the_sheet_is_not_its_edge():
    photo = on_a_table(written(), turn=0)
    half = photo.crop((700, 0, 1500, 1100)).point(lambda v: int(v * 0.4))
    photo.paste(half, (700, 0))
    found = sheet(photo)
    assert found is None or found.width > 900


def test_printed_rules_are_not_rows():
    page = written()
    draw = ImageDraw.Draw(page)
    for y in range(40, 700, 43):
        draw.line([(0, y), (1000, y)], fill=120, width=2)
    assert len(rows(page)) == 4
    assert rows(Image.new("L", (900, 900), 255)) == []


# --- The engine


def test_the_model_gets_its_eyes_and_room_for_a_page(fake, tmp_path):
    exe, model, log = fake()
    eyes = tmp_path / "eyes.gguf"
    eyes.write_bytes(b"GGUF")
    with LocalModel(model, str(exe), eyes):
        pass
    args = log()[1]
    value = lambda name: args[args.index(name) + 1]  # noqa: E731
    assert value("--mmproj") == str(eyes)
    assert int(value("--ctx-size")) // int(value("--parallel")) >= 8192


def test_missing_eyes_are_named(fake, tmp_path):
    exe, model, _ = fake()
    with pytest.raises(EngineError, match="eyes.gguf"), LocalModel(model, str(exe), tmp_path / "eyes.gguf"):
        pass


def test_reading_a_picture(monkeypatch):
    sent = []

    def send(self, path, body):
        sent.append(body)
        return json.dumps({"choices": [{"message": {"content": " نص "}, "finish_reason": end}]}).encode()

    monkeypatch.setattr(LocalModel, "_send", send)
    end = "stop"
    assert LocalModel("m").read(b"png", "Copy it") == ("نص", True)
    end = "length"
    assert LocalModel("m").read(b"png", "Copy it") == ("نص", False)
    image, words = sent[0]["messages"][0]["content"]
    assert b64decode(image["image_url"]["url"].partition(",")[2]) == b"png" and words["text"] == "Copy it"
    assert sent[0]["temperature"] == 0


# --- The files of the two readers


def test_two_files_come_one_after_the_other(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "SPARE", 0)
    data = {"a": b"12345", "b": b"678"}

    def bring(self):
        self.part.write_bytes(data[self.path.name])
        self.done = self.size
        return True

    monkeypatch.setattr(Fetch, "_all", bring)
    files = Bundle([Fetch(tmp_path, "http://x", n, len(d), hashlib.sha256(d).hexdigest()) for n, d in data.items()])
    assert (files.ready(), files.done, files.size) == (False, 0, 8)
    assert files.run() and files.ready() and files.done == 8
    assert Bundle(files.parts).done == 8


def test_space_for_all_of_them_is_asked_first(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "SPARE", 0)
    monkeypatch.setattr(fetch.shutil, "disk_usage", lambda p: type("U", (), {"free": 9_000_000_000})())
    monkeypatch.setattr(Fetch, "_all", lambda self: pytest.fail("nothing may be fetched"))
    with pytest.raises(FetchError, match="12.0 GB"):
        Bundle([Fetch(tmp_path, "http://x", n, 6_000_000_000, "") for n in "ab"]).run()


def test_a_stopped_bundle_fetches_no_more(tmp_path):
    files = Bundle([Fetch(tmp_path, "http://x", n, 5, "") for n in "ab"])
    files.stop()
    assert files.run() is False and files.stopped


def test_every_file_is_a_fixed_version():
    for part in fetch.readers("x").parts:
        assert "/resolve/main/" not in part.url and part.url.startswith("https://huggingface.co/")
        assert len(part.sha256) == 64 and part.size > 10**8


# --- In the window


class Reader:
    """Stands in for both models."""

    said = {"mateen": "نص متين هنا", "nuqta": "نص نقطة هنا"}
    alive, most, gate, dies = 0, 0, None, ""

    def __init__(self, model, engine, eyes):
        self.name = "nuqta" if "nuqta" in str(model) else "mateen"
        self.stopped = False

    def __enter__(self):
        Reader.alive += 1
        Reader.most = max(Reader.most, Reader.alive)
        return self

    def __exit__(self, *e):
        Reader.alive -= 1

    def stop(self):
        self.stopped = True

    def read(self, png, prompt):
        while Reader.gate and not Reader.gate.is_set():
            if self.stopped:
                raise EngineError("The model stopped answering (x).")
            time.sleep(0.01)
        if Reader.dies == self.name:
            raise EngineError("The model stopped answering (x).")
        return Reader.said[self.name], True


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(hand, "LocalModel", Reader)
    monkeypatch.setattr(Reader, "said", dict(Reader.said))
    Reader.alive = Reader.most = 0
    Reader.gate, Reader.dies = None, ""
    folder = tmp_path / "home" / "model"
    folder.mkdir(parents=True)
    monkeypatch.setattr(Fetch, "ready", lambda self: self.path.is_file())
    for part in fetch.readers(folder).parts:
        part.path.write_bytes(b"GGUF")
    app = App(memory=tmp_path / "home" / "settings.json")
    app._files["model"] = tmp_path / "home" / "m.gguf"
    pictures = tmp_path / "طلاب"
    pictures.mkdir()
    paths = [str(picture(pictures / f"{n}.png")) for n in ("a", "b")]
    app._ask = lambda kind: paths if kind == "pictures" else None
    yield app
    app._close()


def done(app):
    end = time.monotonic() + 10
    while (s := app.status()["hand"])["reading"]:
        assert time.monotonic() < end
        time.sleep(0.01)
    return s


def test_read_then_approve_then_the_file(app, tmp_path):
    app.pick("pictures")
    assert [p["state"] for p in app.status()["hand"]["papers"]] == ["new", "new"]
    app.hand_read()
    s = done(app)
    assert [p["state"] for p in s["papers"]] == ["read", "read"] and not s["trouble"]
    assert Reader.most == 1  # never both models in the memory
    first = s["papers"][0]["id"]
    paper = app.hand_paper(first)
    assert shown(paper["pieces"]) == "نص [نقطة] هنا" and paper["picture"].startswith("data:image/png;base64,")
    assert not list(tmp_path.rglob("*.xlsx"))  # nothing is kept before the instructor's yes
    assert app.hand_approve(first, "نص صحيح هنا") == ""
    s = app.status()["hand"]
    assert s["saved"] == "answers.xlsx" and [p["state"] for p in s["papers"]] == ["approved", "read"]
    rows = list(load_workbook(tmp_path / "طلاب" / "answers.xlsx").active.values)
    assert rows[1:] == [("a.png", "نص صحيح هنا")]
    assert str(tmp_path) not in repr((app.status(), paper))


def test_an_approved_text_can_be_corrected(app, tmp_path):
    app.pick("pictures")
    app.hand_read()
    n = done(app)["papers"][0]["id"]
    app.hand_approve(n, "أول")
    app.hand_approve(n, "=1+1")  # an answer about Excel stays text
    cell = load_workbook(tmp_path / "طلاب" / "answers.xlsx").active["B2"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")
    assert app.hand_paper(n)["text"] == "=1+1"


def test_what_cannot_be_approved(app):
    app.pick("pictures")
    n = app.status()["hand"]["papers"][0]["id"]
    assert app.hand_approve(n, "قبل القراءة") == "value"
    app.hand_read()
    done(app)
    assert app.hand_approve(999, "x") == "value" and app.hand_approve(n, "x" * 40000) == "value" and app.hand_approve(n, " ") == "value"
    assert app.hand_paper(999) is None


def test_a_file_changed_in_excel_is_not_written_over(app, tmp_path):
    app.pick("pictures")
    app.hand_read()
    a, b = (p["id"] for p in done(app)["papers"])
    app.hand_approve(a, "أول")
    path = tmp_path / "طلاب" / "answers.xlsx"
    book = load_workbook(path)
    book.active["C2"] = "ملاحظة الدكتور"
    book.save(path)
    assert app.hand_approve(b, "ثاني") == ""
    assert load_workbook(path).active["C2"].value == "ملاحظة الدكتور"
    assert app.status()["hand"]["saved"] == "answers 2.xlsx"
    assert len(list(load_workbook(path.parent / "answers 2.xlsx").active.values)) == 3


def test_a_file_open_in_excel_is_told(app, tmp_path):
    app.pick("pictures")
    app.hand_read()
    a, b = (p["id"] for p in done(app)["papers"])
    app.hand_approve(a, "أول")
    (tmp_path / "طلاب" / "~$answers.xlsx").write_bytes(b"")
    assert app.hand_approve(b, "ثاني") == "locked"
    assert app.status()["hand"]["papers"][1]["state"] == "read"


def test_a_reader_that_ends_keeps_the_pictures(app):
    Reader.dies = "nuqta"
    app.pick("pictures")
    app.hand_read()
    s = done(app)
    assert "stopped answering" in s["trouble"] and {p["state"] for p in s["papers"]} == {"new"}
    Reader.dies = ""
    app.hand_read()
    s = done(app)
    assert not s["trouble"] and {p["state"] for p in s["papers"]} == {"read"}


def test_stopping(app):
    Reader.gate = threading.Event()
    app.pick("pictures")
    app.hand_read()
    app.hand_stop()
    s = done(app)
    assert not s["trouble"] and {p["state"] for p in s["papers"]} == {"new"} and Reader.alive == 0


def test_other_work_waits_and_is_waited_for(app):
    Reader.gate = threading.Event()
    app.pick("pictures")
    app.hand_read()
    assert "أشتغل" in app.talk("وش يعني مخرج المقرر")
    app._files.update(specification=app._files["model"], course=app._files["model"], grades=app._files["model"])
    app.read()
    app.start()
    assert app.status()["phase"] == "files" and not app.status()["ready"]
    Reader.gate.set()
    done(app)
    app._phase = "working"
    app.hand_clear()
    app.pick("pictures")
    app.hand_read()
    assert app.status()["hand"]["reading"] is None
    app._phase = "files"


def test_a_blank_page_a_broken_one_and_a_strange_one(app, tmp_path):
    (tmp_path / "bad.png").write_bytes(b"x")
    (tmp_path / "page.pdf").write_bytes(b"x")
    app._ask = lambda kind: [str(tmp_path / "bad.png"), str(tmp_path / "page.pdf"), str(tmp_path / "طلاب" / "a.png")]
    Reader.said.update(mateen="| |", nuqta="")
    app.pick("pictures")
    app.hand_read()
    assert [p["state"] for p in done(app)["papers"]] == ["broken", "kind", "blank"]


def test_the_same_picture_is_taken_once(app):
    app.pick("pictures")
    app.pick("pictures")
    assert len(app.status()["hand"]["papers"]) == 2
    app.hand_clear()
    assert app.status()["hand"]["papers"] == []


def test_without_the_readers_nothing_starts(app):
    for part in fetch.readers(app._hand.folder).parts:
        part.path.unlink()
    app.pick("pictures")
    assert not app.status()["hand"]["ready"]
    app.hand_read()
    assert app.status()["hand"]["reading"] is None


def test_arabic_is_read_again_and_code_is_not(app, monkeypatch, tmp_path):
    asked = []
    read = Reader.read
    monkeypatch.setattr(Reader, "read", lambda self, png, prompt: (asked.append((self.name, Image.open(BytesIO(png)).width)), read(self, png, prompt))[1])
    page = tmp_path / "طلاب" / "page.png"
    written().save(page)
    app._ask = lambda kind: [str(page)]
    app.pick("pictures")
    app.hand_read()
    done(app)
    assert [name for name, _ in asked] == ["mateen"] + ["nuqta"] * 6  # the page, wider, and its four rows
    assert max(width for _, width in asked) == hand.WIDE
    app.hand_clear()
    asked.clear()
    Reader.said.update(mateen="int x = 1;", nuqta="int x = 1;")
    app.pick("pictures")
    app.hand_read()
    done(app)
    assert [name for name, _ in asked] == ["mateen", "nuqta"]


def test_when_the_sheet_alone_loses_writing_the_whole_photo_is_read(app, monkeypatch):
    asked = []

    def read(self, png, prompt):
        size = Image.open(BytesIO(png)).size
        asked.append((self.name, size))
        return ("one" if self.name == "nuqta" and size[0] < 200 else "one two three four five", True)

    monkeypatch.setattr(Reader, "read", read)
    monkeypatch.setattr(hand, "sheet", lambda photo: photo.crop((0, 0, 100, 80)))
    app.pick("pictures")
    app.hand_read()
    s = done(app)
    assert all(shown(app.hand_paper(p["id"])["pieces"]) == "one two three four five" for p in s["papers"])


def test_the_page_is_told_of_a_weak_reading(app):
    Reader.said.update(mateen="واحد", nuqta="كلمات كثيرة ما يعرفها النموذج الثاني في هذي الصورة أبدًا")
    app.pick("pictures")
    app.hand_read()
    assert [p["weak"] for p in done(app)["papers"]] == [True, True]


def test_a_doubtful_word_offers_what_the_other_readings_say():
    _, pieces = hand.join(("ذهب إلى مصنع كبير", True), ("ذهب إلى مضنع كبير", True))
    assert hand.choices(pieces, ["ذهب إلى مصنع كبير", "ذهب إلى مصتع كبير", "ذهب إلى مضنع كبير"]) == [["مصنع", "مصتع"]]
    assert hand.choices(hand.compare("return m; done", "return m; } done", signs=True), ["return m; } done"], signs=True) == [[]]
    assert hand.choices([], ["x"]) == []
