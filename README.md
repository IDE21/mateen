<div dir="rtl">

# متين

أداة محلية مفتوحة المصدر تساعد عضو هيئة التدريس في ملف جودة المقرر. تأخذ إعداد المقرر ودرجات البنود، وتحسب تحقق مخرجات التعلم (CLOs)، وتطلع ثلاثة ملفات:

- `matrix.xlsx`: مصفوفة المخرجات بمعادلات ظاهرة تقدر تراجعها.
- تقرير مقرر Word بالإنجليزي، مسودة تكمل خاناتها بنفسك.
- `audit.json`: مصدر كل رقم، وبصمة ملفات الإدخال.

## حدودها الآن

- نسخة أولى من سطر الأوامر: مقرر واحد وشعبة واحدة.
- التقرير مسودة مستقلة بأقسام نموذج TP-154 الستة وترتيبها، وليس النموذج الرسمي.
- الخانات النصية تبقى `[To be completed by the instructor]`، إلا اللي تقبله بنفسك من مسودات النموذج المحلي (اختيارية).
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

إذا عندك كشف بطلابك (`.xlsx` فيه عمود `الاسم` أو `الرقم الجامعي`)، أعطه لمتين يجهّز لك الصفوف:

</div>

```bash
uv run --project core mateen template course.toml --students class-list.xlsx --out grades.xlsx
```

<div dir="rtl">

كل طالب له صف ورمز عشوائي، وخانة لكل سؤال. وإذا كان في الكشف مجموع كل اختبار (عمود باسم الاختبار في `course.toml`)، ينسخه متين جنب درجات الأسئلة. إذا ما طابق جمع الأسئلة المجموع، تحمرّ الخانة في Excel، ويوقف `mateen build` ويعطيك مكانها. المجموع للفحص فقط ولا يدخل في النتائج، وما يكشف كل خطأ: غلطتين ممكن تعوّض وحدة الثانية.

الأمر ما يكتب فوق ملف موجود. عبّ ورقة `Grades`، وورقة `Guide` فيها شرح البنود:

| القيمة | معناها |
|---|---|
| رقم | درجة البند |
| `absent` | غائب، تنحسب صفر |
| `excused` | معذور، البند يطلع من حساب الطالب |
| فاضية | خطأ يوقف العمل، إلا لطالب حالته `withdrawn` أو `denied` أو `in progress` أو `incomplete` |

### معلومات التقرير (اختيارية)

معلومات ما يعرفها إلا أنت. أضفها في `course.toml`، واللي ما تكتبه يبقى `[To be completed by the instructor]`، إلا التاريخ فيصير تاريخ اليوم:

</div>

```toml
[report]
location = "Main campus"
sections = 1
date = 2026-12-24
student_evaluation = "Students asked for more laboratory time."

[[previous_actions]]        # ما وعدت به المرة الماضية
action = "Add a weekly quiz"
achieved = 0.8              # 80%
comment = "Weeks 3 to 13"
```

<div dir="rtl">

إذا كانت أول مرة يُدرّس فيها المقرر، اكتب `first_offering = true` بدل `[[previous_actions]]`.

## النافذة (تجريبية)

</div>

```bash
uv run --project core --extra app mateen-app
```

<div dir="rtl">

- تختار ملف المقرر وكشف الدرجات، ويطلع التقرير والمصفوفة في مجلد جديد جنب كشف الدرجات. كل تشغيل له مجلده، فما يستبدل ملفًا عدّلته.
- النموذج المحلي اختياري. اقتراحاته تطلع في `drafts.xlsx`، وما تدخل التقرير إلا إذا قبلتها واخترت الملف في تشغيل ثاني.
- نسخة Windows تنبني في GitHub Actions، من `windows` ثم `Mateen-windows`. غير موقّعة، فممكن يحذّرك Windows منها.
- إدخال الصور للحين من الأوامر فقط، ورسائل الأغلاط بالإنجليزي.

## الدرجات من الصور (تجريبي)

بدل كتابة الدرجات، تقدر تطبع مربع درجات لكل طالب، تكتب فيه بيدك، وتصوّره. يقرأ الأرقام العربية (١٢٣) والإنجليزية (123).

</div>

```bash
uv run --project core mateen boxes course.toml grades.xlsx --assessment midterm --out boxes.docx
```

```bash
uv run --project core mateen photos course.toml grades.xlsx photos/ --assessment midterm --digits arabic --reader mark-reader.onnx --out grades-read.xlsx
```

<div dir="rtl">

- ورقة `Photos` في الملف الناتج فيها صورة كل مربع وجنبها الدرجات المقروءة، واللي يحتاج انتباهك أول. قارنها واكتب `yes`، لأن `mateen build` ما يشتغل قبلها.
- الدرجة غير الواضحة تبقى فاضية، والدرجة اللي كتبتها بنفسك ما تتغير.
- الدرجات من نصف ومضاعفاته، والاختبار إلى 40 درجة. درجة مثل 7.25 اكتبها بيدك.
- احفظ الصور JPG. الآيفون يحفظ HEIC إلا إذا اخترت «الأكثر توافقًا» من إعدادات الكاميرا، ومتين يذكر لك أي ملف ما قرأه.
- الصورة الوحدة تكفي لأكثر من مربع، وما يقرأ درجات خارج المربع المطبوع.
- المربع نفسه عليه رمز الطالب بدون اسمه، لكن ملف الطباعة فيه الأسماء، فخله عندك.
- ملف القارئ `mark-reader.onnx` غير مرفق، لأن ترخيص بعض بيانات تدريبه غير واضح. وما تجرّب على صور جوال حقيقية بعد.

