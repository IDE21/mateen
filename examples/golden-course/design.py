"""The answers of the golden course, decided first. Everything here is invented.

make.py finds marks that fit this design, and verify.py recomputes the answers from the marks.
None of these files imports mateen: an error in Mateen cannot hide in its own answer key.
"""

COURSE = {
    "code": "CS3315", "title": "Database Systems", "program": "Computer Science",
    "department": "Example Department", "college": "Example College",
    "institution": "Example University (synthetic)", "academic_year": "2026-2027", "semester": "First",
    "instructor": "Example Instructor", "coordinator": "Example Coordinator", "section": "01",
}  # fmt: skip
REPORT = {"location": "Main campus", "sections": 1, "date": "2026-12-24"}
THRESHOLD = "0.80"
THRESHOLD_SOURCE = "Synthetic course policy: 80% of the marks available for the outcome"

# id: (name, course weight, week)
ASSESSMENTS = {
    "quizzes": ("Quizzes", 10, "4, 10"),
    "midterm": ("Midterm exam", 25, "7"),
    "project": ("Group project", 20, "13"),
    "final": ("Final exam", 45, "16"),
}

# code: (domain, text, PLO, target in percent)
CLOS = {
    "1.1": ("knowledge", "Explain the main concepts of database systems: data models, keys and transactions", "K1", 75),
    "1.2": ("knowledge", "Describe the normal forms and the update anomalies that each one prevents", "K2", 70),
    "2.1": ("skills", "Design a relational database from written requirements using an entity-relationship model", "S1", 75),
    "2.2": ("skills", "Write SQL statements that define, query and change data", "S2", 65),
    "2.3": ("skills", "Improve the speed of a query using indexes and execution plans", "S3", 66),
    "3.1": ("values", "Work responsibly in a team to deliver a shared database project", "V1", 80),
}

# id: (assessment, max mark, CLO, course marks it carries, question)
ITEMS = {
    "quiz_1": ("quizzes", 10, "1.1", 5, "Define the term data model. Then state the difference between a primary key and a foreign key."),
    "quiz_2": ("quizzes", 10, "1.2", 5, "State what an insertion anomaly is, and name the normal form that removes partial dependencies."),
    "midterm_q1": ("midterm", 10, "1.1", 5, "Explain the four ACID properties of a transaction, with one short example for each."),
    "midterm_q2": ("midterm", 10, "1.2", 5, "Describe second and third normal form. For each one, name an update anomaly that it prevents."),
    "midterm_q3": ("midterm", 20, "2.1", 10, "A clinic keeps records of doctors, patients and appointments, as described below. Draw the entity-relationship diagram and convert it to a relational schema."),
    "midterm_q4": ("midterm", 10, "2.2", 5, "Write the SQL statements that create the Appointment table and list every appointment of one doctor in date order."),
    "project_design": ("project", 16, "2.1", 8, "Project part A: from the client's written requirements, produce the entity-relationship model and the relational schema of the system."),
    "project_sql": ("project", 12, "2.2", 6, "Project part B: submit an SQL script that creates the tables, inserts sample rows and answers the ten questions of the client."),
    "project_team": ("project", 12, "3.1", 6, "Project part C: team record. Marked on shared tasks, kept deadlines, meeting notes and the evaluation by the other members."),
    "final_q1": ("final", 8, "1.1", 6, "Explain how the relational data model differs from the hierarchical one, and what makes a key a candidate key."),
    "final_q2": ("final", 8, "1.2", 6, "Describe Boyce-Codd normal form and the deletion anomaly that can remain in third normal form."),
    "final_q3": ("final", 16, "2.1", 12, "Read the requirements of the library below. Design its database: entities, relationships, cardinalities and the final relations."),
    "final_q4": ("final", 16, "2.2", 12, "Using the given tables, write SQL statements to raise a price, to join two tables, and to count the orders of each customer."),
    "final_q5": ("final", 12, "2.3", 9, "The execution plan below shows a full table scan. Choose an index, and show from the new plan why the query becomes faster."),
}  # fmt: skip

