# محرك متين Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** أمر واحد يحول إعداد المقرر ودرجاته إلى مصفوفة Excel ومسودة تقرير Word وملف تدقيق.

**Architecture:** حزمة Python في `core/`. القراءة والتحقق ينتجان كائنات ثابتة، ودالة حساب نقية تنتج النتائج، وثلاثة كتّاب مستقلين يكتبون الملفات. الواجهة لاحقاً تنادي نفس الأمر.

**Tech Stack:** Python ≥ 3.12، uv، openpyxl، python-docx، pytest، وLibreOffice للاختبار فقط.

**Spec:** `docs/superpowers/specs/2026-12-24-clo-engine-design.md`

## Global Constraints

- الحساب بـ `fractions.Fraction`. كل رقم مقروء يتحول بـ `Fraction(str(value))`.
- حد الإتقان 80%، والمقارنة `>=` قبل أي تقريب.
- لا اتصال شبكة، ولا `student_key` في رسائل الخطأ أو `audit.json`.
- نصوص التقرير والمصفوفة بالإنجليزي.
- لا نص ولا قالب ولا شعار منسوخ من الجامعة.
- رسائل الكوميت بدون `Co-Authored-By`.

## Review Focus

1. رموز مخرجات متشابهة (`1.1` و`1.10`): كل واحد ينحسب لحاله، في المحرك وفي معادلات Excel (المهمتان 2 و3).
2. درجة أعلى من القصوى أو سالبة أو نص غير معروف: خطأ يذكر الخلية (المهمة 1).
3. `student_key` مكرر أو صفوف فاضية آخر الورقة: المكرر خطأ، والفاضي يُتجاهل (المهمة 1).
4. كل الطلاب منسحبون: المستوى الفعلي `None` ويظهر `N/A`، بلا قسمة على صفر (المهمتان 2 و4).
5. نص يبدأ بـ `=` في اسم المقرر أو رمز الطالب: ينكتب نصاً في Excel لا معادلة (المهمة 3).

## الملفات

| الملف | مسؤوليته |
|---|---|
| `core/src/mateen/model.py` | أنواع البيانات والأخطاء |
| `core/src/mateen/inputs.py` | قراءة الملفين والتحقق |
| `core/src/mateen/assessment.py` | الحساب النقي |
| `core/src/mateen/matrix.py` | كتابة Excel |
| `core/src/mateen/report.py` | كتابة Word |
| `core/src/mateen/audit.py` | كتابة التدقيق |
| `core/src/mateen/cli.py` | الأمر `mateen build` |
| `core/tests/conftest.py` | الحالة الذهبية |
| `examples/data-structures/` | المثال المصطنع ومولّده |

## الحالة الذهبية (محسوبة يدوياً)

ميد 40: `m1` (من 20، مخرج 1.1) و`m2` (من 20، مخرج 2.1). فاينل 60: `f1` (من 30، مخرج 1.1) و`f2` (من 30، مخرج 2.1). وزن كل مخرج 50 وحده 40. المستهدف 0.75 للمخرجين.

| الطالب | m1 | m2 | f1 | f2 | نقاط 1.1 | نقاط 2.1 | المجموع |
|---|---|---|---|---|---|---|---|
| S1 | 20 | 20 | 30 | 30 | 50 نعم | 50 نعم | 100 A+ |
| S2 | 16 | 10 | 24 | 15 | 40 نعم | 25 لا | 65 D+ |
| S3 | 15 | 20 | 24 | 30 | 39 لا | 50 نعم | 89 B+ |
| S4 | absent | 20 | 30 | 30 | 30 لا | 50 نعم | 80 B |
| S5 | excused | 20 | 24 | 30 | 24 من 30 نعم | 50 نعم | Incomplete |
| S6 (withdrawn) | | | | | خارج | خارج | Withdrawn |

النتيجة: 1.1 = 3/5 = 60% (تحت المستهدف). 2.1 = 4/5 = 80% (حقق المستهدف).

---

### Task 1: النموذج وقراءة المدخلات

**Files:** Create `core/pyproject.toml`, `core/src/mateen/{__init__,model,inputs}.py`, `core/tests/{conftest,test_inputs}.py`, `.gitignore`, `LICENSE` (Apache-2.0)

**Interfaces — Produces:**

