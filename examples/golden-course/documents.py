"""Write the Word files of the golden course: specification, question papers and the finished course report.

They follow the sections of the national forms TP-153 and TP-154 in our own layout. They are not the forms.
Run from core/: uv run python ../examples/golden-course/documents.py
"""

from pathlib import Path

from design import ASSESSMENTS, CLOS, COURSE, ITEMS, REPORT, SHOWN, STARTED
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).parent
MARK = "SYNTHETIC EXAMPLE - invented course, invented students. Not a real record and not an official form."
DOMAINS = {"knowledge": "Knowledge and understanding", "skills": "Skills", "values": "Values, autonomy, and responsibility"}
TEACHING = {
    "1.1": "Lectures, discussion", "1.2": "Lectures, worked examples", "2.1": "Case studies, group work",
    "2.2": "Laboratory practice", "2.3": "Laboratory practice, demonstration", "3.1": "Group project, supervision meetings",
}  # fmt: skip
TOPICS = [
    ("Database concepts, data models and system architecture", 6), ("Relational model, keys and integrity", 6),
    ("Entity-relationship modelling", 10), ("Mapping a model to relations", 6), ("SQL: definition and data change", 8),
    ("SQL: queries, joins and grouping", 10), ("Normal forms and update anomalies", 6),
    ("Indexes and execution plans", 4), ("Transactions and concurrency", 4),
]  # fmt: skip


def new(title: str):
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10)
    page = doc.sections[0]
    page.orientation, page.page_width, page.page_height = WD_ORIENT.LANDSCAPE, page.page_height, page.page_width
    page.left_margin = page.right_margin = Inches(0.75)  # leaves 9.5 in for tables
    run = page.header.paragraphs[0].add_run(MARK)
    run.bold, run.font.color.rgb = True, RGBColor(0xB0, 0x20, 0x20)
    doc.add_heading(title, 0)
    return doc


def table(doc, rows, bold=True, widths=None):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = "Table Grid"
    for n, row in enumerate(rows):
        for cell, value in zip(t.add_row().cells, row, strict=True):
            cell.paragraphs[0].add_run(str(value)).bold = bold and n == 0
    if widths:
        t.autofit = False
        for column, width in zip(t.columns, widths, strict=True):
            column.width = Inches(width)
            for cell in column.cells:
                cell.width = Inches(width)
    return t


def methods(code: str) -> str:
    return ", ".join(name for a, (name, *_) in ASSESSMENTS.items() if any(i[0] == a and i[2] == code for i in ITEMS.values()))


def specification() -> None:
    doc = new("Course Specification")
    names = ("Course Title", "Course Code", "Program", "Department", "College", "Institution")
    table(doc, [[n, COURSE[k]] for n, k in zip(names, ("title", "code", "program", "department", "college", "institution"))]
          + [["Version", "1"], ["Last Revision Date", "2026-08-01"]], bold=False)  # fmt: skip
    doc.add_heading("A. General information about the course", 1)
    table(doc, [["Credit hours", "3 (2 lecture hours and 2 laboratory hours a week)"], ["Course type", "Department, required"],
                ["Level", "Level 5, year 3"], ["Pre-requirements", "CS2201 Data Structures"], ["Co-requisites", "None"],
                ["Main objective", "Students design, build and question a relational database for a real need."]], bold=False)  # fmt: skip
    doc.add_paragraph()
    table(doc, [["Mode of instruction", "Contact hours", "Percentage"], ["Traditional classroom", 60, "100%"]])
    doc.add_paragraph()
    table(doc, [["Activity", "Contact hours"], ["Lectures", 30], ["Laboratory", 30], ["Total", 60]])
    doc.add_heading("B. Course Learning Outcomes (CLOs), Teaching Strategies and Assessment Methods", 1)
    rows = [["Code", "Course Learning Outcomes", "Code of PLOs aligned with the program", "Teaching Strategies", "Assessment Methods"]]
    for n, (domain, title) in enumerate(DOMAINS.items(), 1):
        rows.append([f"{n}.0", title, "", "", ""])
        rows += [[c, v[1], v[2], TEACHING[c], methods(c)] for c, v in CLOS.items() if v[0] == domain]
    table(doc, rows, widths=(0.6, 3.6, 1.3, 2, 2))
    doc.add_heading("C. Course Content", 1)
    table(doc, [["No", "List of Topics", "Contact Hours"], *[[n, *t] for n, t in enumerate(TOPICS, 1)], ["", "Total", sum(h for _, h in TOPICS)]])
    doc.add_heading("D. Students Assessment Activities", 1)
    table(doc, [["No", "Assessment Activities", "Assessment timing (in week no)", "Percentage of Total Assessment Score"],
                *[[n, name, week, f"{w}%"] for n, (name, w, week) in enumerate(ASSESSMENTS.values(), 1)]])  # fmt: skip
    doc.add_heading("E. Learning Resources and Facilities", 1)
    table(doc, [["Essential references", "Course notes of the example department"], ["Electronic materials", "Laboratory guide"],
                ["Facilities", "Classroom, computer laboratory with a database server"]], bold=False)  # fmt: skip
    doc.add_heading("F. Assessment of Course Quality", 1)
    table(doc, [["Assessment Areas", "Assessor", "Assessment Methods"], ["Effectiveness of teaching", "Students", "Indirect"],
                ["Effectiveness of student assessment", "Peer reviewers", "Direct"], ["Quality of learning resources", "Students", "Indirect"],
                ["The extent to which CLOs have been achieved", "Faculty", "Direct, indirect"]])  # fmt: skip
    doc.add_heading("G. Specification Approval", 1)
    doc.add_paragraph("Not approved by any council: this is a synthetic example.")
    doc.save(HERE / "specification.docx")


