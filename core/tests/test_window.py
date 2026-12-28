"""What the page shows and keeps, from its own script."""

import re
from pathlib import Path

import pytest

import mateen
from windowed import only_with_node, windowed

pytestmark = only_with_node


@pytest.fixture
def seen(tmp_path):
    return lambda script: windowed(tmp_path, script)


def test_a_missing_target_is_not_called_done(seen):
    assert seen("D=checked();D.clos[0].target='';S.check=true;stage='check';return [soft().clos,left().clos]") == [["مخرجات بدون مستهدف: 1"], []]  # told, and it does not stop the work


def test_a_percentage_keeps_its_sign_on_the_same_side(seen):
    assert "<61.5%}" in seen("S.results=[{code:'1.1',text:'x',actual:'61.5%',target:'75%',met:false,count:[8,13]}];S.phase='done';S.outputs=['a.xlsx'];S.kinds={'a.xlsx':'matrix'};stage='end';draw();return text($('results'))")


def test_the_conversation_stays_from_one_step_to_the_next(seen):
    got = seen("stage='';go('files');answers.talk='هذا هو الجواب';$('free').value='وش المستهدف؟';await $('ask').onsubmit({preventDefault(){}});go('hand');go('files');return $('log').textContent")
    assert "وش المستهدف؟" in got and "هذا هو الجواب" in got


def test_the_sentence_that_was_computed_cannot_be_typed_over(seen):
    row = "{row:2,place:'CLO 1.1',lead:'8 of 13 students',results:'8 of 13 students',text:'Add a lab.',actions:'',support:'',question:'',decision:''}"
    got = seen(f"P=[{row}];texts=true;S.phase='done';S.outputs=['a.xlsx'];S.kinds={{'a.xlsx':'matrix'}};stage='end';draw();return [$('suggest').querySelectorAll('textarea').map(e=>e.value),text($('suggest')).includes('8 of 13 students')]")
    assert got == [["Add a lab."], True]


def test_a_quoted_text_keeps_its_marks_around_it(seen):
    got = seen("answers.talk='مثال على «Write SQL» يُحل';$('free').value='وش؟';await $('ask').onsubmit({preventDefault(){}});return $('log').textContent")
    assert "«\u2068Write SQL\u2069»" in got  # or an English text moves the marks in an Arabic line


def test_a_text_the_model_did_not_write_is_not_called_its_suggestion(seen):
    row = "{row:2,place:'Comment on Student Grades',lead:'38 of 48 students',results:'',text:'',actions:'',support:'',question:'',decision:''}"
    got = seen(f"P=[{row}];texts=true;S.phase='done';S.outputs=['a.xlsx'];S.kinds={{'a.xlsx':'matrix'}};stage='end';draw();return text($('suggest'))")
    assert "اقتراح النموذج" not in got and "اختياري" in got


@pytest.mark.parametrize("kind, told", [("form", "افتح ملفه وسلّمه"), ("report", "TP-154")])
def test_an_approved_report_is_not_called_the_official_form(seen, kind, told):
    got = seen(f"S.phase='done';S.outputs=['a.docx'];S.kinds={{'a.docx':'{kind}'}};stage='end';signing=true;draw();answers.sign={{...S,signed:true}};await $('sign').onclick();await chain;return $('log').textContent")
    assert told in got and (kind == "form" or "سلّمه" not in got)


def test_how_many_students_were_listed_is_not_a_warning(seen):
    got = seen("S.notes=['30 students were listed.','B2 was not copied: it is not a number.'];S.approved=true;stage='work';draw();return [$('notes').textContent,$('info').textContent]")
    assert "30" not in got[0] and "B2" in got[0] and "30" in got[1]


# --- The frame: the menu, the steps above, the bar below, the conversation beside

def test_the_steps_that_cannot_be_opened_yet_are_closed(seen):
    look = "return $('steps').querySelectorAll('.step').map(b=>[b.dataset.stage,b.disabled])"
    assert seen(f"stage='files';draw();{look}") == [["files", False], ["check", True], ["work", True], ["end", True]]
    assert seen(f"S.check=true;S.approved=true;stage='work';draw();{look}") == [["files", False], ["check", False], ["work", False], ["end", True]]