```python
# model.py  (كلها @dataclass(frozen=True))
class Assessment: id: str; name: str; weight: Fraction
class Clo: code: str; domain: str; text: str; plo: str; target: Fraction | None
class Item: id: str; assessment: str; max: Fraction; clo: str
class Course: code: str; title: str; program: str; department: str; college: str
    institution: str; academic_year: str; semester: str; instructor: str
    coordinator: str; section: str; threshold: Fraction; threshold_source: str
    assessments: tuple[Assessment, ...]; clos: tuple[Clo, ...]; items: tuple[Item, ...]
class Student: key: str; status: str; row: int; scores: dict[str, Fraction | str]
    # status: active|withdrawn|denied|incomplete ؛ القيمة النصية: "absent"|"excused"
class InputError(Exception): problems: list[str]
# inputs.py
def load_course(path: Path) -> Course
def load_grades(path: Path, course: Course) -> tuple[list[Student], list[str]]  # الطلاب والتنبيهات
```

`course.toml`: جداول `[course]` و`[policy]` (`mastery_threshold`, `source`) و`[[assessments]]` و`[[clos]]` و`[[items]]` بنفس أسماء الحقول. `domain` واحد من `knowledge|skills|values`. حالة الطالب الفاضية تعني `active`.

- [ ] **Step 1: اكتب الاختبارات.** `conftest.py` يوفر `golden_dir` (يكتب `course.toml` و`grades.xlsx` للحالة الذهبية في `tmp_path`) و`write_grades(rows)`.

```python
def test_golden_loads(golden_dir):
    c = load_course(golden_dir / "course.toml")
    students, warnings = load_grades(golden_dir / "grades.xlsx", c)
    assert c.threshold == Fraction(4, 5) and len(students) == 6 and warnings == []
    assert students[3].scores["m1"] == "absent" and students[5].status == "withdrawn"
```

ولكل حالة تالية اختبار باسمها يتوقع `InputError` وفي `problems` النص المذكور:
`test_weights_not_100` (ميد 30) → `90`؛ `test_item_unknown_clo` → رمز البند؛ `test_clo_without_items` → رمز المخرج؛ `test_assessment_without_items` → رمز التقييم؛ `test_numeric_clo_code` (`code = 1.1` بلا اقتباس) → `code`؛ `test_duplicate_ids` → الرمز المكرر؛ `test_blank_cell_active` → `C2`؛ `test_score_above_max` و`test_negative_score` و`test_unknown_text` → `C2`؛ `test_missing_item_column` → اسم العمود؛ `test_unknown_column` (عمود `Name`) → `Name`؛ `test_duplicate_student_key` → `A3` والرسالة بلا قيمة المفتاح؛ `test_no_students` → `Grades`.
وأيضاً: `test_all_problems_reported_together` (خطآن = رسالتان)، `test_trailing_blank_rows_ignored`، `test_university_id_warns` (مفتاح `443001234` يعطي تنبيهاً فيه `A2` بلا الرقم)، `test_formula_cell_rejected` (خلية `=10+5` → `C2`).

- [ ] **Step 2:** `cd core && uv run pytest tests/test_inputs.py` والمتوقع: فشل الاستيراد.
- [ ] **Step 3: نفّذ** `model.py` و`inputs.py`. TOML بـ `tomllib.load(f, parse_float=str)`. Excel يُفتح بـ `data_only=False` عشان تنكشف المعادلات. اجمع كل المشاكل ثم ارفع `InputError` مرة واحدة.
- [ ] **Step 4:** نفس الأمر، والمتوقع: الكل ناجح.
- [ ] **Step 5:** `git commit -m "feat: read and validate course and grade files"`

### Task 2: الحساب

**Files:** Create `core/src/mateen/assessment.py`, `core/tests/test_assessment.py`

**Interfaces — Consumes:** أنواع المهمة 1. **Produces:**

```python
@dataclass(frozen=True)
class CloResult: clo: Clo; weight: Fraction; achieved: int; counted: int
    actual: Fraction | None; met_target: bool | None   # None إذا غاب المستهدف أو الفعلي
@dataclass(frozen=True)
class Results: clos: tuple[CloResult, ...]; distribution: dict[str, int]; started: int; completed: int
def item_weight(course: Course, item: Item) -> Fraction
def evaluate(course: Course, students: list[Student]) -> Results
```

مفاتيح `distribution` بالترتيب: `A+ A B+ B C+ C D+ D F Denied Incomplete Pass Fail Withdrawn`. `Pass` من D وفوق. `started` كل الصفوف، و`completed` من له تقدير حرفي.

- [ ] **Step 1: اكتب الاختبارات.**