def questions() -> None:
    """The papers as students see them: no outcome codes, so a reader has to work the mapping out."""
    doc = new("Questions and Project Brief")
    doc.add_paragraph(f"{COURSE['code']} {COURSE['title']}")
    for a, (name, weight, week) in ASSESSMENTS.items():
        mine = [(i, v) for i, v in ITEMS.items() if v[0] == a]
        doc.add_heading(f"{name}: {weight}% of the course, {sum(v[1] for _, v in mine)} marks, week {week}", 1)
        table(doc, [["Item", "Question", "Marks"], *[[i, v[4], v[1]] for i, v in mine]], widths=(1.5, 7, 1))
    doc.save(HERE / "questions.docx")


COMMENTS = {
    "1.1": "Achieved: 30 of 40 students, equal to the target.",
    "1.2": "Not achieved: 27 of 40 students, 2.5 points below the target.",
    "2.1": "Achieved: 32 of 40 students, 5 points above the target.",
    "2.2": "Not achieved: 23 of 40 students, 7.5 points below the target.",
    "2.3": "Achieved: 26 of 39 students. One student was excused from the only item.",
    "3.1": "Achieved: 36 of 40 students, 10 points above the target.",
}


def report() -> None:
    doc = new("Course Report")
    names = ("Course Title", "Course Code", "Department", "Program", "College", "Institution", "Academic Year", "Semester",
             "Course Instructor", "Course Coordinator")  # fmt: skip
    keys = ("title", "code", "department", "program", "college", "institution", "academic_year", "semester", "instructor", "coordinator")
    table(doc, [[n, COURSE[k]] for n, k in zip(names, keys)]
          + [["Location", REPORT["location"]], ["Number of Sections", REPORT["sections"]], ["Number of Students (Starting the Course)", STARTED],
             ["Number of Students (Completed the Course)", SHOWN["completed"]], ["Report Date", REPORT["date"]]], bold=False)  # fmt: skip
    doc.add_heading("A. Student Results", 1)
    doc.add_heading("1. Grade Distribution", 2)
    grades = SHOWN["grades"]
    table(doc, [["Grade", *grades], ["Number of Students", *(n for n, _ in grades.values())], ["Percentage", *(p for _, p in grades.values())]],
          widths=(0.95, *[0.5] * 9, 0.7, 0.75, 0.95, 0.5, 0.5, 0.85))  # fmt: skip
    doc.add_paragraph(f"Percentages are of the {STARTED} students who started.")
    doc.add_heading("2. Comment on Student Grades", 2)
    doc.add_paragraph("36 of the 48 students who started passed. Three were denied entry to the final exam and three withdrew. "
                      "Four are incomplete: two of them have an accepted excuse for one item.")  # fmt: skip
    doc.add_heading("B. Course Learning Outcomes", 1)
    doc.add_heading("1. Course Learning Outcomes Assessment Results", 2)
    rows = [["CLO", "Course Learning Outcome", "Related PLOs Code", "Assessment Methods", "Targeted Level", "Actual Level", "Comment on Assessment Results"]]
    for n, (domain, title) in enumerate(DOMAINS.items(), 1):
        rows.append([str(n), title, "", "", "", "", ""])
        rows += [[c, v[1], v[2], methods(c), *SHOWN["clos"][c][:2], COMMENTS[c]] for c, v in CLOS.items() if v[0] == domain]
    table(doc, rows, widths=(0.5, 2.6, 0.8, 1.6, 0.8, 0.8, 2.4))
    doc.add_heading("2. Recommendations", 2)
    doc.add_paragraph("Add practice on SQL statements (2.2) and on the normal forms (1.2) before the midterm exam.")
    doc.add_heading("C. Topics not covered", 1)
    table(doc, [["Topic", "Reason for Not Covering/Discrepancies", "Extent of their Impact on Learning Outcomes", "Compensating Action"],
                ["None", "-", "-", "-"]])  # fmt: skip
    doc.add_heading("D. Improvement Actions from Last Offering", 1)
    table(doc, [["Action", "Percentage of Achievement", "Comments"], ["None", "-", "First offering of this course"]])
    doc.add_heading("E. Overall Student Evaluation and Comments", 1)
    doc.add_paragraph("No survey: this course is synthetic.")
    doc.add_heading("F. Course Improvement Plan", 1)
    table(doc, [["Recommendations", "Actions", "Needed Support"],
                ["Raise outcome 2.2", "Add a weekly marked SQL exercise in the laboratory", "Laboratory assistant"],
                ["Raise outcome 1.2", "Add a worked example for each normal form", "None"]])  # fmt: skip
    doc.save(HERE / "expected-report.docx")


if __name__ == "__main__":
    assert sum(h for _, h in TOPICS) == 60, "topic hours must equal the contact hours"
    specification()
    questions()
    report()