def test_the_steps_are_not_shown_outside_a_course(seen):
    assert seen("stage='home';draw();const a=$('steps').hidden;stage='files';draw();return [a,$('steps').hidden]") == [True, False]


def test_the_lower_bar_holds_the_one_next_step(seen):
    got = seen("S.approved=true;S.check=true;S.ready=true;S.files={course:'c.xlsx',grades:'g.xlsx'};answers.marks=[];stage='work';draw();return [$('start').disabled,$('acts').contains($('start')),$('foot').hidden]")
    assert got == [False, True, False]


def test_a_message_is_seen_without_opening_the_conversation(seen):
    got = seen("stage='files';draw();say('انتبه لهذا');return [$('chat').hidden,$('strip').hidden,$('tellings').textContent,$('log').textContent.includes('انتبه لهذا')]")
    assert got == [True, False, "انتبه لهذا", True]


def test_every_place_of_the_tour_is_on_the_page(seen):
    assert seen("return TOUR.filter(t=>t.at&&!document.querySelector(t.at)).map(t=>t.at)") == []


# --- The courses and their files

COURSE = "{id:'a',here:true,file:'course.xlsx',folder:'f',title:'Data',code:'IS 230',section:'01',step:'check',open:3,marks:true,edited:0,now:false}"


def test_the_courses_stand_at_the_start_and_one_press_goes_on(seen):
    got = seen(f"C=[{COURSE}];answers.courses=C;answers.open_course={{...structuredClone(base),check:true}};answers.review=checked();globalThis.now={{check:true}};stage='home';draw();const t=$('courses').textContent;$('courses').querySelector('.go,.act').click();for(let i=0;i<60;i++)await null;return [t.includes('IS 230'),calls.some(c=>c[0]==='open_course'&&c[1]==='a'),stage]")
    assert got == [True, True, "check"]


def test_each_file_stands_with_what_it_is(seen):
    got = seen("S.given=[{id:1,name:'spec.docx',kind:'specification',outcomes:4,topics:5,assessments:[{name:'Quiz 1',weight:'20'}],why:''},{id:2,name:'mid.docx',kind:'paper',questions:6,assessment:[],why:''}];S.files={specification:'spec.docx',papers:'mid.docx'};stage='files';draw();return [$('given').textContent,$('read').disabled,$('nofiles').hidden]")
    assert "spec.docx" in got[0] and "mid.docx" in got[0] and got[1:] == [False, True]


# --- The review

OPEN = "D=checked();D.questions[0]={...D.questions[0],checked:false,outcome:''};S.check=true;answers.settle=checked();answers.review=checked();stage='check';sel=null;"


def test_no_outcome_is_chosen_before_the_instructor(seen):
    got = seen(OPEN + "tab='questions';part='need';draw();return [$('table').querySelectorAll('[aria-checked=\"true\"]').length,$('settle').disabled,$('table').querySelectorAll('[data-code]').map(b=>b.dataset.code)]")
    assert got == [0, True, ["1.1", "2.1"]]


def test_a_choice_is_confirmed_with_the_button_below(seen):
    got = seen(OPEN + "tab='questions';part='need';draw();$('table').querySelector('[data-code=\"2.1\"]').click();const t=$('settle').textContent;$('settle').click();await chain;for(let i=0;i<60;i++)await null;return [t.includes('2.1'),calls.filter(c=>c[0]==='settle')]")
    assert got == [True, [["settle", 2, "2.1"]]]


def test_a_choice_against_the_specification_is_told(seen):
    got = seen(OPEN + "D.clos[1].measured='Final';tab='questions';part='need';draw();$('table').querySelector('[data-code=\"2.1\"]').click();return text($('table'))")
    assert "ما يقيس 2.1" in got


def test_what_was_used_before_is_offered_and_not_filled_in(seen):
    got = seen("D=checked();D.course.college={value:'',source:''};D.usual={college:'Computing'};S.check=true;stage='check';tab='course';draw();const e=document.querySelector('[data-key=\"course,0,college\"]');return [e.value,e.placeholder,!!$('usual')]")
    assert got == ["", "Computing", True]