```python
def test_golden(golden):            # golden = (course, students)
    r = evaluate(*golden)
    assert [(c.achieved, c.counted, c.actual, c.met_target) for c in r.clos] == [
        (3, 5, Fraction(3, 5), False), (4, 5, Fraction(4, 5), True)]
    d = r.distribution
    assert (d["A+"], d["B+"], d["B"], d["D+"], d["Incomplete"], d["Withdrawn"]) == (1, 1, 1, 1, 1, 1)
    assert (d["Pass"], d["Fail"], r.started, r.completed) == (4, 0, 6, 4)
```

و: `test_item_weight_scales` (بندان من 20 و40 في تقييم وزنه 30 → 10 و20)؛ `test_exact_threshold_counts` (بندان من 0.2 و0.8 لنفس المخرج، والدرجتان 0.1 و0.7 → حقق بالضبط 80%، و0.1 و0.69 → لم يحقق)؛ `test_similar_codes_kept_apart` (`1.1` و`1.10`)؛ `test_fully_excused_not_counted`؛ `test_all_withdrawn` (`actual is None`, `met_target is None`)؛ `test_no_target` (`met_target is None`)؛ `test_grade_boundaries` (95, 94.9, 60, 59.9 → A+, A, D, F).

- [ ] **Step 2:** `uv run pytest tests/test_assessment.py` والمتوقع: فشل.
- [ ] **Step 3: نفّذ** `item_weight` و`evaluate` حسب قواعد الحساب في التصميم.
- [ ] **Step 4:** نفس الأمر، والمتوقع: الكل ناجح.
- [ ] **Step 5:** `git commit -m "feat: compute CLO attainment"`

### Task 3: مصفوفة Excel

**Files:** Create `core/src/mateen/matrix.py`, `core/tests/test_matrix.py`

**Interfaces — Produces:** `def write_matrix(path: Path, course: Course, students: list[Student], results: Results) -> None`

الأوراق: `Mapping` (البند، التقييم، القصوى، الوزن، المخرج، PLO)، `Scores` (المدخل كما هو)، `Points` (نقاط كل بند بمعادلة)، `Achievement` (لكل مخرج أعمدة `earned / available / achieved`، وتحتها `Target` و`Students achieved` و`Students counted` و`Actual level`). الصف 1 في `Points` رموز البنود، والصف 2 رموز المخرجات نصاً، والصف 3 الأوزان، والطلاب من الصف 4 في `Points` و`Achievement`. حد الإتقان في `Achievement!B1` والمعادلات تشير له.

معادلات مثبتة (الصف `r`، والمخرج في `E$2`، و`$Z` آخر عمود):

```text
Points:    =IF(Scores!C2="excused","",IF(Scores!C2="absent",0,Scores!C2/<max>*C$3))
earned:    =SUMPRODUCT(--(Points!$C$2:$Z$2=E$2),Points!$C4:$Z4)
available: =SUMPRODUCT((Points!$C$2:$Z$2=E$2)*(Points!$C4:$Z4<>""),Points!$C$3:$Z$3)
achieved:  =IF(avail=0,"",IF(earned>=$B$1*avail-0.000000001,1,0))
actual:    =IF(COUNT(range)=0,"N/A",SUM(range)/COUNT(range))
```

الطلاب غير النشطين في `Scores` فقط، ولا يدخلون `Points` ولا `Achievement`. لذلك صف الطالب في معادلة `Points` هو صفه الفعلي في `Scores`، مو نفس رقم صفه في `Points`.

- [ ] **Step 1: اكتب الاختبارات.** `recalc(path)` يحول الملف بـ `soffice --headless --convert-to xlsx` في مجلد ثانٍ ويقرؤه بـ `data_only=True`. غياب `soffice` يفشل الاختبار برسالة واضحة ولا يتخطاه.
`test_golden_formulas_match_engine`: الفعلي بعد إعادة الحساب 0.6 و0.8 (تقريب 1e-9)، والمحققون 3 و4؛ `test_no_error_values`: لا خلية تبدأ بـ `#`؛ `test_similar_codes`: نفس حالة المهمة 2 عبر Excel؛ `test_text_starting_with_equals`: عنوان `=1+1` نوع خليته نص؛ `test_all_withdrawn`: `N/A`.
- [ ] **Step 2:** `uv run pytest tests/test_matrix.py` والمتوقع: فشل.
- [ ] **Step 3: نفّذ** `write_matrix`. النص المدخل ينكتب بـ `data_type = "s"`.
- [ ] **Step 4:** نفس الأمر، والمتوقع: الكل ناجح.
- [ ] **Step 5:** `git commit -m "feat: write CLO matrix workbook"`

