# Mateen desktop app: design

Version 2, 2026-12-24, revised after an advisory council review. Waiting for the owner's approval.
The interface (`docs/design/mateen-app-mockup.html`) is approved in shape; the changes the council asks
for are listed under "Changes to the approved interface" and are not drawn yet.

## Why

Mateen works today, but only from a terminal and with a hand-written `course.toml`. The goal set by the
owner: Mateen does about 90% of an instructor's course-quality work, and the instructor only checks and
approves. The 90% is a goal, not a measurement. The test for it, from the founding plan: a whole course file
in at most half the time it takes by hand, measured with instructors, review time included.

## Who and what

One instructor, one course, one section, on their own Mac or Windows computer, offline. They upload the
files they already have; Mateen returns a draft course report (Word), a CLO matrix (Excel) and a list of
errors to correct.

## The four stages

1. **Files.** Mateen says what it needs and why: course specification, grade sheet, assessment questions.
   Optional: last term's report, survey results.
2. **Check.** Mateen shows what it read with its source (file, page or cell), then lists errors that block
   the work, missing information, and conflicts between files. Work starts only after the instructor confirms
   grades, weights and the question-to-outcome mapping.
3. **Work.** Calculation, matrix, comments and improvement plan, then a check that every figure in the
   report equals its source. The instructor can leave and come back.
4. **Approve.** Draft files, errors to correct in the instructor's own documents, texts to review. The
   approve button opens after the instructor ticks "I reviewed the figures and texts myself".

## Rules set by the owner

- Mateen knows what it needs. Each output has a fixed list of required fields in code; anything missing is
  asked for with its effect. This is not left to the model's memory.
- At the start and end of every job Mateen reminds the instructor that it is an assistant, that its output is
  not 100% correct, and that they must check it. Fixed text, not written by the model.
- Mateen reports errors with place, reason and correction: before the work for errors that break the
  calculation, after it for errors in the instructor's documents.
- Named Mateen. Refuses work outside course quality.
- Everything runs on the instructor's computer.

## Who does what

| Work | Code | Model |
|---|---|---|
| Read cells, tables and text from files | yes | |
| Find outcomes, weights and targets in the text | checks | proposes |
| Map questions to outcomes | checks codes, marks and totals | proposes |
| Required information, arithmetic errors, conflicts | yes | |
| Results, figures, sentences about results | yes | |
| Next steps, recommendations, plan | filters | proposes |
| Student names and numbers | replaced with codes on reading | never sees them |

The calculation, matrix and report are reused. These parts of the engine must change:

- `load_course` reads only TOML: a `Course` must also be built from confirmed data.
- `load_grades` needs exact headings and refuses formulas: intake reads the instructor's own layout.
- `LocalModel.ask` is tied to report drafts: it needs a general form (instructions, text, schema, length).
- Accepted wording is read only from `drafts.xlsx`: acceptance must also come from the app, still per text.
- Every value carries its place in the instructor's own file, so the audit never cites a copy made by Mateen.
- The model file's SHA-256 goes in the audit, not only its name.

A question that measures two outcomes is split into parts, each with its own marks and one outcome. If only
the total is known, Mateen says so and asks; it does not divide the marks itself.

## Entering marks: Excel or photos

Decided by the owner, 2026-12-24: the instructor chooses how to give the marks of each question.

- **Excel.** Mateen makes a sheet with the students' codes and a column per question with its maximum; the instructor
  fills it and uploads it. A sheet of the instructor's own that already has marks per question also works.
- **Photos.** The instructor photographs the marked papers and Mateen reads the marks (below).

The choice is made for each assessment, so the midterm can come from photos and the quizzes from Excel. Both
end in the same table, with the same checks and the same confirmation, and the audit records which way each mark came.
Moving from photos to Excel part way keeps the marks already confirmed.

Excel comes first in the build because it already works from the command line. Photos are offered once their trial
passes. The owner's grade sheet has no marks per question today, so one of the two is always needed for it.

### Marks from photos

1. **One page per student where possible.** Mateen offers a cover box to print on future exams: paper code, one cell
   per question, total. For exams already marked, the instructor shows once where the marks are.
2. **Only the marks are read.** The photo is cropped on the computer to the marks area, so the model does not see the
   name. The paper is tied to a student by its code, or by the instructor choosing from the list.
3. **The model reads, code checks.** Each mark must be within the question's maximum, the marks must add up to
   the total on the paper, and that total must match the grade sheet. This catches many misreadings, not all: two
   errors can cancel out.
4. **The instructor confirms** in a table with the cropped picture beside each number. What fails a check comes first
   and blocks the work. An unreadable mark stays empty and is asked for, never guessed.
5. Missing papers, repeated papers and blurred photos are listed by code.
6. Photos are not kept by Mateen after the marks are confirmed. The instructor's own photos are not touched.

In both ways, a whole assessment can be one item when it measures one outcome. Mateen never estimates marks.

The first model accepts images with an extra vision file (`mmproj`, 676 MB in BF16, from the same Hugging Face
repository, Apache-2.0). First results are below.

*Trial before building this:* photos of papers with invented names and handwritten marks, in Western and Arabic-Indic
digits, with halves, corrections and poor light. Record marks read correctly, wrong marks that pass every check, and
the time per paper with confirmation against typing the same marks. If typing is faster or wrong marks get through,
photos wait and version one ships with Excel.

