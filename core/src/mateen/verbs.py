"""The verbs that begin course outcomes, and the noun of each. The model made some of the nouns wrongly («يعد» became «عقد»)."""

# Written without vowel marks, and the verb with a plain alef: that is how it is looked up.
ARABIC = dict(pair.split(":") for pair in """
يحلل:تحليل يصمم:تصميم يحسب:حساب يستخدم:استخدام يكتب:كتابة يعد:إعداد يفسر:تفسير يطبق:تطبيق يختار:اختيار يقيم:تقييم يقارن:مقارنة يحل:حل ينفذ:تنفيذ
يبني:بناء يطور:تطوير يسجل:تسجيل يقيس:قياس يميز:تمييز يصنف:تصنيف يستنتج:استنتاج يبرهن:برهنة يثبت:إثبات يرسم:رسم يقرا:قراءة يترجم:ترجمة يبرمج:برمجة يختبر:اختبار
يشخص:تشخيص يخطط:تخطيط يدير:إدارة ينقد:نقد يناقش:مناقشة يقترح:اقتراح يحدد:تحديد يجري:إجراء يوظف:توظيف يستخرج:استخراج ينظم:تنظيم يلخص:تلخيص يصوغ:صياغة يربط:ربط
يعرض:عرض يقدم:تقديم يتواصل:التواصل يتعاون:التعاون يلتزم:الالتزام يشارك:المشاركة يعمل:العمل يقود:قيادة يتحمل:تحمل يظهر:إظهار يحترم:احترام يراعي:مراعاة يمارس:ممارسة يتقبل:تقبل يبرر:تبرير
""".split())
ENGLISH = dict(pair.split(":") for pair in """
analyse:analysing analyze:analyzing design:designing calculate:calculating compute:computing use:using write:writing prepare:preparing interpret:interpreting apply:applying
choose:choosing select:selecting evaluate:evaluating assess:assessing compare:comparing solve:solving implement:implementing build:building develop:developing create:creating record:recording
measure:measuring classify:classifying distinguish:distinguishing prove:proving draw:drawing read:reading translate:translating program:programming test:testing diagnose:diagnosing plan:planning
manage:managing critique:critiquing discuss:discussing propose:proposing identify:identifying determine:determining conduct:conducting perform:performing organise:organising organize:organizing
summarise:summarising summarize:summarizing construct:constructing demonstrate:demonstrating present:presenting communicate:communicating collaborate:collaborating cooperate:cooperating
work:working participate:participating lead:leading practise:practising practice:practicing respect:respecting justify:justifying formulate:formulating model:modelling
""".split())
