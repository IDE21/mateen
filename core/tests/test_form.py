"""The official form, filled in from an empty copy that the instructor has. The one here only has the same layout."""

import json
from fractions import Fraction

import pytest
from conftest import GOLDEN_ROWS
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.text.paragraph import Paragraph
from forms import WORDS, make_form

from mateen import cli
from mateen.app import App
from mateen.assessment import evaluate
from mateen.form import LEFT, check_form, fill_form, form_filename
from mateen.inputs import load_course, load_grades
from mateen.model import InputError, Row
from mateen.report import GRADES, PLAN, RECOMMENDATIONS, percent

FACTS = """
[report]
location = "Main campus"
sections = 2
date = 2026-12-24
student_evaluation = "Students asked for more laboratory time."

[[previous_actions]]
action = "Add a weekly quiz"
achieved = 0.8
comment = "Weeks 3 to 13"
"""
WORDING = (Row(GRADES, "Most of the work was done on time."), Row("CLO 1.1", "Use more diagrams."), Row(RECOMMENDATIONS, "Start the project earlier."),
           Row(PLAN, "Worked examples", "One each week", "None"), Row(PLAN, "أمثلة أكثر", "مثال كل أسبوع", "معيد"), Row(PLAN, "A", "B", "C"), Row(PLAN, "D", "E", "F"), Row(PLAN, "G", "H", "I"))  # fmt: skip


@pytest.fixture
def filled(files, tmp_path):
    def _filled(tongue="en", facts=FACTS, wording=WORDING, rows=GOLDEN_ROWS, edit=lambda doc: None):
        files.write_course(files.course.read_text(encoding="utf-8") + facts)
        files.write_grades(rows)
        course = load_course(files.course)
        results = evaluate(course, load_grades(files.grades, course)[0])
        left = fill_form(make_form(tmp_path / "empty.docx", tongue, edit), tmp_path / "out.docx", course, results, wording)
        return Document(tmp_path / "out.docx"), results, left

    return _filled


def rows(doc, first):
    """Each cell once, also when it covers several columns."""
    for t in doc.tables:
        got = [["".join(x.text or "" for x in c.iter(qn("w:t"))) for c in r.iter(qn("w:tc"))] for r in t._tbl.iter(qn("w:tr"))]
        if any(c.startswith(first) for c in got[0]):
            return got
    raise AssertionError(first)


def boxes(doc):
    return [t.cell(0, 0).text for t in doc.tables if len(t.rows) == 1]


@pytest.mark.parametrize("tongue", ["en", "ar"])
def test_who_and_what(filled, tongue):
    doc, results, _ = filled(tongue)
    got = [c for r in rows(doc, WORDS[tongue]["about"][0][0][:-1]) for c in r]
    labels = [label for pair in WORDS[tongue]["about"] for label in pair]
    semester = "First" if tongue == "en" else "الأول"
    want = ["Data Structures", "DS2221", "Information Science", "Data Science", "Computing", "Example University", "2026-2027", semester,
            "Example Instructor", "Example Coordinator", None, "2", str(results.started), str(results.completed), "2026-12-24"]  # fmt: skip
    for cell, label, value in zip(got, labels, want, strict=True):
        assert value is None or cell.split(":", 1)[1].split() == value.split(), label
        assert "Enter" not in cell and "اكتب هنا" not in cell


@pytest.mark.parametrize(("place", "marks"), [("Main campus", "☒☐"), ("المقر الرئيس", "☒☐"), ("Branch", "☐☒"), ("فرع الشمال", "☐☒"), ("Riyadh", "☐☐")])
def test_the_place_is_ticked_only_when_it_is_clear(filled, place, marks):
    doc, _, left = filled(facts=FACTS.replace("Main campus", place))
    assert "".join(c for c in rows(doc, "Course Title")[6][0] if c in "☐☒") == marks
    assert ("location" in left) == (marks == "☐☐")


@pytest.mark.parametrize("tongue", ["en", "ar"])
def test_the_grades(filled, tongue):
    doc, results, _ = filled(tongue)
    _, head, number, share = rows(doc, WORDS[tongue]["grades"][0])
    assert head[1:] == [*WORDS[tongue]["letters"], *WORDS[tongue]["status"]]
    assert number[1:] == [str(n) for n in results.distribution.values()]
    assert share[1:] == [percent(Fraction(n, results.started), "") for n in results.distribution.values()]