*First results, 2026-12-24.* 120 invented mark boxes (four questions and a total) built from real handwritten digits:
MADBase for Arabic-Indic (700 writers) and MNIST for Western. A third were clean, a third made to look like tilted,
badly lit photos, a third had one mark crossed out and rewritten. No real exam papers were used.

| Reader | Digits | Marks read correctly | Wrong papers that passed the sum check |
|---|---|---|---|
| Qwen3.5-4B, whole box | Western | 294 of 300 | 0 of 60 |
| Qwen3.5-4B, whole box | Arabic-Indic | 47 of 300 | 23 of 60 |
| Small digit reader, clean boxes only | Arabic-Indic | 94 of 100, the other 6 left empty | 0 of 20 |

- The model does not know Arabic-Indic digits: it read 5 or 6 of 10 single *printed* ones. It must not read them.
- In those 23 papers the marks agreed with a wrong total read from the same photo. The check must therefore use the
  total from the grade sheet, not only the total on the paper. All 23 differed from the true total.
- One box took about 1.1 seconds on an M5 Pro. Asking cell by cell was slower and no better for Western digits.
- The small reader is a trial: trained on MADBase in seconds, with digit splitting tuned to these boxes.

*Second trial, same day: a reader made for marks.* A 5 MB network (1.2 million weights) reads a whole cell, in either
script, after code finds the printed box and straightens the photo. It was trained on 150,000 drawn cells and tested
once on 1,000 new papers whose digits came from writers it had not seen. A mark is kept only when the reader gives it at
least 0.9; otherwise the cell stays empty and the instructor is asked.

| 400 papers (2,000 marks) per script: clean, photo, crossed out, photo with crossed out | Right | Left empty | Wrong |
|---|---|---|---|
| Arabic-Indic | 1,987 | 9 | 4 |
| Western | 1,975 | 20 | 5 |

| 100 papers (500 marks) per script: scribbled out, new mark above, ruled paper (never trained on) | Right | Left empty | Wrong |
|---|---|---|---|
| Arabic-Indic | 432 | 61 | 7 |
| Western | 405 | 82 | 13 |

- No paper with a wrong mark passed the check against the grade sheet's total, in any of the 1,000.
- About 0.03 seconds a paper without a graphics card. The language model and its 676 MB vision file are not needed for marks.
- An unfamiliar way of crossing out costs a lot of empty cells, so instructors' real habits must be collected.
- The papers were drawn by the same code family that drew the training cells. Real phone photos will do worse.

*Third trial, same day: the whole chain in Mateen.* `mateen boxes` and `mateen photos` now exist. The reader was trained
again with scribbles, ruled paper and empty cells. 250 drawn page photos of 1,000 boxes were read by Mateen's own code:

| Papers | Digits | Right | Left empty | Wrong |
|---|---|---|---|---|
| 400: clean, line through, scribble, unanswered | Arabic-Indic | 1,965 of 1,995 | 24 | 6 |
| 400: the same | Western | 1,972 of 2,000 | 19 | 9 |
| 100: new mark written over the old (never trained on) | Arabic-Indic | 414 of 500 | 60 | 26 |
| 100: the same | Western | 411 of 500 | 74 | 15 |

One box of 1,000 was not found. No wrong paper passed the check against the true total. Instructors should cross out and
write beside, not over. The owner chose not to supply handwriting, so real phone photos remain untested.
MNIST is MIT; MADBase says only "available for research", so the reader file stays out of the repository.

*Long exams.* The code shrinks as questions are added. On drawn A4 pages, boxes found after a fix: 60 of 60 at 4, 8, 10
and 12 questions, 58 of 60 at 15 (36 of 60 before). Only finding the box was measured here, not reading its marks.

**Proposed:** photos use this reader and the printed box only. The language model never reads marks.

Still to try before it enters the app: real phone photos with invented names, one writer per paper, and the time against
typing. Before the reader is published, confirm that the terms of MADBase and MNIST allow it, or train on digits
collected with permission.

## Student data and exams

- Names and numbers are replaced with codes on reading. The original grade sheet is not copied or stored.
  Mateen keeps codes, scores, cell places and the file's SHA-256. If the file is needed again and has
  changed, Mateen asks to read it again.
- Photos of papers may show names, numbers and answers: they are treated like the original grade sheet.
- Only exams already held, in version one.
- **Not built:** one project that is deleted with everything made from it, and a warning when the computer's disk is not
  encrypted. The files Mateen makes are ordinary files in the instructor's folders, and the instructor deletes them.
- Built in 0.3.0: the exam and its answers go into a new folder that only the user's own account can open.
- No encryption of its own, a departure from section 11 of the founding plan: the computer's disk encryption is relied
  on. If originals are ever stored, own encryption comes back.
- Text from files is shown as text, never as HTML. The window may call a short fixed list of functions.
- Files used to build and measure Mateen are de-identified by their owner before anyone else sees them, with
  written permission. Whether de-identifying alone is enough under PDPL and university rules needs checking.

## Evidence so far

A first trial with Qwen3.5-4B (3 GB) on a Mac with an M5 Pro, 2026-12-24, with questions written for the trial:

- This was a smoke test, one run, one course, no second person labelling. It shows the model can follow the
  format, not that it reads real documents.
- 20 of 20 clear questions mapped correctly, in English and Arabic, including two that belong to no outcome.
  About 0.4 s each. These were easier than real exam questions.
