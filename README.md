<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/design/mateen-mark-dark.png">
  <img src="docs/design/mateen-mark-light.png" alt="Mateen متين" width="180">
</picture>

# Mateen | متين

مساعد محلي مفتوح المصدر لملف جودة المقرر<br>
An open-source assistant for course-quality files that runs on your own computer

**[تنزيل لويندوز | Windows](../../releases/latest/download/Mateen-setup.exe)** · **[تنزيل للماك | Mac](../../releases/latest/download/Mateen-mac.dmg)**

[العربية](#العربية) · [English](#english)

</div>

<div dir="rtl">

## العربية

### ليش سوينا متين؟

نهاية كل فصل، يجمع عضو هيئة التدريس توصيف المقرر وأوراق الأسئلة ودرجات الطلاب، ويربط كل سؤال بمخرج تعلم، ويحسب نسب التحقق، ويكتب تقرير المقرر. شغل طويل ومتكرر، وأي غلطة صغيرة في جدول تمشي معك إلى آخر التقرير.

متين يسوي الجزء المتكرر: يقرأ ملفاتك، ويقترح مخرج كل سؤال، ويحسب، ويكتب المسودة. ويبقى لك الجزء اللي ما يعرفه غيرك: المراجعة والقرار.

![شاشة متين الأولى: ابدأ بملفات المقرر](docs/images/files.png)

### وش يطلع لك؟

- **تقرير المقرر على النموذج الرسمي TP-154**، معبّى من نتائجك ومعلّم بالأصفر اللي باقي عليك. تعطيه نسخة فاضية من النموذج بصيغة Word، قبل الحساب أو بعده.
- **حساب تحقق كل مخرج** (المصفوفة) بملف Excel، ومعادلاته ظاهرة تقدر تراجعها.
- **تقرير متين**، مسودة بملف Word فيها نفس النتائج، وتطلع حتى لو ما عندك النموذج الرسمي.
- **متابعة خطة التحسين:** تعطيه تقرير المرة الماضية، ياخذ منه التحسينات اللي وعدت فيها، ويقارن تحقق كل مخرج بين المرتين.
- **المواضيع اللي ما تغطّت:** ياخذ قائمة المواضيع من التوصيف، وأنت تعلّم اللي ما تغطّى وتكتب السبب.
- **ملخص استبيان الطلاب:** تعطيه ملف الإجابات، ويحسب نتيجة كل سؤال. ما ينقل للتقرير اسم طالب ولا تعليق مكتوب، وإذا جاوب أقل من 5 طلاب ما يعطي نتيجة.
- **مصدر كل رقم** في ملف لحاله، ترجع له إذا سألك أحد.
- **تنبيهات** على الأخطاء اللي يلقاها في ملفاتك، مثل درجة ناقصة أو مجموع ما يطابق.

وللاختبارات:

- **أسئلة اختبار من محاضراتك** مع إجاباتها النموذجية، وتعتمد كل سؤال بنفسك.
- **تغطية المخرجات:** تشوف كم سؤال ودرجة على كل مخرج، وأي مخرج ما عليه سؤال في المقرر كله.
- **ورقة تظليل** تطبعها، ويقرأ صورها ويصححها على إجاباتك.
- **نموذجين (أ) و(ب):** نفس الأسئلة بترتيب مختلف، ومتين يعرف نموذج كل ورقة تظليل ويصححها عليه.
- **بنك أسئلتك:** تحفظ فيه الأسئلة اللي اعتمدتها، وتختار منها لاختبارات جاية، وتشوف متى استخدمت كل سؤال آخر مرة.
- **فحص اختبار كتبته أنت:** تعطيه اختبارك بصيغة Word أو PDF أو Excel قبل ما تطبعه، ويراجع مجموع الدرجات والترقيم، والإجابات المنسية في الورقة، والخيارات والأسئلة المكررة، وتغطية المخرجات، ويقارنه باختباراتك السابقة. ملفك ما يتغير، والحكم على السؤال وإجابته لك.
- **ربط الاختبار بالمقرر:** تدخل الأسئلة ملف المقرر بمخارجها ودرجاتها، وتنتقل درجات التظليل لكشف الدرجات بعد ما تشوفها.
- **تحليل الأسئلة بعد التصحيح:** أي سؤال كان صعب أو سهل، وأي سؤال يمكن إجابته الصحيحة غلط. مؤشرات تراجعها، والحكم لك.
- **قراءة الإجابات المكتوبة بخط اليد** واقتراح درجاتها على نموذج إجابتك. يعلّم الكلمات اللي شاك فيها، وما ينحفظ شي قبل اعتمادك.
- **محادثة** تسأله فيها عن شغله ونتائج مقررك.

### كيف تستخدمه؟

1. **ثبّته** من [صفحة الإصدارات](../../releases/latest):
   - **ويندوز:** نزّل `Mateen-setup.exe` وشغّله. ما يحتاج صلاحية مدير.
   - **ماك:** نزّل `Mateen-mac.dmg` وافتحه، واسحب Mateen إلى Applications. لأجهزة معالج Apple (M1 وأحدث) بنظام macOS 14 أو أحدث.
2. **خل النموذج ينزل:** يبدأ لحاله أول ما تفتح متين (3 GB، مرة وحدة)، وتقدر تشتغل وهو ينزل. يقترح لك مخرج كل سؤال وصياغة التوصيات. إذا نتك محدود اضغط «إيقاف التنزيل»، وما يبدأ لحاله مرة ثانية. وبدونه تختار المخارج بنفسك.
3. **أعطه ملفاتك:** اسحب توصيف المقرر وأوراق الأسئلة وكشف الطلاب أو الدرجات مرة وحدة، بصيغة Excel أو Word أو PDF. متين يعرف كل ملف من اللي فيه ويحطه في مكانه.
4. **راجع وأكّد:** قارن اللي قرأه بملفاتك، وعبّ الناقص، وأكّد مخرج كل سؤال.
5. **حط الدرجات:** اختر كشفك (Excel أو Word أو PDF، وفيه عمود لكل سؤال مثل «النصفي س1»)، أو خل متين يجهّز لك كشف Excel فاضي تعبّيه.
6. **استلم ودقّق:** تطلع الملفات في مجلد جديد جنب كشف الدرجات. راجعها قبل ما تعتمدها.

![شاشة النتائج: تحقق كل مخرج](docs/images/results.png)

> **إذا طلع تحذير من ويندوز:** المثبّت غير موقّع حاليًا، فممكن تطلع رسالة «Windows protected your PC». تأكد أول إنك نزّلته من صفحة الإصدارات هنا، ثم اضغط «More info» وبعدها «Run anyway». وجهاز الجامعة ممكن يمنعه، فراجع قسم التقنية.

> **إذا منعه الماك أول مرة:** البرنامج غير موقّع من Apple حاليًا، فتطلع رسالة إنه ما قدر يتحقق منه. تأكد أول إنك نزّلته من صفحة الإصدارات هنا، واضغط «Done»، ثم افتح System Settings وبعدها Privacy & Security، وانزل تحت واضغط «Open Anyway». تسويها مرة وحدة.

### خصوصيتك

الخصوصية أساس في تصميم متين:

- القراءة والحساب والنموذج كلها **على جهازك**، وملفاتك ما تطلع منه.
- النموذج **ما ينعطى كشف الدرجات ولا أسماء الطلاب**.
- صور الإجابات بخط اليد تقرأها نماذج **على جهازك**، وما تطلع منه. صوّر الإجابة بدون اسم الطالب ورقمه.
- أسئلة الاختبار وإجاباتها تبقى محفوظة على جهازك عشان ما تضيع لو قفلت البرنامج، وتنحذف إذا ضغطت «ابدأ اختبار جديد»، إلا اللي حفظتها أنت في بنك الأسئلة، تبقى على جهازك إلى أن تحذفها منه. واللي يبقى من الاختبار بنموذجين ترتيب الأسئلة وحروف الإجابات بس، بدون نصوصها، عشان تتصحح أوراقه بعدين.
- ملف نتائج ورقة التظليل `sheets.xlsx` فيه الأرقام الجامعية، فخله عندك.
- أسماء الطلاب وأرقامهم ما تنكتب في المصفوفة ولا التقرير ولا ملف التدقيق. وإذا جهّزت كشف الدرجات من قائمة طلابك تبقى الأسماء فيه، فخله عندك.
- ما يتصل بالإنترنت إلا في حالتين: تنزيل النماذج، والتحقق من التحديثات إذا وافقت عليه. النموذج الأساسي ينزل لحاله من Hugging Face أول ما تفتح متين وتقدر توقفه، ونماذج خط اليد تنزل بطلبك. وفي كل الحالات ما يرسل شي من ملفاتك.

### البيانات اللي اختبرناه عليها

الطلاب والدرجات وأوراق الأسئلة اللي اختبرنا متين عليها **كلها مصطنعة وغير حقيقية**، وكذلك الأمثلة المرفقة في المستودع. لا ترفع هنا درجات أو بيانات طلاب حقيقية.

### قبل ما تعتمد النتائج

- متين مساعد وممكن يغلط. راجع كل رقم ونص، والاعتماد قرارك.
- أول ما تفتح متين يعرض عليك جولة قصيرة تشرح لك وش يسوي ووش لازم تراجعه. وتلقاها بعدين من زر «جولة في متين».
- تقدر تجرّب متين قبل ما تعطيه ملفاتك: زر «جرّب المثال» يفتح مقرر مخترع بطلاب غير حقيقيين، وتمشي فيه لين يطلع التقرير. ملفات المثال تنحذف لما تطلع منه.
- تدرّس أكثر من شعبة لنفس المقرر؟ أضف كشف كل شعبة، ويجمع متين كل الطلاب في تقرير واحد، ويعرض لك نتيجة كل شعبة لحالها. وإذا لقى طالب في شعبتين ينبّهك.
- بعد التقرير يجمع لك متين ملف المقرر في مجلد واحد مرتب، ويجهّز جدول مواصفات الاختبارات وجداول النتائج، ومعه قائمة تحقق تقول وش موجود ووش ناقص. المتطلبات تختلف بين الجامعات، فقارنها بقائمة كليتك.
- رأيك يهمنا: زر «قيّم متين» يفتح لك نموذج قصير في Google والتقييم مكتوب فيه ومعه إصدار متين، وما ينرسل إلا إذا ضغطت «إرسال» هناك. ما يحتاج حساب، ويوصل لمطوّر متين. وتقدر تمسح الباركود بكاميرا جوالك وتقيّم منه. لا تكتب فيه بيانات طلاب.
- «تقرير متين» مسودة مستقلة على ترتيب أقسام TP-154، وليس النموذج الرسمي. وإذا عندك نسخة فاضية من النموذج الرسمي بصيغة Word، عربي أو إنجليزي، يعبّيها متين على جهازك ويعلّم بالأصفر اللي باقي عليك. النموذج نفسه غير موجود في المستودع.
- الطالب يحقق المخرج إذا وصل الحد اللي تكتبه أنت، فتأكد إنه المعمول به في كليتك.
- المشروع مستقل وغير تابع لأي جامعة أو جهة.

### التحديثات

ممكن تجي تحديثات مستقبلًا تحسّن متين وتصلّح أخطاءه. إذا سمحت له يشوف التحديثات، يعلمك بالنسخة الجديدة، وما يثبّتها إلا إذا ضغطت «حدّث». هذا لويندوز. وعلى الماك يفتح لك صفحة التنزيل وتنزّلها بنفسك (الإشعار على الماك يبدأ بعد نسخة 0.3.0). وتقدر دايمًا تنزّلها من [صفحة الإصدارات](../../releases/latest).

لقيت خطأ أو عندك اقتراح؟ [اكتبه لنا](../../issues)، وبدون أي بيانات طلاب.

للأوامر والتفاصيل: [متين بالتفصيل](docs/details.md).

</div>

---

## English

### Why we made Mateen

At the end of every term, a faculty member gathers the course specification, the question papers and the students' marks, links each question to a learning outcome (CLO), works out the attainment figures and writes the course report. It is long, repetitive work, and one small slip in a table can carry through to the end of the report.

Mateen does the repetitive part: it reads your files, proposes an outcome for each question, calculates, and writes the draft. The part only you can do stays with you: checking and deciding.

### What you get

- **The course report on the official TP-154 form**, filled in from your results, with what is left to you marked in yellow. You give Mateen an empty Word copy of the form, before the work or after it.
- **How each outcome was calculated** (the attainment matrix) in Excel, with visible formulas you can check.
- **Mateen's own report**, a Word draft with the same results, which you get even without the official form.
- **Following up your improvement plan:** give it the last course report; it takes the improvements you promised and compares the level of each outcome then and now.
- **Topics not covered:** it takes the list of topics from the specification; you mark what was not covered and write why.
- **A summary of the student survey:** give it the file of answers and it counts the result of each question. No student name and no written comment goes into the report, and there is no result when fewer than 5 students answered.
- **Where each figure came from**, in a file of its own, for when someone asks.
- **Warnings** about mistakes it finds in your files, such as a missing mark or a total that does not add up.

And for exams:

- **Exam questions from your lectures**, with model answers. You approve each question yourself.
- **Outcome coverage:** how many questions and marks each outcome has, and which outcomes nothing in the course measures yet.
- **A bubble sheet** to print; Mateen reads its photos and marks them against your answers.
- **Two versions, A and B:** the same questions in another order. Mateen knows the version of each bubble sheet and marks it by its own key.
- **Your question bank:** keep the questions you approved, pick from them for later exams, and see when each was last used.
- **Check an exam you wrote:** give Mateen your paper in Word, PDF or Excel before you print it. It looks at the sum of the marks, the numbering, answers left in the paper, repeated options and questions, and the outcomes measured, and compares it with your earlier exams. Your file is never changed, and whether a question and its answer are right is for you to judge.
- **The exam linked to the course:** questions go into the course file with their outcomes and marks, and bubble marks go into the grade sheet after you have seen them.
- **A look at the questions after marking:** which were hard or easy, and where the right answer itself may be wrong. These are signs to check, and you decide.
- **Reading of handwritten answers**, with marks proposed against your model answer. Doubtful words are marked, and nothing is saved before you approve it.
- **A conversation** about its own work and your course's results.

### How to use it

The window is in Arabic.

1. **Install it** from the [releases page](../../releases/latest):
   - **Windows:** download `Mateen-setup.exe` and run it. It needs no administrator.
   - **Mac:** download `Mateen-mac.dmg`, open it, and drag Mateen to Applications. For Macs with an Apple chip (M1 or later) on macOS 14 or later.
2. **Let the model come:** the download begins by itself when you first open Mateen (3 GB, once), and you can work meanwhile. The model proposes the outcome of each question and wording for recommendations. On a limited connection press «إيقاف التنزيل» (stop the download), and it will not begin by itself again. Without the model, you choose the outcomes yourself.
3. **Give it your files:** drop the course specification, the question papers and the class list or marks all at once, in Excel, Word or PDF. Mateen tells each file by what is in it.
4. **Check and confirm:** compare what it read with your files, fill in what is missing, and confirm the outcome of each question.
5. **Add the marks:** choose your own sheet (Excel, Word or PDF, with a column for each question, such as "Midterm Q1"), or let Mateen prepare an empty Excel sheet for you to fill in.
6. **Collect and review:** the files appear in a new folder beside the grade sheet. Review them before you approve anything.

> **If Windows shows a warning:** the installer is not signed at present, so you may see "Windows protected your PC". First make sure you downloaded it from the releases page here, then choose "More info" and "Run anyway". A computer managed by your university may block it; ask your IT department.

> **If your Mac blocks it the first time:** the program is not signed with Apple at present, so macOS says it could not verify it. First make sure you downloaded it from the releases page here, choose "Done", then open System Settings, go to Privacy & Security, scroll down and choose "Open Anyway". You do this once.

### Your privacy

Privacy is at the core of how Mateen is built:

- Reading, calculating and the model all run **on your computer**, and your files do not leave it.
- The model **is never given the grade sheet or students' names**.
- Photos of handwritten answers are read by models **on your computer** and do not leave it. Photograph the answer without the student's name or number.
- Exam questions and their answers stay on your computer so that closing Mateen loses nothing. Starting a new exam deletes them, except those you kept in the question bank, which stay on your computer until you delete them there. Of an exam with two versions only the order and the letters of the right answers stay, without the questions, so that its sheets can be marked later.
- The bubble sheet results, `sheets.xlsx`, hold university numbers, so keep that file to yourself.
- Student names and numbers are never written to the matrix, the report or the audit file. A grade sheet made from your class list does hold names, so keep that file to yourself.
- It goes online in only two cases: getting the models, and checking for updates if you agreed to it. The main model comes by itself from Hugging Face when you first open Mateen, and you can stop it; the models for handwriting come only when you ask. Nothing from your files is ever sent.

### The data we tested it on

The students, marks and question papers used to test Mateen are **all synthetic, not real**, and so are the examples in this repository. Please do not upload real marks or student data here.

### Before you approve the results

- Mateen is an assistant and can be wrong. Check every number and sentence; approval is your decision.
- When you first open Mateen it offers a short tour of what it does and what you must check. You can take it later from the tour button.
- You can try Mateen before giving it your files: the example button opens an invented course with invented students, and you take it all the way to the report. Its files are deleted when you leave it.
- If you teach several sections of a course, add the grade file of each one. Mateen puts all the students in one report, shows the result of each section, and tells you if a student stands in two.
- After the report, Mateen puts the course file together in one tidy folder. It makes the exam specification table and the tables of results, and a checklist of what is there and what is missing. Colleges ask for different things, so compare it with the list of your own college.
- Tell us what you think: the rating button opens a short Google form with your rating and the version of Mateen written in it. It is sent only if you press send there. It needs no account and goes to Mateen's developer. You can also scan the code with your phone's camera and answer there. Do not write student data in it.
- Mateen's own report is an independent draft that follows the order of the TP-154 sections. It is not the official form. Give Mateen your own empty Word copy of the official form, in Arabic or English, and it fills it in on your computer and marks in yellow what is left to you. The form itself is not in this repository.
- A student achieves an outcome on reaching the threshold you enter, so confirm it matches your college's rule.
- The project is independent and not affiliated with any university or authority.

### Updates

Updates may come in the future to improve Mateen and fix mistakes. If you let it check, it tells you about a new version and installs it only when you press «حدّث». That is on Windows. On a Mac it opens the download page and you download it yourself (the notice on a Mac comes after version 0.3.0). You can always download the newest one from the [releases page](../../releases/latest).

Found a mistake, or have an idea? [Tell us](../../issues), without any student data.

Commands and details: [Mateen in detail](docs/details.md).

### Development

```bash
cd core && uv run pytest
```

The workbook tests recalculate formulas with LibreOffice, so `soffice` must be on your PATH. The harder trials are in [core/trials](core/trials/README.md).

## المطوّر | Developer

تم تطويره من قبل [عناد الروقي](https://enadalruqi.sa)<br>
Developed by [Enad Alruqi](https://enadalruqi.sa)

## الترخيص | License

[Apache-2.0](LICENSE)
