"""What the page shows and keeps, from its own script."""

import pytest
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
    got = seen(f"P=[{row}];S.phase='done';S.outputs=['a.xlsx'];S.kinds={{'a.xlsx':'matrix'}};stage='end';draw();return [$('suggest').querySelectorAll('textarea').map(e=>e.value),text($('suggest')).includes('8 of 13 students')]")
    assert got == [["Add a lab."], True]


def test_how_many_students_were_listed_is_not_a_warning(seen):
    got = seen("S.notes=['30 students were listed.','B2 was not copied: it is not a number.'];S.approved=true;stage='work';draw();return [$('notes').textContent,$('info').textContent]")
    assert "30" not in got[0] and "B2" in got[0] and "30" in got[1]