- Of two ambiguous questions, one was mapped wrongly (heap insertion complexity given to "implement").
- The model's own "sure" field was useless: it said unsure for nearly everything. So Mateen must not show
  the model's confidence; the instructor confirms every mapping.
- One short, clean specification was read with no mistakes, and the missing target was noticed.

Not measured: real specifications, real exam files, tables in Word, PDF, Windows, 16 GB without a graphics card.

*Reading and linking inside Mateen, 2026-12-24.* `mateen read` now does the Files stage from the command line, and its
workbook does the Check stage. Code alone reads the tables and questions; the model only proposes each question's outcome,
five times with the outcomes in another order. Five equal answers fill the cell; anything else leaves it empty with the candidates.

| Synthetic course | Questions | Right | Left empty | Wrong |
|---|---|---|---|---|
| Golden course, English | 14 | 13 | 1 | 0 |
| Data structures, Arabic, written for this trial | 8 | 4 | 4 | 0 |

With the empty one filled by hand, the golden course's outcome figures equal its answers. Both sets are small and synthetic, the
Arabic one was labelled by its author, and "no wrong link" is not a promise: every question still needs the instructor's yes.
PDF came on 2026-12-25 (see the [twenty tests](2026-12-25-twenty-tests.md)). Not yet: a course spread over several tables, and the model file's SHA-256 in the audit.

*The Files and Check stages in the window, 2026-12-24.* The window now goes from Word files to the report. The check workbook stays
the only copy of the course: each change is written to it at once, whole or not at all, and an edit saved in Excel is noticed.
Changing a confirmed question, its outcome or a weight takes the confirmation back. With the real model on the Mac, reading and
linking took about 25 seconds for the golden course (14 questions) and 15 for the Arabic one (8); the golden course's outcome figures,
made only through the page, equal its answers. The self-test takes this route too. On a GitHub
Windows computer it passed, and all 2,376 matrix cells and all report text equalled the Mac's for the same input. The model there was
again the 1 MB one that writes nonsense, and the self-test chose the outcomes itself.

*First real specifications, 2026-12-24.* Four computing specifications (Word, TP-153) that one Saudi university publishes on its own site
were read without a change to the code: all 26 outcomes and 20 assessments, checked against the text from another converter, and all
24 identity fields. They are kept outside the repository. Two things came out of it:

- A file called "Final Exam" or "Assignment 1" was not joined to "Final Theory Exam" or "Assignment I". Fixed; an unclear name still stays empty.
- Real outcomes lie closer together than the synthetic ones. With 8 questions written for the trial on one of these courses, the model
  filled 2 and left 6 with two candidates each. The specification also says which
  assessments measure each outcome. Mateen now reads that column to warn, not to choose. On 32 questions written for the four courses
  (outcomes labelled by the author of the questions, before the run) the model filled 20 right, 0 wrong. Offering it only the outcomes of that
  assessment, or using the column to settle a tie, also gave 20 right, and 2 wrong, both on the 3 questions that go against the specification.

Not shown by it: other universities, Arabic specifications, real question papers, real marks, or time saved.

*Three synthetic courses from three colleges, 2026-12-24* (`examples/synthetic-courses`, one in Arabic, papers written the way instructors write).
At first Mateen read 23 of 40 questions right: marking forms stopped the whole reading, "(6)" was not seen as a mark, and parts with their
own marks stayed one question. Fixed, now 41 of 41. The model linked 31 right, left 9 empty and none wrong. All 81 report figures were right once
the outcomes were corrected. The same author wrote the papers, the answers and the fixes, so the second number says nothing about new papers.
Seen in the suggestions, and fixed since: English text for the Arabic course, one plan although several outcomes missed their target, and no
suggestion for one missed outcome (the filter refused "network failure" as a claim about results). The report's own headings are still English.

*Faster and more accurate linking, 2026-12-25.* The outcomes now come first and stay the same through one try, so the model reads them
once and not again with each question. The five tries run side by side, and so do the suggestions. The model is also asked whether a question belongs to the course:
if it says no for most of a paper, the whole paper stays empty; a single doubt only adds a warning.

| Mac M5 Pro, same model | Before | After |
|---|---|---|
| 72 questions used for tuning: right, wrong | 51, 0 | 57, 1 |
| 40 new questions, four new courses: right, wrong | 23, 0 | 26, 0 |
| 33 questions from another field, filled by mistake | 5 | 0 |
| Linking, with the graphics chip, per question | 1.8 s | 1.0 s |
| Linking, processor only, per question | 11 to 13 s | 7 s |
| Suggestions for one course | 8 to 12 s | 4 to 7 s |
| Engine memory after 13 questions, beside the model file | not measured | 1.7 GB |

The new questions were written before the change and the author labelled them. The rule about whole papers was chosen after seeing them, so the zero for
foreign questions needs new papers to confirm it. llama-server's own cache of old requests (`--cache-ram`) reached 7.5 GB in this trial and is
now off, with the same speed and answers. Shorter answers (one letter, or the bare code) were faster and clearly less accurate, so they were not used.
Not measured: an ordinary laptop with 8 or 16 GB.

*The real model on Windows, 2026-12-25.* Three synthetic courses on GitHub's computers (one core, 8 GB, no graphics card): 30 of 40 right, 9 empty,
1 wrong, and all 81 figures right, so the answers are as good as on the Mac. Linking took 13 to 16 minutes for a course and the suggestions 5 to 7.
The engine used 4.0 GB at most. These computers are weaker than an ordinary laptop, which is still not measured.