@pytest.mark.parametrize("tongue", ["en", "ar"])
def test_the_outcomes_stand_under_their_domains(filled, tongue):
    doc, results, _ = filled(tongue)
    got = rows(doc, WORDS[tongue]["clos"][0])[2:]
    first, second, third = WORDS[tongue]["domains"]
    assert [r[0] for r in got] == ["1", "1.1", "2", "2.1", "3", ""] and [got[n][1] for n in (0, 2, 4)] == [first, second, third]
    assert got[1] == ["1.1", "Explain core structures", "K3", "Midterm exam, Final exam" if tongue == "en" else "Midterm exam، Final exam", "75.0%", percent(results.clos[0].actual, ""), "Use more diagrams."]
    assert got[3][-1] == LEFT[tongue] and got[5] == [""] * 7


def test_more_outcomes_than_the_form_has_rows(filled, files):
    more = "".join(f'\n[[clos]]\ncode = "1.{n}"\ndomain = "knowledge"\ntext = "Outcome {n}"\nplo = "K3"\n[[items]]\nid = "x{n}"\nassessment = "mid"\nmax = 1\nclo = "1.{n}"\n' for n in range(2, 7))
    files.write_course(files.course.read_text(encoding="utf-8") + more)
    course = load_course(files.course)
    results = evaluate(course, [])
    fill_form(make_form(files.course.parent / "e.docx"), files.course.parent / "o.docx", course, results, ())
    got = rows(Document(files.course.parent / "o.docx"), "Course Learning")
    assert [r[0] for r in got[2:9]] == ["1", "1.1", "1.2", "1.3", "1.4", "1.5", "1.6"]
    assert got[4][4] == LEFT["en"] and got[4][5] == "N/A"  # no target was given, and nobody was counted


@pytest.mark.parametrize("tongue", ["en", "ar"])
def test_the_other_sections(filled, tongue):
    doc, _, left = filled(tongue)
    assert boxes(doc) == ["Most of the work was done on time.", "Start the project earlier.", "Students asked for more laboratory time."]
    want = ["Add a weekly quiz", "80.0%", "Weeks 3 to 13"]
    assert rows(doc, WORDS[tongue]["last"][0])[2][:3] == (want if tongue == "en" else want[::-1])  # the Arabic form has them the other way round
    plan = rows(doc, WORDS[tongue]["plan"][0])
    assert plan[2:] == [[r.text, r.actions, r.support] for r in WORDING if r.place == PLAN]  # more than the form has rows
    assert rows(doc, WORDS[tongue]["topics"][0])[1] == [LEFT[tongue]] * 4
    assert left == ["CLO 2.1", "topics"]


def test_what_nobody_wrote_is_marked_and_named(filled):
    doc, _, left = filled(facts="", wording=())
    assert left == ["location", "sections", GRADES, "CLO 1.1", "CLO 2.1", RECOMMENDATIONS, "topics", "last", "evaluation", PLAN]
    marked = [r for r in doc.element.body.iter(qn("w:r")) if "".join(t.text for t in r.iter(qn("w:t"))) == LEFT["en"]]
    assert marked and all(r.find(qn("w:rPr") + "/" + qn("w:highlight")).get(qn("w:val")) == "yellow" for r in marked)


@pytest.mark.parametrize("tongue", ["en", "ar"])
def test_a_line_that_ends_early_is_not_stretched(filled, tongue):
    """The boxes of the form are set to both sides. Word then pulls a short line apart when another follows it."""

    def justify(doc):
        for p in doc.element.body.iter(qn("w:p")):
            Paragraph(p, None).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    said = FACTS.replace("Students asked for more laboratory time.", "استبيان الطلاب:\\n1. وضوح الشرح: 4.10 من 5.")
    doc, _, _ = filled(tongue, facts=said, edit=justify)
    found = [p for p in doc.element.body.iter(qn("w:p")) if "وضوح الشرح" in "".join(t.text or "" for t in p.iter(qn("w:t")))]
    assert found and all(Paragraph(p, None).alignment == WD_ALIGN_PARAGRAPH.LEFT for p in found)  # the side where the line begins


def test_a_first_offering_has_no_earlier_actions(filled):
    doc, _, left = filled(facts="\n[report]\nfirst_offering = true\n")
    assert rows(doc, "Action")[2] == ["None", "-", "First offering of this course"] and "last" not in left


def test_each_text_runs_in_its_own_direction(filled):
    for tongue in ("en", "ar"):
        doc, _, _ = filled(tongue, facts=FACTS if tongue == "en" else "")
        said = {"".join(t.text or "" for t in p.iter(qn("w:t"))): p.find(qn("w:pPr") + "/" + qn("w:bidi")) is not None for p in doc.element.body.iter(qn("w:p"))}
        assert said["أمثلة أكثر"] and not said["Worked examples"]


def test_what_the_college_wrote_in_its_form_stays(filled):
    def edit(doc):
        p = doc.tables[0].cell(3, 0).paragraphs[0]
        p._p.remove(p._p.find(qn("w:sdt")))
        p.add_run("Their University")

    doc, _, _ = filled(edit=edit)
    assert rows(doc, "Course Title")[3][0].split(":")[1].strip() == "Their University"