## مسودات التعليقات (اختيارية)

نموذج صغير على جهازك يقترح خطوات تحسين وتوصيات. متين يكتب جمل النتائج بنفسه، والنموذج ما يشوف النتائج ولا بيانات الطلاب، وما يدخل التقرير إلا اللي تقبله.

تحتاج [llama.cpp](https://github.com/ggml-org/llama.cpp) وملف نموذج GGUF تنزّلهما بنفسك. جرّبناه بنموذج [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) (3 GB) على Mac فقط، وما تجرّب على Windows بعد.

</div>

```bash
uv run --project core mateen draft course.toml grades.xlsx --model Qwen3.5-4B-Q4_K_M.gguf --out drafts.xlsx
```

<div dir="rtl">

افتح `drafts.xlsx`، عدّل النصوص، واكتب `accept` أو `reject` في عمود Decision. ثم:

</div>

```bash
uv run --project core mateen build course.toml grades.xlsx --drafts drafts.xlsx --out out
```

<div dir="rtl">

إذا تغيرت النتائج بعد المسودات، يرفضها البرنامج ويطلب منك تعيد `mateen draft`. وتقدر تضيف `standard = "..."` لأي مخرج في `course.toml` عشان يظهر رمز المعيار المرتبط فيه.

## طريقة الحساب

الطالب حقق المخرج إذا جاب 80% أو أكثر من وزن بنوده، والمستوى الفعلي هو عدد المحققين على عدد المحتسبين. الحد في `course.toml` مع مصدره، فتأكد إنه يطابق المعمول به في كليتك. التقديرات من مجموع الدرجات بدون تقريب.

## بيانات الطلاب

البرنامج يشتغل على جهازك ولا يتصل بالإنترنت، والنموذج يشتغل على الجهاز نفسه. لا تكتب أسماء ولا أرقاماً جامعية في `student_key`، واستخدم رموزاً عشوائية، لأن المصفوفة تعرضها. إذا جهّزت الملف من كشف طلابك، تبقى الأسماء والأرقام في `grades.xlsx` عندك فقط وما تنتقل للمصفوفة ولا التقرير ولا `audit.json`، فلا تشارك هذا الملف. ولا ترفع درجات حقيقية لهذا المستودع. بيانات المثال كلها مصطنعة.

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
- Written fields stay `[To be completed by the instructor]`, except wording you accept from the optional local-model drafts.
- Mateen is not affiliated with any university. Check the results before you rely on them.

## Run it

With [uv](https://docs.astral.sh/uv/) installed, run the `mateen build` command shown above from the repository folder. For your own course, copy the example `course.toml` and edit it to match your approved specification. Then run the `mateen template` command above to get an empty grade file with the right headings (it never overwrites a file), and fill in its `Grades` sheet.

With `--students class-list.xlsx`, the file comes with one row per student from your own list (a column headed `name` or `student id`, in English or Arabic), a random code for each, and any assessment totals found under the assessment's name. If the marks of the questions do not add up to a total, the cell turns red in Excel and `mateen build` stops and names it. Totals are only a check, and two mistakes can cancel out.

A blank cell for an active student is an error, `absent` counts as zero, and `excused` leaves the item out for that student.

If the matrix looks empty in a preview, open it in Excel and choose Enable Editing so it calculates the formulas.

A student achieves an outcome with at least 80% of its marks. The threshold and its source are set in `course.toml`; confirm they match your college's rule.

## The window (trial)

`uv run --project core --extra app mateen-app` opens Mateen in a window: choose the course file and the grade sheet, and it writes the report and matrix to a new folder beside the grade sheet. A local model is optional. The `windows` workflow builds an unsigned Windows program and runs it.

## Marks from photos (experimental)

`mateen boxes` prints a mark box for each student, and `mateen photos` reads the marks you wrote in them, in Arabic-Indic or Western digits (commands above). The result has a `Photos` sheet with a picture of each box beside the marks read; `mateen build` refuses the file until you type `yes` beside every one. Unclear marks stay empty, and marks you typed are kept. Marks go in halves, up to 40 per assessment. The box holds a code, not a name, but the printing file shows names.

The reader file is not included, because the licence of part of its training data is unclear. It has not been tried on real phone photos.

## Drafts from a local model (optional)

`mateen draft` runs a small model on your computer to suggest next steps and an improvement plan. Mateen writes every sentence about results itself; the model sees no results and no student data. Review `drafts.xlsx`, set Decision to `accept` or `reject`, then pass it to `mateen build --drafts`. Only accepted rows reach the report, and drafts written for different results are refused.

You supply [llama.cpp](https://github.com/ggml-org/llama.cpp) and a GGUF model. Tried with [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) (3 GB) on a Mac; not yet tried on Windows.

An optional `standard = "..."` on a CLO shows the code of the standard you link it to.

## Student data

Mateen contacts no other computer. `mateen draft` talks to the model over 127.0.0.1 only. Use random codes in `student_key`, never names or university IDs, because the matrix shows them. A grade file made from your class list also holds names and numbers: they never reach the matrix, report or audit file, but keep that file to yourself. Do not commit real grades. The example data is synthetic.

## Development

```bash
cd core && uv run pytest
```

The workbook tests recalculate formulas with LibreOffice, so `soffice` must be on your PATH.

## License

[Apache-2.0](LICENSE)