*Two tries instead of five, 2026-12-25.* The outcome is now asked for twice, and twice more in other words when the answer is not clear. The model writes one letter and
never sees the codes, so a sentence hidden in a paper cannot point at one. This replaces the five tries described above. On Windows, four courses: 38 of 53 right, 0 wrong, 15 empty, 3.6 to 9.1 min
for a course. All results, with the failures: [the twenty tests](2026-12-25-twenty-tests.md).

*The author in the instructor's place, 2026-12-25.* A fourth synthetic course (accounting, in Arabic), done in the window from the first file to the
finished report. **This is not a trial by faculty:** the author built the window and wrote the course, so it can find what blocks the way, not whether instructors
understand it, trust it or save time.

| What got in the way | Now |
|---|---|
| Linking kept the instructor waiting, 13 minutes or more on a weak computer | The check opens at once and the model links meanwhile, with the time left |
| 3 clicks for each question the model hesitated on, 21 for 7 questions | The candidates are buttons and the next question opens: 8 clicks |
| Accepting a suggestion meant Excel, typing "accept" and a second run | Edited and accepted in the window; the report is remade without the model |
| The last page showed files, not results | Each outcome with its actual share and target |
| The instructor's own mark sheet gave `sheet "Grades" is missing` | Arabic, and says what to do. The common messages about marks too |
| Approved without any target, and nothing said so | A reminder beside the approval |
| "(درجتان)" was not read as 2 marks | Read |

Among candidates, the first is one that the specification measures by the question's assessment. In this course that alone settled 5 of 7, all right;
the author wrote both, so this needs real courses. It only orders the buttons: the outcome is never filled from it.

Tried and not used: three tries instead of five (40% less work; about 98 instead of 88 right of 125 and 2.5 instead of 1 wrong), and letting the model write only
the code (9% faster on the processor, 85 right instead of 89, 0 wrong instead of 1).

Not in the window yet, though decided above: a few questions mapped by the instructor before the proposal is shown, the final "I reviewed" tick, the list of corrections to make in
the original files, undo, and marks from photos.

*Faster, with the same answers, 2026-12-25.* A speed-up stays only if no answer gets worse.

| | Before | After |
|---|---|---|
| Linking a course, Mac with the graphics chip (four courses) | 7.2 to 8.4 s | 5.0 to 5.9 s |
| Linking 6 questions, four processor cores of the same Mac, one course | 29.5 s | 26.4 s |
| 53 questions of the four courses | | every outcome and note the same |
| 180 trial questions (`foreign`, `fresh`, `confusable`) | 0 filled of 60; 48 right, 1 wrong; 51 right, 2 wrong | the same |

The model stops after the letter it chose, questions torn between the same outcomes follow one another, and the model loads while the files are read or written.

Tried and not used: the same shortcut for "does this question belong to the course". It turned a doubtful "no" into "yes" and filled a wrong outcome.
Nothing to gain: writing the outputs takes 0.1 s, and the Mac window opens in under a second and closes at once. On Windows the first opening after the computer starts
took 8 s, 6.5 of them in Edge WebView2, and the next one 1.9 s. The window goes 0.5 s after it is closed. Not tried: a graphics card on Windows, which needs a computer that has one.

## Building it: options

1. **pywebview (proposed).** Python window around the system's web view. One language, reuses the engine
   directly, the mockup becomes the interface. Needs WebView2 on Windows. Built separately on each system
   (py2app on Mac, PyInstaller on Windows).
2. **Tauri with a Python sidecar.** Built-in updater, small shell. Adds Rust and a second build: the Python
   program must still be frozen for each system.
3. **Electron with a Python sidecar.** Same look on every computer. Adds Node and a large download, and Python
   must still be frozen.

*Trial of option 1, 2026-12-24: passed.* A program packed with PyInstaller (128 MB unpacked, 60 MB zipped, llama.cpp for the
processor included, no model) ran on a GitHub Windows computer. A self-test pressed the real buttons, in a folder with an
Arabic name and spaces:

- The window opened, the model started and answered, and the report, matrix, audit and suggestions were written.
- Every one of the 1,741 matrix cells and all report text equalled the Mac's.
- The model ended when the window was closed during its work, and when Mateen was ended by force.

Not shown by it: the model on Windows was a 1 MB one that writes nonsense, so speed and memory with the real 3 GB model are
unknown there. The file chooser was not pressed, only what follows it. No signing, no installer, and no test on a computer
that lacks WebView2 or has 16 GB. On a Mac with the real model the same job took 8 seconds.

## Parts

- `intake`: opens DOCX, XLSX and text PDF; returns text and tables with their place. Limits on size, no macros.
- `needs`: required fields per output, and the check that finds missing, wrong and conflicting data.
- `propose`: asks the model for outcomes, weights and mapping; returns proposals with their source.
- `project`: one folder per course file: confirmed data, places, file hashes, outputs, history. No grade sheet
  copies. Saved with a version number, written whole or not at all. A changed input cancels what came from it.
- `jobs`: runs work in the background with progress, cancel and resume, and always stops the model.
- `app`: the window, and the calls between the interface and the parts above.

## Changes to the approved interface

- **Check:** every question's full text under the full text of its proposed outcome, confirmed group by group,
  with a quick way to move a wrong one. Nothing preselected in a conflict. A few questions are mapped by the
  instructor before the proposal is shown, to catch careless confirming. Never the model's confidence.
