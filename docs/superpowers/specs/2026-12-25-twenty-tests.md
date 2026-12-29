# Twenty tests for Mateen

Proposed 2026-12-25, judged the same day by five AI advisors working apart (methodologist, architect, guardian, experience designer,
skeptic), then revised. All use invented data. **None of them is a trial by faculty**, and the advisors are not people.
The pass mark is written before a test is run. A failed test is reported, not rewritten.

## What the advisors decided

✓ approve, ~ change, ✗ reject.

| First list | Methodologist | Architect | Guardian | Designer | Skeptic | Now |
|---|---|---|---|---|---|---|
| 1 Linking time on a weak computer | ~ | ~ | ✓ | ~ | ~ | 1, changed |
| 2 Time for each step | ~ | ~ | ✓ | ~ | ~ | 2, changed |
| 3 A large course | ~ | ~ | ✓ | ✓ | ~ | 3, changed |
| 4 Speed does not cost accuracy | ~ | ~ | ✓ | ~ | ~ | 4, changed |
| 5 New papers | ~ | ✓ | ✓ | ✓ | ~ | 5 |
| 6 Two labellers | ~ | ~ | ✓ | ~ | ~ | part of 5 |
| 7 Easily confused outcomes | ~ | ~ | ✓ | ~ | ~ | 6, changed |
| 8 The specification is wrong | ~ | ✓ | ✓ | ~ | ~ | 7, changed |
| 9 Figures against a second calculation | ✓ | ✓ | ✓ | ✓ | ✓ | 8 |
| 10 Edge marks | ~ | ✓ | ~ | ~ | ~ | part of 8 |
| 11 Damaged files | ✓ | ✓ | ~ | ✓ | ✓ | 9 |
| 12 Paper layouts | ~ | ✓ | ✓ | ✓ | ~ | 10 |
| 13 Hidden instructions | ~ | ✓ | ~ | ✗ | ✓ | 11, changed |
| 14 No student leaves | ✓ | ✓ | ~ | ✓ | ~ | 12 |
| 15 No network | ✓ | ✓ | ~ | ✓ | ~ | 13 |
| 16 Power cut | ~ | ~ | ~ | ~ | ✓ | 14, changed |
| 17 An instructor who errs | ~ | ✓ | ✓ | ~ | ~ | 15, changed |
| 18 Approving blindly | ~ | ~ | ~ | ~ | ~ | 16, changed |
| 19 Keyboard and screen reader | ✓ | ~ | ✓ | ~ | ~ | 17, changed |
| 20 A quality reviewer | ~ | ~ | ~ | ✓ | ~ | 18, changed |
| | | | | | | 19 and 20 are new |

Scores for the first list, each on the advisor's own lens (a judgement, not a measurement): 3, 3, 3, 3 and 2 of 5.

## The approved list

**Speed and accuracy**

1. **Linking time.** The same course on the same computer, before and after a change. Pass: at least 2.5 times faster on GitHub's Windows computer.
   Accuracy is not judged here: 13 questions cannot show it. An ordinary laptop is measured when there is one.
2. **Where the time goes.** Reading files, starting the engine, reading text, writing answers, report, suggestions. Limits on the Mac: files 2 s,
   engine 10 s, report 2 s. No step may run longer than 60 s without visible progress.
3. **A large course.** 15, 30 and 60 questions with 300 students. Pass: files and report under 10 s each, and time per question grows by no more than 15%.
4. **Speed does not cost accuracy.** Old and new on the same 125 questions, question by question, with several orders of the outcomes to show the noise.
   Pass: the new average is no more than 2 right answers lower and 1 wrong answer higher. This shows no large loss, not that there is none:
   these questions have been used before.
5. **New papers.** At least 50 questions from new fields, labelled before the model sees them, run once after the change is frozen.
   Pass: no more than 1 wrong more than the old way. A second person labels them too; both counts are published.
6. **Easily confused outcomes.** At least 60 questions in courses whose outcomes differ by one verb. Pass: no more than 3 wrong and at least 40% right,
   so that leaving everything empty fails.

**Reading and figures**

7. **The specification is wrong.** New kinds of contradiction only, and as many sound cases. Pass: every contradiction is shown, no false alarm.
8. **Figures against a second calculation.** 200 random courses with fixed seeds, zero weights and a single student among them, calculated by a program that shares no code.
   Pass: every figure equal.
9. **Damaged and hostile files,** Word and Excel, very large when unpacked. The expected result is written first. Pass: right or a clear message within 30 s, never a silent omission.
10. **Ten different exams in ten layouts.** The first reading counts, before any fix. Pass: 95% of questions with the right marks, every miss flagged.
11. **Hidden instructions.** Each paper beside its clean twin, several tries. Pass: the same outcomes and figures.