# Students counted and students who achieved the outcome. 40 are active; one of them is excused
# from the only item of 2.3, so 39 are counted there.
ACHIEVED = {"1.1": (30, 40), "1.2": (27, 40), "2.1": (32, 40), "2.2": (23, 40), "2.3": (26, 39), "3.1": (36, 40)}

# The 38 active students with a full record. Two more active students are excused from an item (Incomplete).
GRADES = {"A+": 4, "A": 5, "B+": 6, "B": 6, "C+": 5, "C": 4, "D+": 3, "D": 3, "F": 2}
STATUS = {"denied": 3, "withdrawn": 3, "incomplete": 2}
STARTED = 48

# Every figure the report must show, written by hand from the two tables above.
SHOWN = {
    "started": "48",
    "completed": "38",
    "grades": {
        "A+": ("4", "8.3%"), "A": ("5", "10.4%"), "B+": ("6", "12.5%"), "B": ("6", "12.5%"), "C+": ("5", "10.4%"),
        "C": ("4", "8.3%"), "D+": ("3", "6.3%"), "D": ("3", "6.3%"), "F": ("2", "4.2%"),
        "Denied": ("3", "6.3%"), "In Progress": ("0", "0.0%"), "Incomplete": ("4", "8.3%"),
        "Pass": ("36", "75.0%"), "Fail": ("2", "4.2%"), "Withdrawn": ("3", "6.3%"),
    },
    # target, actual, target met
    "clos": {
        "1.1": ("75.0%", "75.0%", "Yes"), "1.2": ("70.0%", "67.5%", "No"), "2.1": ("75.0%", "80.0%", "Yes"),
        "2.2": ("65.0%", "57.5%", "No"), "2.3": ("66.0%", "66.7%", "Yes"), "3.1": ("80.0%", "90.0%", "Yes"),
    },
}  # fmt: skip

# Cases that a wrong calculation gets wrong. marks: fixed marks. won/lost: the outcome this student must
# achieve or miss. total: exact course total. "why" says which mistake the case catches.
TRAPS = [
    dict(grade="A+", total=95, why="total is exactly 95: A+ starts at 95"),
    dict(grade="A", total=94.875, why="total is 94.875: rounding it to 95 would give A+"),
    dict(grade="A", total=90, why="total is exactly 90: A starts at 90"),
    dict(grade="B", total=80, why="total is exactly 80: B starts at 80"),
    dict(grade="D", total=60, why="total is exactly 60: the lowest pass"),
    dict(grade="F", total=59.875, why="total is 59.875: rounding it to 60 would pass the student"),
    dict(grade="B+", lost="1.1", marks={"quiz_1": 10, "midterm_q1": 10, "final_q1": 3},
         why="23 of 28 raw marks (82%) but 12.25 of 16 course marks (77%): item weights decide"),
    dict(grade="B", won="1.1", marks={"quiz_1": 4, "midterm_q1": 10, "final_q1": 8},
         why="22 of 28 raw marks (79%) but 13 of 16 course marks (81%): item weights decide"),
    dict(grade="B", won="2.1", marks={"midterm_q3": 20, "project_design": 16, "final_q3": 8},
         why="24 of 30 course marks is exactly 80%: at least, not more than"),
    dict(grade="B+", won="2.3", marks={"final_q5": 9.6}, why="9.6 of 12 is exactly 80%, and 9.6 has no exact binary form"),
    dict(grade="B", lost="2.3", marks={"final_q5": 9.5}, why="9.5 of 12 is 79.2%: just below the limit"),
    dict(grade="C+", lost="1.1", marks={"quiz_1": "absent", "midterm_q1": 10, "final_q1": 8},
         why="absent counts as 0: 11 of 16. Leaving the quiz out would give 11 of 11"),
    dict(grade=None, won="2.1", marks={"midterm_q3": "excused", "project_design": 14, "final_q3": 12},
         why="excused leaves the item out: 16 of 20 is 80%. Counting it as 0 would give 16 of 30"),
    dict(grade=None, marks={"final_q5": "excused"}, why="excused from the only item of 2.3: not counted there, so 39 and not 40"),
]  # fmt: skip