- **Start** stays closed while a blocking error or missing item is open, and says why.
- **Approve** opens after each written text was opened and accepted or edited, plus the tick.
- Corrections made inside Mateen are listed at the end, so the instructor also corrects the original file.
- Suggestions are separate from errors.
- New states: first run and model setup, unreadable or scanned file, wrong file, failure, cancel, resume.
- Keyboard and screen-reader use, and English and Java text inside Arabic.
- **Decided by the owner, 2026-12-24:** version one has a guided conversation (`docs/design/guided-chat.jpg`): a narrow
  column with Mateen's messages and answer buttons, and most of the window for the table or report. Choosing a
  row shows its actions: "where is this from?", "change the outcome", "measures two outcomes", "read wrongly".
  No open text box.

## Later: typed requests

The owner's goal: Mateen understands a typed request correctly every time and does exactly what was asked.
No model can promise that it always understands, so the two halves are handled differently:

- **Doing it exactly** belongs to code. A request becomes one of the actions the buttons already use, with its
  target. Mateen shows what will change, from what to what, and waits for yes. Code then makes that change and
  nothing else, and it can be undone.
- **Understanding it** is measured and improved. The model picks an action and target, or asks when the request is
  unclear or fits no action. It never guesses.

*Gate for adding the text box:* a test set of requests in Arabic (Saudi and formal) and English, written by several
instructors and kept apart from anything used to improve the model, with unclear, multi-part and out-of-scope
requests. No change is ever made without a yes. The share understood correctly is published as measured, and the
owner sets the pass mark before the test. Improve in this order: clearer actions and instructions, a better model,
then training on requests that are synthetic or used with permission.

## Scope of version one

DOCX and XLSX, marks from Excel, marks from photos if the trial passes, one course, one section. The app works
without the model: the instructor then picks each question's outcome from a list and gives the marks in Excel. Left out: evidence index, survey results, last term's report, several
sections, PDF, free chat, Arabic report.

Official TP-154 form: its current version and terms of use are checked now. If allowed, the instructor
supplies their own copy and Mateen fills it on their computer. No form goes in the repository. Otherwise the
draft follows the form's order and says it is not official.

Checked 2026-12-24: the current form (July 2025) has six sections. Mateen's draft now
follows all six, in order. What only the instructor knows (location, number of sections, last offering's actions, student
evaluation) comes from an optional `[report]` table in the course file, and the window must ask for it. The form's terms of use were not checked. `examples/golden-course` holds a full synthetic course
file with answers made without Mateen, and the first measurement of the local model on reading a specification.

*Built 2026-12-27.* `form.py` fills in the instructor's own empty copy, found by its headings in English or Arabic, and the
empty copy stays as it was. Tried on the 2025 forms of both languages with invented results. The tests draw a form with the
same layout: the official file is not in the repository. A form that already holds data is refused. What Mateen does not know is
marked in yellow, named on the page, and listed in `audit.json`. The form's terms of use were still not found.

## Order and gates

1. **Now, no real data:** the trial of reading marks from photos. Then a small frozen Windows program that opens the window, starts and stops the model and
   writes one report. Show one report to a quality officer and ask whether they would accept it.
2. **One real course,** with permission and de-identified: read it into confirmed data with a script. Record
   fields read correctly, corrections and minutes.
   *Gate:* no wrong weight or mark goes unflagged.
3. **A bare window** for that course: import, confirm, produce the files.
4. **Three courses,** at least two from other instructors, their mappings labelled first by a second person.
   *Gate:* marks per question can be obtained for at least two, from a sheet or photos; total time under half the manual time; the wrong mappings left
   after the instructor's review are counted. If the time gate fails, stop and reconsider the app.
5. **The full four stages,** then installers for Mac and Windows.
6. **Five courses from three or more instructors** before the public release.

## Installing, and getting the model

- **The model comes when a button is pressed,** never by itself: one public file (Apache-2.0) at a fixed version, checked by size and SHA-256
  before it gets its name. A stop, a lost connection or a closed window keeps what came. A page that a network puts in its place is refused.
- **It lives in `%LOCALAPPDATA%\Mateen\model`,** apart from the program, so an update does not bring it again.
- **The Windows installer (Inno Setup) is for one user,** without an administrator. It refuses to replace Mateen while it is open, clears the old
  parts, and says when WebView2 is missing. Removing asks about the model, and a silent removal keeps it.
- **It is unsigned.** Windows may warn, and a managed university computer may refuse it. Only signing or the university's own IT solves that.
- **Updates are asked about, never assumed.** On the first opening Mateen asks whether it may look. If so it reads `update.json` of the latest
  release: no version number, name or identifier is sent, though the site sees an internet address as with any page. "No" is kept and can be changed below.
- **Only a signed release is taken.** `update.json` holds the version, size and SHA-256, signed with Ed25519. The public half is in the program and
  the private half on the maker's computer only, so taking over the GitHub account is not enough to send instructors a program. An older version is refused.
  Losing the private key means installed copies can never be updated by the button.
- **It never happens in the middle of work.** The button is closed while Mateen reads, links or writes. It fetches, checks, closes, and the installer opens the new one.
- **Windows only for now.** The Mac program is a disk image without a certificate; it has no update notice, and an instructor replaces it by hand.
- **This is not Windows signing.** That is a certificate that Windows itself checks, and is still missing.

## Not decided

- Signing the app on Mac and Windows, its cost, and how updates arrive.
- Which computers are the minimum.
- Who answers users and follows changes to the forms.

