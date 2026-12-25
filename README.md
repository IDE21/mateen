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

لمقررك، أعطِ متين توصيف المقرر وأوراق الأسئلة (Word بصيغة `.docx` أو PDF، ملف لكل اختبار أو ملف واحد للكل)، ويجهّز لك ملف مراجعة:

</div>

```bash
uv run --project core mateen read specification.docx midterm.docx final.docx --out course.xlsx
```

<div dir="rtl">

يقرأ متين المخرجات والأوزان والأسئلة ودرجاتها، ويكتب جنب كل قيمة مكانها في ملفك. إذا أضفت `--model model.gguf` يقترح النموذج المحلي مخرج كل سؤال: يسأله مرتين بترتيبين للمخرجات، ويعيد السؤال بصيغة ثانية إذا ما كان واضح. وإذا تردد بين مخرجين يسأله عنهما لحالهما، وإذا بقي متردد يترك الخانة فاضية ويكتب لك الاحتمالات. وينبّهك إذا السؤال أو الورقة كلها تبان من مقرر ثاني. وإذا كان التوصيف يحدد التقييمات اللي تقيس كل مخرج، ينبّهك على السؤال اللي مخرجه ينقاس في تقييم ثاني. بدون النموذج تختار المخرج من القائمة.

افتح `course.xlsx` وعبّ الخانات الحمراء (ومنها المستهدف، لأن التوصيف ما يذكره)، وقارن كل ورقة بملفاتك، ثم اكتب `yes` جنب كل سؤال. متين يرفض الملف قبل ما تأكد كل سؤال. وبعدها استخدم `course.xlsx` مكان `course.toml` في كل الأوامر.

القراءة للنص فقط: السؤال اللي فيه صورة أو معادلة ينبّهك متين عليه. وملف PDF لازم يكون نصه حقيقي (محفوظ من Word مثلًا): الورق الممسوح والملف المقفول والصفحة بعمودين يرفضها ويقول لك السبب. ممكن يسقط بعض التشكيل من PDF. جُرّب على أربع توصيفات حقيقية من قسم واحد، أما أوراق الأسئلة فكلها مصطنعة.

وتقدر بدل هذا تنسخ `course.toml` من مجلد المثال وتعدّله بيدك. بعدها جهّز ملف درجات فاضي بعناوينه الصحيحة:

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

- تسحب ملفاتك كلها مرة وحدة أو تختارها (Word أو PDF)، ومتين يفرز التوصيف من أوراق الأسئلة، ويعرض كل سؤال تحت المخرج المقترح له. تصحّح الغلط، وتعبّي الناقص، وتأكّد الأسئلة مجموعة مجموعة، والسؤال اللي يخالف التوصيف لحاله. وزر «كمّل» يوديك لأقرب شي باقي. ما تنفتح المرحلة اللي بعدها إلا إذا ما بقي شي، ويقول لك وش الباقي.
- النموذج يربط الأسئلة وأنت تكمل بيانات المقرر، ويقول لك كم باقي تقريبًا. وإذا تردد بين مخرجين يعرضهما كأزرار، وأولها اللي يوافق التوصيف.
- كل تعديل ينحفظ في `course.xlsx` جنب التوصيف، فتقدر تكمل في Excel متى ما بغيت.
- بعدها تختار كشف الدرجات، أو يجهّز لك متين كشفًا فاضيًا تعبّيه. ويطلع التقرير والمصفوفة في مجلد جديد جنب كشف الدرجات. كل تشغيل له مجلده، فما يستبدل ملفًا عدّلته.
- النموذج المحلي اختياري، وبدونه تختار مخرج كل سؤال بنفسك. بعد التقرير تشوف نتيجة كل مخرج واقتراحات النموذج في نفس الشاشة: تعدّل، وتقبل أو ترفض، وما يدخل التقرير إلا اللي قبلته.
- النموذج تنزّله من زر «نزّله لي» داخل متين (3 GB، مرة وحدة، من Hugging Face). إذا انقطع النت أو وقّفته يكمّل من وين وقف، وما ينقبل الملف إلا إذا طابق النسخة اللي جرّبنا عليها. وتقدر تختار ملف نموذج عندك بدله.
- على Windows ثبّته بملف `Mateen-setup.exe`، ينبني في GitHub Actions من `windows` ثم `Mateen-windows`. يتثبّت لحسابك فقط وما يحتاج صلاحية مدير. غير موقّع، فممكن يحذّرك Windows منه أو يمنعه جهاز الجامعة. لتحديثه شغّل المثبّت الجديد فوق القديم، ويبقى النموذج والإعدادات. وعند الحذف يسألك عن النموذج، وما يلمس ملفات مقرراتك.
- إشعار التحديث: متين يسألك أول مرة إذا تبيه يشوف التحديثات. إذا وافقت يقرأ رقم آخر نسخة كل ما فتحته، وما يثبّت شي إلا إذا ضغطت «حدّث» وكان المثبّت موقّعًا بمفتاح متين. الإشعار ما يشتغل للحين، لأن المفتاح ما انعمل وما نزلت نسخة منشورة.
- يتذكر مكان النموذج ومعلومات آخر مقرر (مثل الفصل واسمك) في ملف إعدادات على جهازك، وما يعبّيها إلا إذا طلبت.
- إدخال الصور للحين من الأوامر فقط.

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

