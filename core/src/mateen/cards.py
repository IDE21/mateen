"""What Mateen says about this program and about quality terms. Written and checked by people; the model only picks one.

Each card: when it fits (for the model), the Arabic text, the English text. Names between « » are on the screen.
"""

CARDS = {
    "steps": (
        "the order of the work, where to start, what this program does, what comes next",
        "أربع خطوات فوق الصفحة: «الملفات» تعطيني التوصيف وأوراق الأسئلة، «المراجعة» تراجع اللي قرأته وتعتمده، «الدرجات» تعطيني درجات الطلاب، «النتائج» تدقق نموذج TP-154 معبّى وتعتمده.",
        "Four steps, at the top of the page: in files (الملفات) give me the specification and question papers; in review (المراجعة) check what I read and approve it; in marks (الدرجات) give me the students' marks; in results (النتائج) check the filled TP-154 form and approve it.",
    ),
    "which_files": (
        "which files are needed, file types, Word, PDF, several papers",
        "أحتاج توصيف المقرر، ومعه أوراق الأسئلة. كلها Word أو PDF، وممكن ملف لكل اختبار أو ملف واحد للكل. أقرأ النص فقط: الصور والمعادلات قارنها بالورقة.",
        "I need the course specification, and the question papers with it, as Word or PDF: one file for each exam or one for all. I read text only: compare pictures and equations with the paper.",
    ),
    "open_earlier_course": (
        "opening a course that was checked before, last term, continuing later",
        "من صفحة «مقرراتي» افتح المقرر ونكمّل من وين وقفت. وإذا ما طلع في القائمة، اضغط «افتح ملف مقرر» واختر ملف course.xlsx اللي راجعته قبل.",
        "On the first page («مقرراتي») open the course and go on where you stopped. If it is not in the list, press «افتح ملف مقرر» and choose the course.xlsx that you checked before.",
    ),
    "change_outcome": (
        "changing the outcome linked to a question, a question linked to the wrong outcome",
        "في خطوة «المراجعة» افتح «ربط الأسئلة» واضغط «غيّره» جنب السؤال، ثم اختر المخرج الصحيح وأكّده من الزر تحت.",
        "In the review step (المراجعة) open «ربط الأسئلة», press «غيّره» beside the question, choose the right outcome and confirm it with the button below.",
    ),
    "correct_reading": (
        "a question's text, marks or assessment was read wrongly by the program and needs correcting, deleting or splitting",
        "في خطوة «المراجعة» افتح السؤال من «ربط الأسئلة» واضغط «صحّح القراءة»، وعدّل درجته أو نصه أو تقييمه. وتقدر تحذفه بزر «احذف السؤال»، أو تقسمه بزر «يقيس مخرجين». وإذا غلطت اضغط «تراجع» فوق.",
        "In the review step (المراجعة) open the question from «ربط الأسئلة» and press «صحّح القراءة» to correct its marks, text or assessment. «احذف السؤال» deletes it, «يقيس مخرجين» splits it in two, and «تراجع» at the top undoes it.",
    ),
    "set_target": (
        "where to type or change the target of an outcome",
        "في خطوة «المراجعة» افتح «المخرجات والأوزان» واكتب المستهدف لكل مخرج كنسبة، مثل 75%، أو طبّق مستهدف واحد على الكل. بدونه ما أقدر أقول تحقق أو لا.",
        "In the review step (المراجعة) open «المخرجات والأوزان» and type each target as a percentage, such as 75%, or one target for all. Without it I cannot say whether the outcome was met.",
    ),
    "grade_file": (
        "preparing, filling in or choosing the grade file, entering students' marks",
        "في خطوة «الدرجات» اضغط «جهّز الملف»، ويطلع لك ملف Excel فيه خانة لكل سؤال. عبّ الدرجات واحفظه وارجع لمتين. إذا فيه خانة غلط تصلّحها هنا، ثم اضغط «احسب النتائج». وإذا عندك كشف جاهز اختر «عندي كشف جاهز».",
        "In the marks step (الدرجات) press «جهّز الملف»: you get an Excel file with a column for each question. Fill in the marks, save it and come back. A wrong cell can be corrected here; then press «احسب النتائج». If you have a grade file already, choose «عندي كشف جاهز».",
    ),
    "absent_student": (
        "a student who was absent, excused, left out an optional question or has no mark: what to write for them",
        "اكتب في خانة الدرجة «غائب» أو «معذور». وإذا الاختبار يخلي الطالب يختار بعض الأسئلة، اكتب «لم يختر» للسؤال اللي ما اختاره. لا تترك غيرها فاضي.",
        "In the mark's cell write غائب (or absent) for an absent student, or معذور (or excused) for an excused one. If the paper lets students choose some questions, write لم يختر (or not chosen) for a question the student left out. Do not leave any other cell empty.",
    ),
    "open_results": (
        "where the report or the matrix is, how to open them, where files are saved, their format",
        "في خطوة «النتائج»: أول شي نموذج TP-154 الرسمي معبّى، وتحته تقرير متين وحساب تحقق كل مخرج ومصدر كل رقم، وجنب كل واحد زر «فتح». وإذا ما عطيتني نسخة فاضية من النموذج، تعطيني إياها من نفس الصفحة. وتلقاها محفوظة في مجلد جديد جنب كشف الدرجات.",
        "In the last step (النتائج): first the official TP-154 form, filled in, and below it Mateen's report, the calculation for each outcome and the source of each figure, each with a «فتح» button. If you have not given me a blank copy of the form, you can give it on the same page. The files are in a new folder beside the grade file.",
    ),
    "suggestions": (
        "how to accept, reject or edit the texts that this program wrote for the course report",
        "نصوص التقرير تطلع في خطوة «النتائج» إذا كان النموذج موجود. افتحها وشف كل نص لحاله: عدّله إذا تبي، ثم اقبله أو ارفضه. وبعدها اضغط «حدّث التقرير بالمقبول»: اللي تقبله أحطه في تقرير جديد، والأول يبقى مثل ما هو.",
        "If the model is there, suggested texts are in the last step (النتائج), one at a time. Edit a text if you like, then accept or reject it, and press «حدّث التقرير بالمقبول». The accepted ones go into a new report; the first one stays as it is.",
    ),
    "model_file_download": (
        "downloading or choosing the 3 GB model file on the files page, whether that file is optional",
        "النموذج اختياري. يقترح مخرج كل سؤال ونصوص التقرير، ويجاوبك هنا. بدونه تختار المخارج بنفسك، والحسابات ما تتأثر. تنزّله أو تختاره من «التجهيز».",
        "The model is optional. It suggests an outcome for each question and texts for the report, and answers you here. Without it you choose the outcomes yourself, and the calculations are the same. Get it or choose it on the setup page («التجهيز»).",
    ),
    "privacy": (
        "whether files, marks or data leave the computer, whether the internet is needed, whether the original files are changed",
        "كل شي يبقى على جهازك: ما أرسل ملفاتك ولا الدرجات لأي مكان، وما أعدّل ملفاتك الأصلية. الإنترنت أحتاجه فقط لتنزيل النموذج مرة وحدة، وللبحث عن تحديث إذا سمحت.",
        "Everything stays on your computer: I send no file and no mark anywhere, and I do not change your original files. I use the internet only to download the model once, and to look for updates if you allow it.",
    ),
    "student_data": (
        "whether Mateen, the model or this conversation can see students' names, numbers or marks",
        "البرنامج يقرأ الدرجات من ملفك عشان يحسب النتائج، على جهازك فقط. أسماء الطلاب ودرجاتهم ما تنعطى للنموذج ولا لهذي المحادثة.",
        "The program reads the marks in your file to compute the results, on your computer only. Students' names and marks are never given to the model or to this conversation.",
    ),
    "can_it_be_wrong": (
        "whether Mateen makes mistakes, how accurate it is, whether its output must be checked",
        "إيه، ممكن أغلط، خصوصًا في ربط السؤال بمخرجه وفي النصوص المقترحة. راجع كل شي قبل ما تعتمده، والقرار الأخير لك.",
        "Yes, I can be wrong, above all when I link a question to an outcome and in the suggested texts. Check everything before you approve it: the final decision is yours.",
    ),
    "clo_and_plo": (
        "what a course learning outcome (CLO, مخرج المقرر) or a programme learning outcome (PLO, مخرج البرنامج) is, their difference",
        "مخرج المقرر (CLO) هو اللي يقدر الطالب يسويه بنهاية المقرر. مخرج البرنامج (PLO) هو اللي يقدر الخريج يسويه بنهاية البرنامج كله. وكل مخرج مقرر يرتبط بمخرج من مخرجات البرنامج.",
        "A course learning outcome (CLO) is what a student can do at the end of the course. A programme learning outcome (PLO) is what a graduate can do at the end of the whole programme. Each CLO is linked to a PLO.",
    ),
    "target_and_actual": (
        "what the target (المستهدف) and the actual (المتحقق) mean, when an outcome counts as met",
        "المستهدف نسبة الطلاب اللي تبيهم يحققون المخرج، والمتحقق نسبة اللي حققوه فعلًا. إذا كان المتحقق مثل المستهدف أو أعلى، فالمخرج تحقق.",
        "The target is the share of students who should achieve the outcome; the actual is the share who did. The outcome is met when the actual equals the target or is above it.",
    ),
    "direct_and_indirect": (
        "what direct (مباشر) or indirect (غير مباشر) assessment is, their difference",
        "التقييم المباشر من شغل الطالب نفسه، مثل درجات الاختبارات والمشاريع. وغير المباشر من الآراء، مثل استبانة الطلاب.",
        "Direct assessment comes from students' own work, such as marks in exams and projects. Indirect assessment comes from opinions, such as a student survey.",
    ),
    "the_matrix": (
        "what the outcome matrix (المصفوفة) is and what it shows",
        "المصفوفة هي ملف «حساب تحقق كل مخرج»، Excel يبيّن درجة كل طالب في كل مخرج، ومين حققه، ونسبة تحقق المخرج في المقرر كله.",
        "The matrix is an Excel file that shows each student's mark for each outcome, who achieved it, and the share of the class that did.",
    ),
    "improvement_plan": (
        "the improvement plan as a document: what it is, its parts, how to write one",
        "خطة التحسين تكتب فيها لكل مخرج ضعيف: وش الإجراء، ومين ينفذه، ومتى، وكيف تعرف إنه نفع. خلّ كل إجراء محدد وتقدر تتأكد منه الفصل الجاي.",
        "For each weak outcome an improvement plan says what will be done, who does it, when, and how you will know that it worked. Keep each action specific enough to check next term.",
    ),
}

# Found by our own code: offered to the model as one more subject, it made two of its other choices worse.
HANDWRITING = {
    "ar": "من صفحة «تصحيح خط اليد» اختر صور الإجابات واضغط «اقرأ الصور». أكتب لك النص وأعلّم الكلمات المشكوك فيها، وأنت تقارنه بالصورة وتصحّحه ثم تضغط «اعتمد النص». بعدها أقدر أقترح درجة لكل بند إذا كتبت إجابتك النموذجية، والدرجة ما تنحفظ إلا إذا اعتمدتها.",
    "en": "On the handwriting page («تصحيح خط اليد») choose the photos of the answers and press «اقرأ الصور». I write the text and mark the doubtful words; you compare it with the picture, correct it and press «اعتمد النص». After that, if you write your model answer, I can propose a mark for each point; no mark is kept until you approve it.",
}