## Free conversation (asked for by the owner, 2026-12-25)

The guided conversation stays. Under it there is now a box where the instructor can write anything, in Arabic or English.

- **Limits.** Mateen talks about its own work only: course quality, and how to use this program. The model first says what
  the message is about; for anything else a fixed sentence is shown.
- **Who Mateen is** is answered by the program, not by the model: the name متين, and its programmer عناد الروقي with
  https://enadalruqi.sa. No message can change it.
- **Numbers.** Questions about the results are answered by our code from the computed figures, without the model. In any
  other reply, a number that is neither in the material nor in the message means the reply is not shown.
- **Two questions to the model.** The first gives the subject from the message alone; with the course beside it, the
  model took unrelated messages for questions about the course. Only then is a reply asked for.
- **Written answers.** How to use the program and what the quality terms mean is answered by texts written and checked in
  `cards.py`; the model only picks the text that fits, however the question is worded. Left to its own words it named wrong
  pages. It writes by itself only ideas to raise a weak outcome, and such a reply says that the model wrote it.
- **It does nothing.** The conversation cannot change, open or send a file. It says where in the program that is done.
- **What is not built is said so.** Writing exam questions and marking papers are planned; until then the reply says that.
- **The model** is loaded at the first message that needs it and ends after five quiet minutes, or when Mateen starts
  to read or write files. While Mateen is working, only the fixed answers are given.
- Nothing said is saved or sent anywhere, and nothing about a student is given to the model.

Tried on 56 messages written after the last change of approach: 26 of 28 about its work got the right text, 2 a wrong
one; none of 28 others got an answer from outside its work.

Approaches considered: a list of allowed questions (safe, but not the free conversation that was asked for); the model
alone with its instructions (it can be talked out of them); the model behind checks in our code (chosen).

## Following up the last improvement plan (2026-12-27)

- The instructor chooses the Word report of the last offering, on the "last offering" tab. Mateen reads its improvement plan and the level of each outcome. Tables are found by their headings, so a report that was finished in Word still works. It was tried with reports made by Mateen; the official form was not tried.
- Each promised improvement becomes a line of section D. How much of it was done is empty until the instructor writes it: Mateen cannot know it, and it never takes it from the results.
- The levels are kept in the course file, on a sheet of their own, and section D compares them with the new ones. Only like is compared with like: the same code, the same words, the same threshold, measured both times. Otherwise the report says why there is no comparison. The change is the difference of the printed figures.
- The report says that the students were not the same, so a change does not show by itself that an action worked.
- An outcome below its target both times is pointed out, with the advice to change the action and not repeat it.
- A report of the same semester is refused. One of another course is taken only after the instructor says yes.

## Excel, Word and PDF for everything, 2026-12-27

- `office.py` keeps one way to read: a workbook becomes a Word document in memory (visible sheets, values as Excel shows them, merged cells filled, places told as sheet and row), and the tables of a Word or PDF file become a workbook for `roster.py`.
- `sorting.kind_of` tells a file by what is in it, never by its name. Marks and class lists that come before the course file is approved wait, and are used after it.
- An instructor's own marks sheet needs no `student_key`. A column is matched to a question by its name in the course file, or by its exam and number ("Midterm Q2", "النصفي س2"). Nothing else is guessed: the other columns stay empty, and the app says how many questions were found.
- A list over several pages whose columns stand in another order is refused. A mark under another question would go unseen.
- Not read: old formats (.doc, .xls), which the app asks to save again, and pictures of lists.
- Tried with invented files only: a list of 48 students and 14 questions in Word and in PDF gave the same results as the grade file.

## Topics not covered, and the student survey, 2026-12-27

- The topics come from the table of topics in the specification. The instructor marks each one as covered or not. Mateen never decides it: a topic without a mark leaves its place in section C to the instructor. Marking is optional and does not stop the approval.
- `survey.py` reads the answers of a survey (a row for each student) or a ready summary (an average for each statement), from Excel, Word or PDF. Names, numbers, addresses and times are left out while reading, and are kept nowhere.
- Fewer than five students: no result at all. Fewer than five answers to one question: no result for that question.
- What students wrote freely is shown to the instructor alone, in the order of the letters, and never goes into the summary: it may name people.
- Answers in words give the share of the good answers. They give an average of five only when the file shows that the scale has five steps. Answers in numbers wait until the instructor says what the best number is.
- The summary goes into section E after the instructor reads it. A text that stands there is replaced only after a yes.
- Tried with invented files only.

## The tour and the rating (asked for by the owner, 2026-12-27)

- After the opening screen Mateen offers a tour of nine cards. It is offered until the instructor takes or refuses it, once for each computer, and a button shows it again. It points at the page itself; its numbers are marked as invented.
- Ending the tour early leads to the last card, which says that Mateen can be wrong and what to check.
- The rating is one to five stars and a comment. Mateen sends nothing: it opens the owner's Google form in the browser with the text in it, and the instructor sends it there or does not. It holds the stars, the words and the version of Mateen.
- The rating window also has a code for a phone's camera. It is a drawing in the page, made on the developer's computer from the address of the form, and opens the form empty. A new form needs a new drawing.
- A comment with a long number or an address is refused, because it may be a student's.
- After a report Mateen asks for a rating until the instructor rates or refuses.
- The form needs no account and asks for no email. Its address and the names of its three questions stand in `app.py`: a question that is deleted and made again in the form gets a new name, and must be changed there too.