def test_what_is_left_is_told_beside_the_step_that_mends_it(seen):
    got = seen("D=checked();D.assessments[0].weight='30';S.check=true;stage='check';tab='sum';draw();return [!!$('approve'),$('next')?.textContent]")
    assert got[0] is False and "المخرجات والأوزان" in got[1]


def test_everything_done_can_be_approved(seen):
    assert seen("D=checked();S.check=true;stage='check';tab='sum';draw();return !!$('approve')") is True


# --- The marks

CELL = "{place:'C2',sheet:'Grades',row:2,student:'S1',item:'q1',value:'85',kind:'range',most:'5',guess:'',says:''}"
MARKS = f"S.approved=S.check=S.ready=true;S.files={{course:'c.xlsx',grades:'g.xlsx'}};answers.marks=[{{file:'g.xlsx',students:3,active:3,away:{{}},marks:2,absent:0,excused:0,unchosen:0,averages:[],empty:0,problems:['x'],more:0,notes:[],cells:[{CELL}],wrong:1,rest:[],fresh:false}}];stage='work';"


def test_a_wrong_mark_is_corrected_in_the_window(seen):
    got = seen(MARKS + "globalThis.now=structuredClone(S);draw();for(let i=0;i<60;i++)await null;const e=$('wrongs').querySelector('input');const a=$('mendgo').disabled;e.value='4';e.oninput();const b=$('mendgo').disabled;answers.mend={why:'',done:1,bad:[]};$('mendgo').click();for(let i=0;i<60;i++)await null;return [a,b,calls.filter(c=>c[0]==='mend')]")
    assert got == [True, False, [["mend", 0, {"Grades!C2": "4"}]]]


def test_an_empty_file_is_not_a_list_of_mistakes(seen):
    got = seen(MARKS.replace("fresh:false", "fresh:true").replace("empty:0", "empty:6") + "draw();for(let i=0;i<60;i++)await null;return [$('wrongs').hidden,$('seenlist').textContent]")
    assert got[0] is True and "فاضي" in got[1]


# --- The results

DONE = "S.phase='done';S.check=S.approved=true;S.outputs=['a.xlsx'];S.kinds={'a.xlsx':'matrix'};S.results=[{code:'1.1',text:'x',actual:'90%',target:'75%',met:true,count:[9,10],items:[]},{code:'2.1',text:'y',actual:'50%',target:'75%',met:false,count:[5,10],items:[{item:'f1',share:'40%'},{item:'f2',share:'80%'}]}];stage='end';"


def test_the_outcome_that_was_not_met_stands_first_with_its_questions(seen):
    got = seen(DONE + "draw();const r=$('results').querySelectorAll('.out');return [r[0].textContent.includes('2.1'),r[0].textContent.includes('f1'),$('endhead').textContent]")
    assert got[:2] == [True, True] and got[2].startswith("1 من ")


def test_the_report_is_a_draft_until_the_instructor_signs(seen):
    got = seen(DONE + "globalThis.now=structuredClone(S);answers.sign=()=>({...structuredClone(S),signed:true});draw();const a=$('sign').disabled;$('signbox').click();const b=$('sign').disabled;$('sign').click();for(let i=0;i<60;i++)await null;return [a,b,calls.filter(c=>c[0]==='sign'),$('foot').textContent.includes('معتمد')]")
    assert got == [True, False, [["sign", True]], True]


# --- The tools


@pytest.mark.parametrize(("tool", "at", "to"), [("exam", "bank", "make"), ("exam", "review", "make"), ("bubbles", "mark", "shoot"), ("hand", "marks", "photos"), ("hand", "text", "photos")])
def test_the_last_thing_deleted_leads_back_to_a_step_that_is_open(seen, tool, at, to):
    got = seen(f"stage='{tool}';sub.{tool}='{at}';draw();return [sub.{tool},...$('s-{tool}').querySelectorAll('[data-sub]').filter(e=>!e.hidden).map(e=>e.dataset.sub)]")
    assert got == [to, to]