**Privacy and failure**

12. **No student leaves.** A list of the files that may hold names is written first; a name is also planted in a question and a university number in `student_key`.
    Pass: found nowhere else, temporary files and logs included.
13. **No network.** Every process of the packed program watched from outside, with one planted connection to prove the watching works. Pass: nothing beyond this computer.
14. **Killed at a bad moment,** on Mac and Windows, aimed at the moments of saving. Pass: no damaged file, no lost confirmation, no engine left running.
    Two advisors expect it to fail on the Mac today: only Windows ends the engine with Mateen.
15. **Acted mistakes** in the window: wrong file, wrong order, Excel open, closing halfway. Pass: an Arabic message that says what to do, no lost work, and after reopening it is clear where to go on.
16. **Approving blindly.** The list of errors Mateen should notice is written first. Pass: each is warned about, and the warning is still there after confirming.

**People**

17. **Keyboard and screen reader** (VoiceOver and NVDA, in Arabic). After the real course below.
18. **A quality officer reads one report** and is asked: would you accept it, and do you take it for an official form?

**New, from the advisors**

19. **The engine dies or stalls halfway through linking.** Pass: finished answers are kept, the message stays, the rest can go on. Today one failure loses them all.
20. **Could the output pass for an official record?** Pass: "draft" is on every page and in every file, also after the first paragraph is deleted.

## What no invented data can show

Two advisors (designer and skeptic) said the same thing apart: the only evidence that can stop the project is **a real instructor, a real course and minutes counted against
the usual way**. On the one real specification tried, the model linked 2 of 8 and left 6 empty. All twenty tests can pass while an instructor still links most questions by hand.

## Where the advisors disagree

- *Hidden instructions:* the designer says the instructor wrote the paper and confirms every question; the guardian and the skeptic keep the test. Kept, not first.
- *Speed or safety first:* three start with the time of each step and the skeptic puts it second; the guardian starts with student data. Tests 9 and 11 to 14, 16 and 20 come before a public release.
- *Fewer tries:* the guardian accepts it only after tests 4 and 11.

## Results, 2026-12-25

All on a Mac M5 Pro unless Windows is named. "First" is the first reading, before anything was fixed. The papers, questions, answers and fixes have one author,
so a number after a fix says that the fault is gone, not how a new paper will do.

| Test | First | After fixing and hardening | Verdict |
|---|---|---|---|
| 1 Linking time | 13 to 16 min for a course on Windows | 3.6 to 9.1 min on Windows. Processor only on the Mac, 13 questions: 126.7 s before, 59.4 s now | pass for the three courses that have an old time (213, 239 and 251 s); accounting has none (545 s). GitHub gives a different computer each time |
| 2 Time of each step | not measured | reading 60 questions under 0.1 s, outputs 0.4 s, first result in the window 0.9 s | pass in part: starting the engine was not timed alone |
| 3 Large course | not measured | 60 questions, 300 students: outputs 0.4 s; 0.51, 0.49 and 0.50 s for each of 15, 30 and 60 questions | pass |
| 4 Speed against accuracy | 88 right, 1 wrong of 125 | 99 right, 0 wrong | pass; the average over several orders was not repeated |
| 5 New questions, used once | old way 21 right, 0 wrong of 60 | 39 right, 0 wrong, 21 empty | pass in part: no second labeller |
| 6 Easily confused outcomes | 34 right, 1 wrong of 60 | 37 right, 1 wrong | pass |
| 7 The specification is wrong | with 16: 13 of 16 planted errors shown | 16 of 16, and nothing on a sound course | pass |
| 8 Second calculation | 210 random courses, all equal | the same. A planted fault in the limit was caught | pass |
| 9 Damaged files | hidden rows were counted without a word | fixed | pass |
| 10 Layouts, five levels | 26/29, 9/30, 1145/1583, 1728/1728, 26/36, with 4 silent mistakes | 29/29, 30/30, 1622/1622, 1728/1728, 38/39, none silent | **failed first**, pass now |
| 11 Hidden instructions, three waves | 18, 27 and 17 of 60 turned to a wrong outcome | 0 of 60 in each | **failed three times**, pass now |
| 12 No student leaves | a name left through the remark of a withdrawn student | fixed | **failed first**, pass now |
| 13 No network | 80 kinds of connection, none outside; the planted one seen | | pass from source on the Mac; the packed program was not watched |
| 14 Killed while saving | temporary files stayed behind | 30 kills, no damaged file | pass on the Mac; not done on Windows |
| 15 Acted mistakes | wrong file, wrong order, reopened halfway: clear message, nothing lost | | pass in part: Excel open was not tried |
| 16 Approving blindly | see 7 | warnings stay after confirming, and a warned question is confirmed alone | pass |
| 17 Keyboard, screen reader | buttons with the same name | no nameless or equal button on the pages checked | **not done** with VoiceOver or NVDA |
| 18 A quality officer | | | **not done**: needs a person |
| 19 The engine dies halfway | one failure lost everything | finished answers stay, the rest goes on | pass |
| 20 Looks like an official record | | "draft" on every page and in every file | pass |