### Task 4: تقرير Word

**Files:** Create `core/src/mateen/report.py`, `core/tests/test_report.py`

**Interfaces — Produces:** `def write_report(path: Path, course: Course, results: Results) -> None` و`def report_filename(course: Course) -> str` (`Data Structures`, `DS2221`, `01` → `DataStructures-2221-01.docx`)

السطر الأول بالضبط: `DRAFT - Generated by Mateen. This is not the official TP-154 form.` ثم جدول هوية المقرر، ثم العناوين: `A. Student Results`، `B. Course Learning Outcomes`، `C. Topics Not Covered`، `D. Course Improvement Plan`. جدول B: `Code | CLO | Related PLO | Assessment Methods | Targeted Level | Actual Level | Comment`، وطرق التقييم أسماء التقييمات المرتبطة بالمخرج. النسب بصيغة `60.0%`.

- [ ] **Step 1: اكتب الاختبارات** بقراءة الملف الناتج: `test_banner_first`؛ `test_sections_in_order`؛ `test_golden_values` (صف 1.1: `75.0%` و`60.0%`؛ صف 2.1: `80.0%`؛ جدول التقديرات A+ = 1 ونسبته من `started` = `16.7%`)؛ `test_no_invented_text` (خانة التعليق وأقسام C وD فيها `[To be completed by the instructor]`)؛ `test_missing_target` (`Not provided`)؛ `test_all_withdrawn` (`N/A`)؛ `test_report_filename`، ومعه عنوان فيه `/` ينتج اسماً بلا `/`.
- [ ] **Step 2:** `uv run pytest tests/test_report.py` والمتوقع: فشل.
- [ ] **Step 3: نفّذ** الدالتين.
- [ ] **Step 4:** نفس الأمر، والمتوقع: الكل ناجح.
- [ ] **Step 5:** `git commit -m "feat: write draft course report"`

### Task 5: التدقيق والأمر والمثال

**Files:** Create `core/src/mateen/{audit,cli}.py`, `core/tests/test_cli.py`, `examples/data-structures/{course.toml,make_grades.py,grades.xlsx}`; Modify `README.md`

**Interfaces — Produces:** `def write_audit(path: Path, course: Course, results: Results, inputs: list[Path], students: list[Student]) -> None` والأمر `mateen build COURSE GRADES --out DIR`، والتنبيهات تنطبع في stderr.

`audit.json`: `mateen_version`، و`inputs` (الاسم و`sha256`)، و`policy` (الحد ومصدره)، و`clos`: لكل مخرج `code, achieved, counted, actual, target, rule, items, source_ranges` مثل `Grades!C2:C7`.

- [ ] **Step 1: اكتب الاختبارات.** `test_build_golden` (كود 0، والملفات الثلاثة موجودة، و`audit` يعطي 1.1 = `0.6`)؛ `test_bad_input` (كود 2، والمشكلة في stderr، ومجلد الإخراج بلا ملفات)؛ `test_failed_run_keeps_previous_output`؛ `test_no_student_keys_leak` (لا `S1`..`S6` في `audit.json` ولا stdout ولا stderr)؛ `test_no_network` (`socket.socket` معطل والبناء ينجح)؛ `test_example_builds` (المثال ينجح، و30 طالباً، ومجموع أوزان المخرجات 20، 20، 25، 25، 5، 5).
- [ ] **Step 2:** `uv run pytest tests/test_cli.py` والمتوقع: فشل.
- [ ] **Step 3: نفّذ.** اكتب الملفات في مجلد مؤقت داخل `--out` ثم انقلها بـ `os.replace` بعد نجاح الثلاثة. `make_grades.py` يستخدم `random.Random(1448)` ومفاتيح `S001`..`S030`، وفيه غائب ومعذور ومنسحب واحد على الأقل. نصوص المخرجات بصياغتنا، والأسماء `Example Instructor`.
- [ ] **Step 4:** `uv run pytest` والمتوقع: الكل ناجح. ثم `uv run mateen build ../examples/data-structures/course.toml ../examples/data-structures/grades.xlsx --out "$(mktemp -d)"`، وحوّل الملفين إلى PDF وافحصهما بالعين.
- [ ] **Step 5: README** عربي ثم إنجليزي: وش متين، حدوده، طريقة التشغيل، تنبيه بيانات الطلاب، الرخصة، وإنه غير تابع لأي جامعة.
- [ ] **Step 6:** `git commit -m "feat: add build command, audit file and example course"`