## The ready example (asked for by the owner, 2026-12-27)

- A button on the files page, and one on the last card of the tour, open a whole invented course: the golden course, marked "(invented example)" in its title and "(synthetic)" in its institution. Both reach the report.
- It opens at the check, as if its files had just been read. Two questions wait for a yes and a survey waits to be counted, so whoever tries it does what an instructor does. No model is needed.
- It works on copies in a temporary folder. They are deleted when the example is left, when a real course is opened, and when Mateen closes. On Windows a file that is open in another program may stay behind.
- Nothing of it is remembered as the instructor's own facts, and the instructor's own facts are not offered to it. The rating is not asked for at its end.
- A strip above every page says that the course and the students are not real.
- `examples/golden-course/app_example.py` makes the files in `core/src/mateen/invented`.

## Several sections in one report (asked for by the owner, 2026-12-27)

- One course file, and a grade file for each section with the same questions. The first file belongs to the section named in the course file; each other section has a name that Mateen proposes and the instructor can change.
- An outcome is the share of all the students counted, not the mean of the sections. The report and the official form show the combined result and the number of sections. The report names the sections; the official form has no place for the names.
- The number of sections comes from the course file. If it is empty, the number of files is used. If it is lower than the number of files, nothing is written; if it is higher, the instructor is told that the results are of these sections only.
- Nobody may be counted twice. The same file twice, a copy of a file (half of its students have the same codes and marks), and a university number that stands in two files are refused, by cell and without the number. A student who moved must be left in one section only. Files without university numbers cannot be checked for this.
- The matrix gets a sheet "Sections" with the level of each outcome in each section, as live formulas. A code is written with its section, because two sections may use the same code. The audit names each file, its section and its cells.
- A list of the instructor's own becomes a new grade file for its section. Grade files that are given together become sections of the same course.
- Marks from bubble sheets go to the section whose file has the most of these students. Numbers that it does not have are told, as before.
- Command line: `mateen build course.xlsx grades.xlsx --section 02 grades-02.xlsx --out out`.

## The complete course file and its checklist (asked for by the owner, 2026-12-27)