نموذج صغير على جهازك يقترح توصيات وخطة تحسين لكل مخرج ما وصل المستهدف، بلغة المقرر. متين يكتب جمل النتائج بنفسه، والنموذج ما يشوف النتائج ولا بيانات الطلاب، وما يدخل التقرير إلا اللي تقبله.

نسخة Windows فيها كل شي إلا النموذج، وتنزّله من داخلها. ومن الأوامر تحتاج [llama.cpp](https://github.com/ggml-org/llama.cpp) وملف نموذج GGUF تنزّلهما بنفسك. جرّبناه بنموذج [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) (3 GB) على Mac وعلى جهاز Windows في GitHub Actions، وما تجرّب على جهاز عضو هيئة تدريس بعد.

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

البرنامج والنموذج يشتغلون على جهازك. متين ما يتصل بالإنترنت إلا في حالتين باختيارك: زر تنزيل النموذج، والتحديثات إذا سمحت بها. وفي الحالتين ينزّل ملفات عامة وما يرسل شي من ملفاتك. لا تكتب أسماء ولا أرقاماً جامعية في `student_key`، واستخدم رموزاً عشوائية، لأن المصفوفة تعرضها. إذا جهّزت الملف من كشف طلابك، تبقى الأسماء والأرقام في `grades.xlsx` عندك فقط وما تنتقل للمصفوفة ولا التقرير ولا `audit.json`، فلا تشارك هذا الملف. ولا ترفع درجات حقيقية لهذا المستودع. بيانات المثال كلها مصطنعة.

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

With [uv](https://docs.astral.sh/uv/) installed, run the `mateen build` command shown above from the repository folder. For your own course, let Mateen read your specification and question papers (Word `.docx` or PDF):

```bash
uv run --project core mateen read specification.docx midterm.docx final.docx --out course.xlsx
```

It writes the outcomes, weights, questions and marks to a workbook, each with its place in your file. With `--model model.gguf` a local model also proposes the outcome of each question. It is asked twice, with the outcomes in two orders, and again in other words when the answer is not clear. If it hesitates between outcomes, it is asked about those alone; if it still hesitates, the cell stays empty and shows the candidates, the likeliest first. It also warns you when a question or a whole paper seems to belong to another course. If your specification says which assessments measure each outcome, Mateen marks a question whose outcome it measures elsewhere. Fill in the red cells, compare every sheet with your files, and type `yes` beside each question: Mateen refuses the workbook until you do. Then use `course.xlsx` wherever a command takes `course.toml`. Mateen reads text only: it tells you when a question holds a picture or an equation. A PDF needs real text, such as one saved from Word: scans, locked files and pages in two columns are refused with the reason, and some Arabic vowel signs may be lost. It has been tried on four real specifications from one department; the question papers were all synthetic.

You can also copy the example `course.toml` and edit it by hand. Then run the `mateen template` command above to get an empty grade file with the right headings (it never overwrites a file), and fill in its `Grades` sheet.

With `--students class-list.xlsx`, the file comes with one row per student from your own list (a column headed `name` or `student id`, in English or Arabic), a random code for each, and any assessment totals found under the assessment's name. If the marks of the questions do not add up to a total, the cell turns red in Excel and `mateen build` stops and names it. Totals are only a check, and two mistakes can cancel out.

A blank cell for an active student is an error, `absent` counts as zero, and `excused` leaves the item out for that student.

If the matrix looks empty in a preview, open it in Excel and choose Enable Editing so it calculates the formulas.

A student achieves an outcome with at least 80% of its marks. The threshold and its source are set in `course.toml`; confirm they match your college's rule.

## The window (trial)

`uv run --project core --extra app mateen-app` opens Mateen in a window, in Arabic, with four stages. Drop all your files at once, or choose them (Word or PDF); Mateen tells the specification from the papers and shows each question under its proposed outcome. Correct what is wrong, fill in what is missing and confirm the questions group by group, and one that contradicts the specification by itself: the next stage stays closed, and says why, until nothing is left. Then choose the grade sheet, or let Mateen make an empty one, and it writes the report and matrix to a new folder beside the grade sheet. Everything you change is saved in `course.xlsx`, so you can also go on in Excel. A local model is optional; without it you choose the outcomes yourself. It links the questions while you check the rest, and says about how long is left. Where it hesitates, the candidates are buttons, first the one that fits the specification. After the report the window shows the result of each outcome and the model's suggestions: edit, accept or reject each one, and only accepted text goes into the report. The window remembers, in a settings file on your computer, where the model is and the last course's facts (such as the semester and your name), and fills those in only when you ask. It does not read marks from photos yet.

A button brings the model (3 GB, once, from Hugging Face). After a stop or a lost connection it goes on from where it was, and only the exact file Mateen was measured with is accepted; you can also choose a model file of your own. On Windows, install with `Mateen-setup.exe`, which the `windows` workflow builds and tries: for your account only, without an administrator. It is unsigned, so Windows may warn about it and a managed computer may refuse it. To update, run the new installer over the old one; the model and settings stay. Removing Mateen asks about the model and never touches your course files.

Mateen can also tell you of a new version. It asks you first; then it reads one public file each time it opens, and installs only when you press the button and only what was signed with Mateen's own key. This is off until that key is made and a version is published. For the maker: `core/packaging/release.py` makes the key and signs a release.

## Marks from photos (experimental)

`mateen boxes` prints a mark box for each student, and `mateen photos` reads the marks you wrote in them, in Arabic-Indic or Western digits (commands above). The result has a `Photos` sheet with a picture of each box beside the marks read; `mateen build` refuses the file until you type `yes` beside every one. Unclear marks stay empty, and marks you typed are kept. Marks go in halves, up to 40 per assessment. The box holds a code, not a name, but the printing file shows names.

The reader file is not included, because the licence of part of its training data is unclear. It has not been tried on real phone photos.

## Drafts from a local model (optional)

`mateen draft` runs a small model on your computer to suggest next steps and an improvement plan for each outcome that missed its target, in the language of the course. Mateen writes every sentence about results itself; the model sees no results and no student data. Review `drafts.xlsx`, set Decision to `accept` or `reject`, then pass it to `mateen build --drafts`. Only accepted rows reach the report, and drafts written for different results are refused.

The Windows program holds everything but the model, which its button brings. For the commands you supply [llama.cpp](https://github.com/ggml-org/llama.cpp) and a GGUF model. Tried with [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) (3 GB) on a Mac and on a Windows machine of GitHub Actions; not yet on an instructor's computer.

An optional `standard = "..."` on a CLO shows the code of the standard you link it to.

## Student data

Mateen contacts no other computer, except when you press the button that brings the model, and to look for updates if you allowed it. Both only fetch public files, and send nothing about your course. `mateen draft` talks to the model over 127.0.0.1 only. Use random codes in `student_key`, never names or university IDs, because the matrix shows them. A grade file made from your class list also holds names and numbers: they never reach the matrix, report or audit file, but keep that file to yourself. Do not commit real grades. The example data is synthetic.

## Development

```bash
cd core && uv run pytest
```

The harder trials (exam layouts, planted errors, a second calculation of the figures, damaged files, and the local model) are in [core/trials](core/trials/README.md).

The workbook tests recalculate formulas with LibreOffice, so `soffice` must be on your PATH.

## License

[Apache-2.0](LICENSE)