def test_the_letters_can_be_read(filled):
    """The empty cells of the official form are set to white letters, which nobody sees on their light ground."""
    def edit(doc):
        for p in doc.element.body.iter(qn("w:p")):
            rpr = parse_xml(f'<w:rPr {nsdecls("w")}><w:color w:val="FFFFFF"/><w:sz w:val="24"/></w:rPr>')
            p.get_or_add_pPr().append(rpr)

    doc, _, _ = filled(edit=edit)
    row = next(t for t in doc.tables if t.cell(0, 0).text.startswith("Course Learning"))._tbl.findall(qn("w:tr"))[3]
    white = ["FFFFFF" in [c.get(qn("w:val")) for r in tc.iter(qn("w:r")) for c in r.iter(qn("w:color"))] for tc in row.findall(qn("w:tc"))]
    assert white == [True] + [False] * 6  # the code stands on a dark ground
    share = doc.tables[1]._tbl.findall(qn("w:tr"))[3].findall(qn("w:tc"))[1]
    assert int(next(share.iter(qn("w:sz"))).get(qn("w:val"))) == 24  # of the paragraph mark, as it was
    assert [e.get(qn("w:val")) for r in share.iter(qn("w:r")) for e in r.iter(qn("w:sz"), qn("w:szCs"))] == ["15", "15"]  # fits the narrow column


def test_copied_rows_have_no_repeated_mark(filled):
    name = "{http://schemas.microsoft.com/office/word/2010/wordml}paraId"
    doc, _, _ = filled(edit=lambda d: [p.set(name, f"{n:08X}") for n, p in enumerate(d.element.body.iter(qn("w:p")), 1)])
    marks = [m for p in doc.element.body.iter(qn("w:p")) if (m := p.get(name))]
    assert len(marks) == len(set(marks))


def test_what_is_not_an_empty_form_is_refused(tmp_path, filled):
    Document().save(tmp_path / "x.docx")
    with pytest.raises(InputError, match="not the course report form"):
        check_form(tmp_path / "x.docx")
    filled()
    with pytest.raises(InputError, match="already filled in"):
        check_form(tmp_path / "out.docx")
    make_form(tmp_path / "less.docx", edit=lambda d: d.tables[-1]._tbl.getparent().remove(d.tables[-1]._tbl))
    with pytest.raises(InputError, match="not the course report form"):
        check_form(tmp_path / "less.docx")
    check_form(make_form(tmp_path / "good.docx", "ar"))


# --- With the other files


def test_the_form_comes_with_the_report(files, tmp_path):
    form = make_form(tmp_path / "empty.docx")
    before = form.read_bytes()
    assert cli.main(["build", str(files.course), str(files.grades), "--out", str(tmp_path / "out"), "--form", str(form)]) == 0
    name = form_filename(load_course(files.course))
    assert name == "TP-154 draft - DataStructures-2221-01.docx" and (tmp_path / "out" / name).exists() and form.read_bytes() == before
    audit = json.loads((tmp_path / "out" / "audit.json").read_text(encoding="utf-8"))
    assert audit["form"]["name"] == "empty.docx" and len(audit["form"]["sha256"]) == 64 and "topics" in audit["form"]["left"]


def test_a_wrong_form_stops_before_anything_is_written(files, tmp_path):
    Document().save(tmp_path / "x.docx")
    assert cli.main(["build", str(files.course), str(files.grades), "--out", str(tmp_path / "out"), "--form", str(tmp_path / "x.docx")]) == 2
    assert not (tmp_path / "out").exists()


def test_the_page_remembers_the_form(files, tmp_path):
    memory = tmp_path / "home" / "settings.json"
    app = App(engine="absent-engine", memory=memory)
    app._ask = lambda kind: str(tmp_path / "x.docx")
    Document().save(tmp_path / "x.docx")
    app.pick("form")
    assert "form" not in app.status()["files"] and app.status()["formwhy"] == "wrong"
    form = make_form(tmp_path / "empty.docx")
    app._ask = lambda kind: str(form)
    assert app.pick("form")["files"]["form"] == "empty.docx" and app.status()["formwhy"] == ""
    app._close()
    again = App(engine="absent-engine", memory=memory)
    assert again.status()["files"]["form"] == "empty.docx"
    again._files |= {"course": files.course, "grades": files.grades}
    again._new_course(files.course)
    again._files["grades"] = files.grades
    again._work(dict(again._files))
    seen = again.status()
    assert any(n.startswith("TP-154 draft") for n in seen["outputs"]) and "topics" in seen["left"]
    assert again.form_drop()["files"].get("form") is None
    again._close()
    assert "form" not in App(engine="absent-engine", memory=memory).status()["files"]