def test_without_papers_the_answers_lead_to_taking_them(seen):
    got = seen("S.sheets.form={questions:1,options:4,language:'ar',letters:['أ','ب','ج','د']};S.sheets.key=[0];stage='bubbles';sub.bubbles='key';draw();const b=$('foot').querySelectorAll('button').at(-1);const t=b.textContent;b.click();return [t,sub.bubbles]")
    assert got == ["أضف الأوراق", "shoot"]


@pytest.mark.parametrize(("tool", "bar", "part", "field"), [("hand", "h-bar", "hand", "reading"), ("hand", "m-bar", "marking", "progress"), ("exam", "e-bar", "exam", "progress"), ("bubbles", "b-bar", "sheets", "progress")])
def test_the_bar_of_the_progress_is_there_the_second_time_too(seen, tool, bar, part, field):
    got = seen(
        "S.hand.papers=[{id:1,name:'a.png',state:'approved',weak:false}];S.marking.papers={1:'approved'};answers.hand_paper=answers.mark_paper=answers.bank=null;"
        + (f"stage='{tool}';sub.hand='{'photos' if bar == 'h-bar' else 'key'}';const at=n=>{{S.{part}.{field}=n&&[n,4];draw();return $('{bar}')&&$('foot').contains($('{bar}'))}};return [at(1),at(null),at(2)]")
    )
    assert got == [True, False, True]


def test_marks_chosen_for_a_text_that_changed_do_not_stand_for_the_new_one(seen):
    got = seen(
        "S.hand.papers=[{id:1,name:'a.png',state:'approved',weak:false}];S.marking.key={question:'q',answer:'a',slides:'',points:[['p','2']]};S.marking.papers={1:'proposed'};"
        "let answer='old text',mark='2';answers.mark_paper=()=>({id:1,name:'a.png',state:S.marking.papers[1]==='old'?null:'proposed',answer,points:[{text:'p',most:'2',proposed:mark,mark,why:''}]});"
        "const wait=async()=>{for(let i=0;i<40;i++)await null},total=()=>$('m-yes').textContent;stage='hand';sub.hand='marks';draw();await wait();const first=total();"
        "answers.mark_paper=null;S.marking.papers={1:'old'};draw();await wait();answer='new text';mark='0';"
        "answers.mark_paper=()=>({id:1,name:'a.png',state:'proposed',answer,points:[{text:'p',most:'2',proposed:mark,mark,why:''}]});S.marking.papers={1:'proposed'};draw();await wait();return [first,total()]"
    )
    assert got == ["اعتمد الدرجة (2 من 2)", "اعتمد الدرجة (0 من 2)"]


@pytest.mark.parametrize("kind, says", [
    ("other", "ما عرفت وش هو"), ("unknown", "مو Excel ولا Word ولا PDF"), ("shut", "ما قدرت أفتحه"), ("old", "صيغة قديمة"),
])  # fmt: skip
def test_what_is_said_of_a_file_without_a_place(seen, kind, says):
    assert says in seen(f"return found_in({{kind:'{kind}'}})")[0]


def test_every_colour_of_text_can_be_read_on_its_ground():
    def light(colour):
        parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    css = (Path(mateen.__file__).parent / "window.html").read_text(encoding="utf-8")
    themes = re.findall(r":root\{([^}]+--teal[^}]+)\}", css)
    assert len(themes) == 2
    for theme in themes:
        colour = {k: v if len(v) == 7 else "#" + "".join(c * 2 for c in v[1:]) for k, v in re.findall(r"--(\w+):(#\w+)", theme)}
        for text, grounds in {"teal": "tint page bg side", "ink": "tint page bg side", "mute": "page bg side", "warn": "warnbg bg", "onteal": "teal", "navink": "nav"}.items():
            for ground in grounds.split():
                a, b = sorted((light(colour[text]), light(colour[ground])))
                assert (b + 0.05) / (a + 0.05) >= 4.5, (text, ground)