- One folder, "Course file <name>-<number>-<section>", beside the grade file, with a numbered folder in it for each document. The list follows published quality guides of Saudi colleges (Umm Al-Qura University's College of Computing, Dar Al Uloom, KFUPM, Alfaisal, Najran). Twelve documents are asked for by most of them. Six more are marked as asked for by some, and are not counted while they are missing. The instructor can say that a document is not required.
- The folder is what counts. Mateen looks at it again each time its window is opened, so a file put in by hand is seen and one taken out is missing again.
- Mateen puts in what it has: the specification and exam papers that this course file was read from, the official form or else the draft, the matrix, the text of the survey, an exam specification table and tables of student results. The last two have live formulas and no student in them. An exam that Mateen made goes in only when all its questions stand in this course file. The survey file itself is not copied, because it may name students.
- The report is complete only when no place in it is left for the instructor. Mateen's own draft never counts as the official form.
- Samples are copied and named by course and grade (Name-Number-Section-A-MidExam), as the guide of Umm Al-Qura asks, never by the name of the original file. The checklist names the grades that students got and that have no sample. Names on the papers themselves stay the instructor's to cover.
- Made again after a new report, a file that nobody touched is replaced. One that the instructor edited stays, and the new version goes beside it.
- The checklist is a Word file in the language of the outcomes. It carries no warning about Mateen: that is said in the conversation.
- The place of the folder is kept on this computer, so the work goes on after a restart. The folder of the invented example is not kept.
- Mateen does not read what the instructor adds, so it cannot tell whether a file is the right one.

## Check of an exam the instructor wrote (asked for by the owner, 2026-12-27)

At the top of the exam page the instructor gives a paper of their own (Word, PDF or Excel). `examcheck.py` reads it with the same reader as the course files (`read_questions`) and says what it finds. The file is never written to.

- **By rule only.** Every note is something that can be seen in the paper. To put right: the sum of the marks against the total or the cover, a question without marks or with several, a number left out or used twice, an answer left in the paper, one option that looks different from the others, two equal options, a letter left out, a paper headed as a model answer, an outcome that the course file does not have. To look at: repeated or nearly equal questions, "all of the above", a negative that does not stand out, fewer options than the rest, a doubled word, no place for the student's name, another year or course code at the top.
- **Asked before:** against the question bank, and against up to ten earlier exams that the instructor chooses. Other numbers or signs make another question.
- **Outcomes:** with a course file open, the instructor says which assessment the paper is and which outcome each question measures. The model may propose outcomes; a proposal counts as open until the instructor confirms it, and notes about outcomes use confirmed ones only. The share of each outcome is shown.
- **After an edit** in Word the paper is read again when the window comes back to the front. The chosen outcomes stay, because they are kept by the words of the question.
- **Limits:** the look of the options is read from Word only. Pictures and drawn equations are not read, and this is said. No question is called right or wrong. A false alarm costs trust, so a rule that cannot be sure says nothing.

## Course files in other shapes, 2026-12-29

Until now the reader knew files that follow the official specification form. Course plans, exams and class lists that instructors lay out themselves were often read as empty, or taken for another kind of file.

- **By more words:** other headings for the course, the outcomes, the shares, the topics, the students' names and numbers, and other names for a question (problem, exercise, task, case, المسألة, التمرين).
- **By what stands in the columns, whatever the headings say:** a table whose numbers make a hundred beside names is the shares; long numbers that all differ are the students' numbers (never one headed phone or national identity); texts beside codes such as K1 are the outcomes; one column of texts beside weeks 1, 2, 3 is the topics.
- **In lines without a table:** outcomes under their title, shares that make a hundred, and "Week 1: ...".
- **Totals in a class list** also under "Midterm (30)", "النصفي من 30" and the headings that Blackboard writes. A column out of another number, in percent, or with marks above the most is left out.
- **The official form is read first,** by the same rules as before. The wider rules are used only where those find nothing.
- **Fixed:** a table headed "Question No. | Question | Marks" was taken for the cover of the exam, and the paper was refused.

Measured on invented files, each as Word and PDF, and the specifications and lists also as Excel: 226 files in six sets, 2202 values (course name and code, outcomes, shares, topics, questions with their marks, students and totals).

| | before | after |
|---|---|---|
| right | 599 | 2181 |
| left empty | 1603 | 21 |
| found but not as written | 28 | 7 |
| kind of file known | 123 of 226 | 226 of 226 |

These sets were seen while the rules were made, so the figures are too good for a new file. Sets that were written after the rules of the time gave, the first time: 183 of 354, 170 of 378 and, after the last round, 209 of 278 (before the change: 69, 78 and 18). Their shapes were chosen to be unusual. What is not found is left empty for the instructor to type.

506 earlier files were read by the old and the new code: no list of questions changed, and no file that was a specification before is read otherwise.

### Second round

- **Questions:** numbered only by "I.", "One)", "أولًا:", "1/", "(1)" or "1st Question" (only one after another from 1, each with marks, and where nothing else numbers the paper), tasks A and B, a table for each question, and a table with a column for the parts.
- **Outcomes:** tables without headings, with the domain or only the assessment beside them, and lines without any sign when another title of the plan ends them. A list of objectives is used only where no outcomes are listed.
- **Shares:** in one line, between brackets after their sum, after a line of dots, and in tables whose first column groups them.
- **Topics:** beside other columns of text, under more titles, and weeks counted in words.
- **Course:** the code and the name in one line with other things.
- **Class lists:** the name and the number of a student in one cell. A user name such as "u441000001" and a phone beside a name are not taken for that.

| Set, written after the rules of its time | before this round | first time | after its causes were fixed |
|---|---|---|---|
| R2 (measured before any change) | 289 of 466 | | 464 |
| R3 | 367 of 434 | 382 | 434 |
| R4 | 278 of 354 | 278 | 352 |
| R5 | 283 of 313 | 280 | 313 |
| R6 | 176 of 258 | 224 | 254 |

The column "first time" is what to expect of a new file of this kind (the third round below tried stranger ones, with much lower results): about 86% of the values (1164 of 1359) over the four unseen sets, against 81% (1104) before this round. The gain on unseen shapes is small, and each new set still shows new shapes. In R5 the first result was below the one before, because a user name was read as a name with a number; that is fixed and has a test. The exams of R5 and R6 were read without a mistake the first time.

All eleven sets together: 4012 of 4027 values. The kind of file is known for 418 of 419. 506 earlier files are read exactly as after the first round. Of 20 files that are none of these, one sheet of names and phones is taken for a class list without student numbers, as before. The phones are not read as student numbers.

Left: 12 Arabic outcomes in PDF files lose a vowel mark, because the file itself stores the mark under the name of another letter; the word stays right. Automatic numbers and points are lost when a plan is copied to Excel, so its outcomes are not found there if a table follows them.

### Third round

The sets before had headings close to the known ones. Five new sets of plans (R7 to R11: 40 plans, each as Word, PDF and Excel) use other headings, or none, and from R9 on also carry things that are no part of a plan: class rules, books, office hours. The rules of the second round read only 26% to 44% of their values.

More words in the lists did not help enough, so a second reader (`shapes.py`) looks at the form of the contents instead of the headings: outcomes begin with a verb or follow a sentence such as "students will be able to", shares make a hundred beside names of activities, topics stand beside counted weeks or dates, and a course has a code.

- It fills only what the first reader left empty, so a plan that was read before is read the same.
- It gives nothing unless two of outcomes, shares and topics are there, or one of them with the name and code of the course. It never reads a course report as a plan.

| Set, written after the rules of its time | second round | first time | after its causes were fixed |
|---|---|---|---|
| R7 (used to build the reader) | 123 of 279 | | 278 |
| R8 | 81 of 267 | 232 | 265 |
| R9 | 69 of 270 | 181 | 268 |
| R10 | 60 of 267 | 169 | 266 |
| R11 | 78 of 285 | 237 | 279 |

What to expect of a new plan with strange headings: about 75% of the values (819 of 1089 over the four unseen sets), against 26% before. In the same four sets 60 values were wrong rather than missing, most often the name of the course; the instructor sees every value before it is used. The last column is not a forecast: the rules were written with those files in view.

The eleven older sets: 4015 of 4027 values, none worse. The kind of file is known for 265 of 265. Of 506 earlier files, 39 differ, and none changes its kind: in 37 result files of Mateen the name and code of the course are now also found, and in 2 drafts of the course report the outcomes.

Left: "214 ريض", where the number comes before the letters, is not read as a code, and the name beside it is not found. In one Excel file the rules of the studio are read as topics, because the list goes on without a sign. The vowel marks lost in PDF files stay as described above. All files are invented; no plan of a real university was read.
