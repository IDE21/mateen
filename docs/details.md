[العربية](#متين-بالتفصيل) | [English](#mateen-in-detail)

<div dir="rtl">

# متين بالتفصيل

للتشغيل من سطر الأوامر وتفاصيل كل جزء. الشرح المختصر في [الصفحة الرئيسية](../README.md).

## التشغيل من سطر الأوامر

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

التطبيق يجهّز الملف بالعربي: العناوين والكلمات والشرح. ومن سطر الأوامر أضف `--arabic`. متين يقرأ العربي والإنجليزي في أي ملف: «غائب» و«معذور» و«لم يختر»، والحالات «نشط» و«منسحب» و«محروم» و«مستمر» و«غير مكتمل». وقبل ما تضغط «ابدأ» يعرض لك وش لقى في الكشف: عدد الطلاب والدرجات والغياب ومتوسط كل تقييم.

الأمر ما يكتب فوق ملف موجود. عبّ ورقة `Grades`، وورقة `Guide` فيها شرح البنود:

| القيمة | معناها |
|---|---|
| رقم | درجة البند |
| `absent` | غائب، تنحسب صفر |
| `excused` | معذور، البند يطلع من حساب الطالب، والطالب ينحسب في المخرجات على باقي البنود |
| `not chosen` | سؤال اختياري تركه الطالب. لاختبار له `counts` فقط |
| فاضية | خطأ يوقف العمل، إلا لطالب حالته `withdrawn` أو `denied` أو `in progress` أو `incomplete`، أو لسؤال اختياري تركه الطالب |

إذا الاختبار يخلي الطالب يختار (مثل: أجب عن أربعة من خمسة)، اكتب الدرجات المحسوبة في `course.toml` جنب وزن التقييم، مثل `counts = 40`، أو في عمود `Marks that count` في ملف المقرر. الأسئلة اللي اختارها الطالب تتقاسم وزن الاختبار كامل.

بعد التقرير ينبّهك متين على المخرجات اللي حكمها قريب: طالب واحد يغيّره، أو معتمد على ربط سؤال واحد. التنبيه لك تراجعه، وما ينكتب في التقرير.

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

## النافذة

</div>

```bash
uv run --project core --extra app mateen-app
```

<div dir="rtl">

- صفحة «مقرراتي» فيها كل مقرراتك، وتكمّل كل واحد من وين وقف.
- تسحب ملفاتك كلها مرة وحدة أو تختارها (Excel أو Word أو PDF)، ومتين يفرز التوصيف من أوراق الأسئلة، ويعرض كل سؤال تحت المخرج المقترح له. تصحّح الغلط، وتعبّي الناقص، وتأكّد الأسئلة الجاهزة مجموعة مجموعة، والسؤال اللي يحتاج قرارك لحاله، بالماوس أو بالأرقام وEnter. والشريط الثابت تحت فيه دايم الخطوة الجاية، وكل تعديل بالمراجعة تقدر تتراجع عنه. ما تنفتح المرحلة اللي بعدها إلا إذا ما بقي شي، ويقول لك وش الباقي.
- النموذج يربط الأسئلة وأنت تكمل بيانات المقرر، ويقول لك كم باقي تقريبًا. وإذا تردد بين مخرجين يعرضهما كأزرار، وأولها اللي يوافق التوصيف.
- كل تعديل ينحفظ في `course.xlsx` جنب التوصيف، فتقدر تكمل في Excel متى ما بغيت.
- بعدها تختار كشف الدرجات، أو يجهّز لك متين كشفًا فاضيًا تعبّيه. وتطلع الملفات في مجلد جديد جنب كشف الدرجات، مرقّمة وأسماؤها تقول وش فيها: أولها نموذج TP-154 الرسمي معبّى، ثم تقرير متين، وحساب تحقق كل مخرج، ومصدر كل رقم. وتكون بالعربي إذا مخرجات المقرر بالعربي. وإذا ما عطيته نسخة فاضية من النموذج، تعطيه إياها بعد الحساب من صفحة «النتائج». ومن سطر الأوامر تبقى الأسماء ثابتة: `matrix.xlsx` و`audit.json`. كل تشغيل له مجلده، فما يستبدل ملفًا عدّلته.
- النموذج المحلي اختياري، وبدونه تختار مخرج كل سؤال بنفسك. بعد التقرير تشوف نتيجة كل مخرج واقتراحات النموذج في نفس الشاشة: تعدّل، وتقبل أو ترفض، وما يدخل التقرير إلا اللي قبلته.
- النموذج ينزل لحاله أول ما تفتح متين (3 GB، مرة وحدة، من Hugging Face)، وتقدر توقفه أو تكمّله من صفحة «التجهيز». إذا انقطع النت أو وقّفته يكمّل من وين وقف، وما ينقبل الملف إلا إذا طابق النسخة اللي جرّبنا عليها. وتقدر تختار ملف نموذج عندك بدله.
- على Windows ثبّته بملف `Mateen-setup.exe`، ينبني في GitHub Actions من `windows` ثم `Mateen-windows`. يتثبّت لحسابك فقط وما يحتاج صلاحية مدير. غير موقّع، فممكن يحذّرك Windows منه أو يمنعه جهاز الجامعة. لتحديثه شغّل المثبّت الجديد فوق القديم، ويبقى النموذج والإعدادات. وعند الحذف يسألك عن النموذج، وما يلمس ملفات مقرراتك.
- على Mac (معالج Apple) افتح `Mateen-mac.dmg` واسحب Mateen إلى Applications. ينبني من `mac` ثم `Mateen-mac` في GitHub Actions. لتحديثه اسحب النسخة الجديدة مكان القديمة، ولحذفه احذفه من Applications. النموذج والإعدادات في `~/Library/Application Support/Mateen`، وتبقى حتى تحذفها بنفسك.
- إشعار التحديث: متين يسألك أول مرة إذا تبيه يشوف التحديثات. إذا وافقت يقرأ رقم آخر نسخة كل ما فتحته، وما يثبّت شي إلا إذا ضغطت «حدّث» وكان المثبّت موقّعًا بمفتاح متين. وعلى الماك (بعد نسخة 0.3.0) يعلمك بالنسخة ويفتح لك صفحة التنزيل، وأنت تثبّتها.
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

نسخة Windows فيها كل شي إلا النموذج، وينزل لحاله أول ما تفتحها. ومن الأوامر تحتاج [llama.cpp](https://github.com/ggml-org/llama.cpp) وملف نموذج GGUF تنزّلهما بنفسك. جرّبناه بنموذج [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) (3 GB) على Mac وعلى جهاز Windows في GitHub Actions.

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

## رموز الطلاب

لا تكتب أسماء ولا أرقاماً جامعية في `student_key`، واستخدم رموزاً عشوائية، لأن المصفوفة تعرضها. إذا جهّزت الملف من كشف طلابك، تبقى الأسماء والأرقام في `grades.xlsx` عندك فقط وما تنتقل للمصفوفة ولا التقرير ولا `audit.json`، فلا تشارك هذا الملف.

</div>

---

# Mateen in detail

The command line, and how each part works. The short guide is on the [main page](../README.md).

## Run it

With [uv](https://docs.astral.sh/uv/) installed, run the `mateen build` command shown in the Arabic part above from the repository folder. For your own course, let Mateen read your specification and question papers (Word `.docx` or PDF):

```bash
uv run --project core mateen read specification.docx midterm.docx final.docx --out course.xlsx
```

It writes the outcomes, weights, questions and marks to a workbook, each with its place in your file. With `--model model.gguf` a local model also proposes the outcome of each question. It is asked twice, with the outcomes in two orders, and again in other words when the answer is not clear. If it hesitates between outcomes, it is asked about those alone; if it still hesitates, the cell stays empty and shows the candidates, the likeliest first. It also warns you when a question or a whole paper seems to belong to another course. If your specification says which assessments measure each outcome, Mateen marks a question whose outcome it measures elsewhere. Fill in the red cells, compare every sheet with your files, and type `yes` beside each question: Mateen refuses the workbook until you do. Then use `course.xlsx` wherever a command takes `course.toml`. Mateen reads text only: it tells you when a question holds a picture or an equation. A PDF needs real text, such as one saved from Word: scans, locked files and pages in two columns are refused with the reason, and some Arabic vowel signs may be lost. It has been tried on four real specifications from one department; the question papers were all synthetic.

You can also copy the example `course.toml` and edit it by hand. Then run the `mateen template` command in the Arabic part above to get an empty grade file with the right headings (it never overwrites a file), and fill in its `Grades` sheet.

The window makes this file in Arabic, and `--arabic` does so here; Mateen reads the words of both languages in either file. Before you press start, the window shows what it found: students, marks, absences and the average of each assessment.

With `--students class-list.xlsx`, the file comes with one row per student from your own list (a column headed `name` or `student id`, in English or Arabic), a random code for each, and any assessment totals found under the assessment's name. If the marks of the questions do not add up to a total, the cell turns red in Excel and `mateen build` stops and names it. Totals are only a check, and two mistakes can cancel out.

A blank cell for an active student is an error, `absent` counts as zero, and `excused` leaves the item out for that student, who still counts for the outcomes on the other items. The report says how many students are counted.

For a paper that lets the student choose, such as four questions of five, set the marks that count: `counts = 40` beside the assessment's weight in `course.toml`, or the `Marks that count` column in `course.xlsx`. Mateen asks for it when it reads such words in a paper. Write `not chosen` for a question the student left out, or leave it empty when it can only be that one. The questions the student chose share the whole weight of the paper.

If the matrix looks empty in a preview, open it in Excel and choose Enable Editing so it calculates the formulas.

After the report, Mateen names the outcomes whose verdict is close: where one student more or fewer would change it, or where it hangs on the link of one question. This is for you to check and is not written in the report.

A student achieves an outcome with at least 80% of its marks. The threshold and its source are set in `course.toml`; confirm they match your college's rule.

## The window

`uv run --project core --extra app mateen-app` opens Mateen in a window, in Arabic, with four stages. Drop all your files at once, or choose them (Excel, Word or PDF); Mateen tells the specification from the papers and shows each question under its proposed outcome. Correct what is wrong, fill in what is missing and confirm the questions group by group, and one that contradicts the specification by itself: the next stage stays closed, and says why, until nothing is left. Then choose the grade sheet, or let Mateen make an empty one, and it writes the files to a new folder beside the grade sheet, numbered and named by what they are, in the language of the course: the official TP-154 form first, then Mateen's own report, how each outcome was calculated, and where each figure came from. An empty copy of the form can also be given after the work, on the last page. The command line keeps its fixed names, `matrix.xlsx` and `audit.json`. Everything you change is saved in `course.xlsx`, so you can also go on in Excel. A local model is optional; without it you choose the outcomes yourself. It links the questions while you check the rest, and says about how long is left. Where it hesitates, the candidates are buttons, first the one that fits the specification. After the report the window shows the result of each outcome and the model's suggestions: edit, accept or reject each one, and only accepted text goes into the report. The window remembers, in a settings file on your computer, where the model is and the last course's facts (such as the semester and your name), and fills those in only when you ask. It does not read marks from photos yet.

The model comes by itself when Mateen first opens (3 GB, once, from Hugging Face), and you can stop it; after that only the button goes on. After a stop or a lost connection it goes on from where it was, and only the exact file Mateen was measured with is accepted; you can also choose a model file of your own. On Windows, install with `Mateen-setup.exe`, which the `windows` workflow builds and tries: for your account only, without an administrator. It is unsigned, so Windows may warn about it and a managed computer may refuse it. To update, run the new installer over the old one; the model and settings stay. Removing Mateen asks about the model and never touches your course files.

On a Mac with an Apple chip, open `Mateen-mac.dmg` and drag Mateen to Applications; the `mac` workflow builds and tries it. To update, replace it with the new one; to remove it, delete it from Applications. The model and settings are in `~/Library/Application Support/Mateen` and stay until you delete them.

On Windows, Mateen can also tell you of a new version. It asks you first; then it reads one public file each time it opens, and installs only when you press the button and only what was signed with Mateen's own key. For the maker: `core/packaging/release.py` makes the key and signs a release.

## Marks from photos (experimental)

`mateen boxes` prints a mark box for each student, and `mateen photos` reads the marks you wrote in them, in Arabic-Indic or Western digits (commands in the Arabic part above). The result has a `Photos` sheet with a picture of each box beside the marks read; `mateen build` refuses the file until you type `yes` beside every one. Unclear marks stay empty, and marks you typed are kept. Marks go in halves, up to 40 per assessment. The box holds a code, not a name, but the printing file shows names.

The reader file is not included, because the licence of part of its training data is unclear. It has not been tried on real phone photos.

## Drafts from a local model (optional)

`mateen draft` suggests, with a small model on your computer, next steps and an improvement plan for each outcome that missed its target, in the language of the course. Mateen writes every sentence about results itself, and picks a teaching step that suits the kind of outcome from its own list (`steps.py`). The model only names examples for it from the subject, and sees no results and no student data: check the examples. Review `drafts.xlsx`, set Decision to `accept` or `reject`, then pass it to `mateen build --drafts`. Only accepted rows reach the report, and drafts written for different results are refused.

The Windows program holds everything but the model, which comes when it first opens. For the commands you supply [llama.cpp](https://github.com/ggml-org/llama.cpp) and a GGUF model. Tried with [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) (3 GB) on a Mac and on a Windows machine of GitHub Actions.

An optional `standard = "..."` on a CLO shows the code of the standard you link it to.

## Student codes

`mateen draft` talks to the model over 127.0.0.1 only. Use random codes in `student_key`, never names or university IDs, because the matrix shows them. A grade file made from your class list also holds names and numbers: they never reach the matrix, report or audit file, but keep that file to yourself.