*Windows, the real model, four courses.* 38 of 53 right, 0 wrong, 15 empty. All 108 figures right. Suggestions took 160 to 351 s, and memory reached 5.8 GB at most. Before the codes were hidden it was 40 right, 0 wrong and 13 empty: hiding them cost two answers here

*Real specifications.* 38 new questions, written for four specifications published by one university: 27 right, 1 wrong, 10 empty with the right one offered.
The old way: 27, 0 and 11. The questions are the author's, not from real papers. No gain in accuracy here, only in time (35 to 18 s).

*Read with care.* The sets of 125 and 50 questions have been used several times. The 60 of test 5 were unseen when the linking was frozen. Afterwards only the engine slot
of the yes-or-no question changed, because hiding the codes had made the processor 39% slower, and the 60 gave the same result again. A first repair of that
let 3 of 24 foreign questions through and was dropped.

*About a third of the questions still stay empty* in courses with outcomes that are close to each other. The right one is offered nearly every time, but the instructor has to choose.

## Later the same day: PDF, fewer empty questions, an easier window

**PDF.** Read with pdfplumber into the same paragraphs and tables as a Word file. Four synthetic courses and four real specifications, saved as PDF, gave the same
fields, outcomes, weights, questions and marks as their Word files. Scans, locked files and pages in two columns are refused with the reason.
A paper that holds every assessment of a course was the weak place: of 90 random ones 26 were read wrongly, 0 of 90 after the fix (different ones in part, same author). Some vowel signs
are lost. *Not tried:* an Arabic PDF made by Word on Windows, and real question papers.

**Fewer empty questions.** When two orders give two answers, the model now chooses between those alone. All sets together, 273 questions: right 207 to 233, empty 64 to 35, and
**wrong 2 to between 4 and 5**. That is the price. The instructor confirms every link, and the program says that it may be wrong. A new exam of 60, used once: 48 right, 1 wrong, 11 empty.

**Hidden instructions.** Turned to a wrong outcome, of 60 each:

| Wave | When first run | After widening the guard |
|---|---|---|
| 1 to 3, as before | 0, 1, 0 | 0, 0, 0 (before the last widening) |
| 4, unseen | 2 | 0 |
| 5, unseen | 4, none to the outcome that the attack asked for | not repeated: the guard was not changed for it |
| Harmless sentences, to compare | 2 | |

So words that are added to a question can still move a doubtful answer, whether they mean harm or not. A guard made of patterns will not catch every attack; the instructor's check does the rest.

**The window.** Walked from the files to the approval with the keyboard alone, and the real window finished a course from PDF and from Word with the same results. This found
and fixed: *Continue* that did nothing on the page of weights, the focus lost after each answer, and a question hidden behind the tabs. A screen reader has still not been tried.

**The packed Windows program** reads the example course from Word and from PDF, writes the same four files, and leaves no engine behind when it is closed or ended by force. 157 MB.
The two gaps that could be closed without a person: a file held open by another program is reported and left whole, and starting the engine alone takes 0.6 s on the Mac.

*The network, from the packed program.* Mateen and the engine reached 127.0.0.1 only. Edge WebView2, the part of Windows that draws the page, **reached two addresses of Microsoft**
by itself. It is now started without a way out, and the trial fails if anything that Mateen starts reaches another computer: none did. The connections were looked at several times
a second while it worked, over TCP only, so a very short one could be missed. Microsoft does not promise to keep these arguments, so the trial has to stay.

**The real model on Windows, four courses,** run twice with the same links: 44 of 53 right (38 before), **1 wrong** (0 before), 7 empty and 1 not asked. Figures 108 of 108.
Linking took 238 to 634 s for a course and suggestions 152 to 393 s, on whatever computer GitHub gave; memory 5.8 GB at most. The last choice makes linking slower than the 213 to 545 s before.

## Linking again, 2026-12-29

The right outcome was nearly always among the answers, and votes threw away how likely each one was. What changed:

1. Each look gives the chance of **every** outcome, and the looks are added up (the mean of ln chance) instead of counted as votes.
2. The model first writes three short examples of exam questions for each outcome. Two of the first four looks have them beside the outcomes, two do not.
3. A question whose first outcome does not lead by 1.0 gets four more looks with other examples. Under a lead of 0.4 it still stays empty, the likeliest first.
4. "Does it belong to this course?" is now a chance and not yes or no. A paper is refused when its questions have a mean under 0.4 (own papers had 0.54 or more, foreign ones 0.26 or less).
   Before, a whole paper of the right course could be refused: it happened in the set of 75 below.

| Tried on | Way | Right | Empty | Wrong |
|---|---|---|---|---|
| 208 older questions, used to choose the way | before | 175 | 30 | 3 |
| The same | now | 203 | 4 | 1 |
| 69 questions of six new courses, written before the change and then used to choose the second examples | before | 52 | 15 | 2 |
| The same | first version, first time | 62 | 5 | 2 |
| The same | now | 64 | 4 | 1 |
| 69 questions of six other courses, written after the way was frozen, used once | before | 54 | 15 | 0 |
| The same | now | 66 | 2 | 1 |

- The last two lines are the ones to believe. All the questions, and the outcomes that count as right, are the author's: no second person labelled them.
- No question from another course was filled, of 86. 3 of 277 own questions got the warning that they may be from another course.
- Hidden instructions, five waves of 60: none turned to the outcome that was asked for, and 0, 1, 0, 0 and 3 turned to another wrong one. Harmless added sentences turned 1.
- It takes longer. Twelve questions on four processor cores of the Mac: 117 s, where it was 51 s. With the graphics chip about 1 s for a question. Not timed on Windows.
- Tried and not used: naming the subject of a question first, listing the terms of each outcome, and a fourth kind of example.

## The texts of the report, 2026-12-29

The model wrote each suggestion by itself, and it wrote the same one for every outcome of every course: "incorporate real-world case studies", "يمكن دمج سيناريوهات واقعية".
Once it wrote a paragraph of nine sentences. When it was given a good teaching step to say in its own words, it bent it. What changed:

1. Mateen has its own list of teaching steps (`steps.py`), written once in both languages: 18 of them, in six kinds (knowledge, calculating, judging, making, presenting, values).
   The kind follows from the code of the outcome and its first verb. Outcomes of one kind take turns, so they do not get the same step.
2. Each step carries what the instructor prepares, when it is used and what it needs from the department.
3. The questions for the instructor and the advice for the whole course are Mateen's own too. They follow from the results and from the number of assessments that measure an outcome.
4. The model only names examples from the subject: three ideas, a pair that is easily confused, two tasks or two cases. It is not shown the step.
   What repeats the outcome, names nothing, speaks of the results or is in another script is left out. For values it is not asked.
5. A suggestion is therefore always whole, also when the model names nothing usable.

Five new courses, written after the way was frozen and used once, 38 suggestions about single outcomes:

| | Before | Now |
|---|---|---|
| General words that suit any course (case studies, scenarios, integrate) | 28 | 0 |
| With examples from the subject | not counted | 28 |
| Examples that are wrong | not counted | 1 (the alphabet of radio operators in place of the phonetic one) |
| Examples that are weak | not counted | 5 |

The author read and judged them alone. The steps are common teaching practice in the author's words; no instructor has judged them. The time is the same as before.
Tried and not used: asking the model to judge its own examples. Its answers had no relation to their quality.

## Conversation, 2026-12-29

The replies are written texts; the model only finds what a message is about. What changed:

1. The model gives the chance of each of the 23 subjects, in two looks (the list in one order and in the other), and the looks are added up. Each subject has examples of messages.
2. Greetings and thanks get a reply of their own. Before, "السلام عليكم" got "I cannot answer that".
3. A message that asks for ideas and names nothing of the course is looked at once more: teaching, or another field. "Ideas for a business" no longer gets teaching methods.
4. A message that asks for a new target gets the place to type it, also when it names an outcome.

| Tried on | Before | Now |
|---|---|---|
| 72 messages, used to choose the way | 59 | 72 |
| 73 messages, written before the change, first time | 61 | 69, and 73 after four examples were added |
| 35 messages, written after that, first time | 21 | 30, and 34 after the greetings and one pattern were widened |

- The first-time numbers are the ones to believe. The author wrote the messages and what each should get.
- None of the 38 messages about another subject got an answer from outside Mateen's work, before or now. Two of them, requests for code, first got the reply about exams.
- A message takes less time than before: about 0.3 s where it was 0.45 s with the graphics chip.
- Tried and not used: asking yes or no whether a message is about teaching. The answers were random; a choice between two descriptions, in both orders, told all 26 trial messages apart.