@pytest.mark.parametrize("installs, button, off", [("true", "حدّث", True), ("false", "افتح صفحة التنزيل", False)])
def test_the_button_for_a_new_version_says_what_it_does_here(seen, installs, button, off):
    new = f"S.update={{version:'0.1.0',able:true,installs:{installs},on:true,new:'9.0.0',notes:'أسرع',state:''}}"
    got = seen(f"{new};S.phase='working';news();return [$('newsaid').textContent,$('newsyes').textContent,!!$('newsyes').disabled,$('news').hidden]")
    assert got == ["فيه نسخة جديدة من متين: 9.0.0", button, off, False]


def test_a_narrow_window_has_no_empty_button():
    css = (Path(mateen.__file__).parent / "window.html").read_text(encoding="utf-8")
    narrow = css[css.index("@media(max-width:960px)") :].split("\n")[0]
    assert "nav button span" in narrow and "#made" in narrow  # it has a name and no picture


def test_the_columns_of_a_page_give_way_in_a_narrow_window():
    page = (Path(mateen.__file__).parent / "window.html").read_text(encoding="utf-8")
    fixed = re.findall(r'class="(?:half|two|trio|three)[^"]*" style="grid-template-columns[^"]*"', page)
    assert not fixed  # written on the element they win over every width below, and leave a column empty
    assert ".half>*,.two>*,.three>*,.trio>*{--cols:initial}" in page  # or the columns inside take the widths of those around them


def test_a_long_option_is_seen_whole(seen):
    item = "{id:1,kind:'choice',question:'س',options:['أ'.repeat(90),'ب','ج','د'],right:0,answer:'',points:[],mark:'1',source:'',place:'',deep:false,approved:false,outcome:''}"
    got = seen(f"S.exam.items=[{item}];const c=editor(S.exam.items[0],1),o=c.querySelectorAll('.pick').map(e=>e.querySelectorAll('textarea')[0]);o[1].value='سطر\\nوسطر';o[1].oninput();return [o.length,o[1].value,typedItem[1].options[1]]")
    assert got == [4, "سطر وسطر", "سطر وسطر"]  # a box that grows, and still one line in the paper


def test_a_long_point_of_the_answer_is_seen_whole_and_kept(seen):
    got = seen("$('m-points').replaceChildren();const r=point('بند '.repeat(60).trim(),'2');return [r.querySelectorAll('textarea').length,points()[0][0].length,points()[0][1]]")
    assert got == [1, 239, "2"]


def test_a_step_that_opens_by_itself_starts_at_its_top(seen):
    got = seen("const main=document.querySelector('main');stage='exam';sub.exam='make';draw();main.scrollTop=300;draw();const kept=main.scrollTop;sub.exam='own';draw();return [kept,main.scrollTop]")
    assert got == [300, 0]


def test_the_reason_of_a_mark_stands_on_its_own_line(seen):
    paper = "{id:1,state:'proposed',answer:'x',points:[{text:'Header',most:'1',proposed:'1',mark:'1',why:'The student wrote it.'}]}"
    got = seen(f"S.files.model='m';S.hand.papers=[{{id:1,name:'a.png',state:'approved',weak:0}}];S.marking={{...S.marking,key:{{question:'q',answer:'a',slides:'',points:[['Header','1']]}},papers:{{1:'proposed'}}}};answers.mark_paper={paper};stage='hand';sub.hand='marks';open_mark=1;draw();for(let n=0;n<50;n++)await 0;return $('m-paper').querySelectorAll('.why').map(e=>[e.textContent,e.dir])")
    assert got == [["The student wrote it.", "auto"]]  # an English one inside the Arabic line breaks both


def test_two_sections_open_the_place_of_their_number(seen):
    wrong = "The course file says 1 section, but marks of 2 were given. Correct the number of sections."
    got = seen(f"D=checked({{course:{{...checked().course,sections:{{value:'1',source:''}}}}}});S.check=S.approved=true;S.problems=['{wrong}'];stage='work';draw();const b=$('sectionsgo'),a=b.hidden;b.onclick();for(let i=0;i<60;i++)await null;return [a,stage,tab,document.activeElement.dataset.key,document.activeElement.value]")
    assert got == [False, "check", "sum", "course,0,sections", "1"]
    assert seen("S.approved=true;S.problems=['x'];stage='work';draw();return $('sectionsgo').hidden") is True
