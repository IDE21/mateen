<div dir="rtl">

# متين

أداة محلية مفتوحة المصدر تساعد عضو هيئة التدريس في ملف جودة المقرر. تأخذ إعداد المقرر ودرجات البنود، وتحسب تحقق مخرجات التعلم (CLOs)، وتطلع ثلاثة ملفات:

- `matrix.xlsx`: مصفوفة المخرجات بمعادلات ظاهرة تقدر تراجعها.
- تقرير مقرر Word بالإنجليزي، مسودة تكمل خاناتها بنفسك.
- `audit.json`: مصدر كل رقم، وبصمة ملفات الإدخال.

## حدودها الآن

- نسخة أولى من سطر الأوامر: مقرر واحد وشعبة واحدة.
- التقرير مسودة مستقلة، وليس نموذج TP-154 الرسمي.
- ما تكتب تعليقات ولا توصيات. الخانات النصية تبقى `[To be completed by the instructor]`.
- المشروع مستقل وغير تابع لأي جامعة. راجع النتائج قبل ما تعتمدها، فالمسؤولية تبقى عليك.

## التشغيل

تحتاج [uv](https://docs.astral.sh/uv/). من مجلد المستودع:

</div>

```bash
uv run --project core mateen build examples/data-structures/course.toml examples/data-structures/grades.xlsx --out out
```

<div dir="rtl">

إذا ظهرت أرقام المصفوفة فاضية في المعاينة، افتح الملف في Excel واضغط Enable Editing (تفعيل التحرير) عشان يحسب المعادلات.

لمقررك: انسخ `course.toml` من مجلد المثال وعدّله حسب التوصيف المعتمد، واكتب المستهدف (`target`) اللي يحدده منسق المقرر. ثم جهّز ملف درجات فاضي بعناوينه الصحيحة:

</div>

```bash
uv run --project core mateen template course.toml --out grades.xlsx
```

<div dir="rtl">

الأمر ما يكتب فوق ملف موجود. عبّ ورقة `Grades`، وورقة `Guide` فيها شرح البنود:

| القيمة | معناها |
|---|---|
| رقم | درجة البند |
| `absent` | غائب، تنحسب صفر |
| `excused` | معذور، البند يطلع من حساب الطالب |
| فاضية | خطأ يوقف العمل، إلا لطالب حالته `withdrawn` أو `denied` أو `incomplete` |

## طريقة الحساب

الطالب حقق المخرج إذا جاب 80% أو أكثر من وزن بنوده، والمستوى الفعلي هو عدد المحققين على عدد المحتسبين. الحد في `course.toml` مع مصدره، فتأكد إنه يطابق المعمول به في كليتك. التقديرات من مجموع الدرجات بدون تقريب.

## بيانات الطلاب

البرنامج يشتغل على جهازك ولا يتصل بالإنترنت. لا تكتب أسماء ولا أرقاماً جامعية في `student_key`، واستخدم رموزاً عشوائية، لأن المصفوفة تعرضها. ولا ترفع درجات حقيقية لهذا المستودع. بيانات المثال كلها مصطنعة.

</div>

---

# Mateen

An open-source tool that runs on your computer and helps university faculty with course-quality files. It reads a course setup and item grades, calculates learning-outcome (CLO) attainment, and writes:

- `matrix.xlsx`: the CLO matrix, with visible formulas you can check.
- A Word course report in English: a draft you complete yourself.
- `audit.json`: where every number came from, with hashes of the input files.

## Limits

- First command-line version: one course, one section.
- The report is an independent draft, not the official TP-154 form.
- It writes no comments or recommendations; those fields stay `[To be completed by the instructor]`.
- Mateen is not affiliated with any university. Check the results before you rely on them.

## Run it

With [uv](https://docs.astral.sh/uv/) installed, run the `mateen build` command shown above from the repository folder. For your own course, copy the example `course.toml` and edit it to match your approved specification. Then run the `mateen template` command above to get an empty grade file with the right headings (it never overwrites a file), and fill in its `Grades` sheet. A blank cell for an active student is an error, `absent` counts as zero, and `excused` leaves the item out for that student.

If the matrix looks empty in a preview, open it in Excel and choose Enable Editing so it calculates the formulas.

A student achieves an outcome with at least 80% of its marks. The threshold and its source are set in `course.toml`; confirm they match your college's rule.

## Student data

Mateen makes no network connections. Use random codes in `student_key`, never names or university IDs, because the matrix shows them. Do not commit real grades. The example data is synthetic.

## Development

```bash
cd core && uv run pytest
```

The workbook tests recalculate formulas with LibreOffice, so `soffice` must be on your PATH.

## License

[Apache-2.0](LICENSE)
