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
