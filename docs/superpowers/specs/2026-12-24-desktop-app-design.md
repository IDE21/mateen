# Mateen desktop app: design

Draft for council review, 2026-12-24. The interface (`docs/design/mateen-app-mockup.html`) is approved.

## Why

Mateen works today, but only from a terminal and with a hand-written `course.toml`. The goal set by the
owner: Mateen does about 90% of an instructor's course-quality work, and the instructor only checks and
approves. The 90% is a goal, not a measurement.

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

The existing engine (exact fractions, matrix, report, audit, drafts) is reused unchanged behind the app.

## Evidence so far

A first trial with Qwen3.5-4B (3 GB) on a Mac with an M5 Pro, 2026-12-24, with questions written for the trial:

- 20 of 20 clear questions mapped correctly, in English and Arabic, including two that belong to no outcome.
  About 0.4 s each. These were easier than real exam questions.
- Of two ambiguous questions, one was mapped wrongly (heap insertion complexity given to "implement").
- The model's own "sure" field was useless: it said unsure for nearly everything. So Mateen must not show
  the model's confidence; the instructor confirms every mapping.
- One short, clean specification was read with no mistakes, and the missing target was noticed.

Not measured: real specifications, real exam files, tables in Word, PDF, Windows, 16 GB without a graphics card.

## Building it: options

1. **pywebview (proposed).** Python window around the system's web view. One language, reuses the engine
   directly, the mockup becomes the interface. Needs WebView2 on Windows. Built separately on each system
   (py2app on Mac, PyInstaller on Windows).
2. **Tauri with a Python sidecar.** Built-in updater, small shell. Adds Rust and a second build: the Python
   program must still be frozen for each system.
3. **Electron with a Python sidecar.** Same look on every computer. Adds Node and a large download, and Python
   must still be frozen.

## Parts

- `intake`: opens DOCX, XLSX and text PDF; returns text and tables with their place. Limits on size, no macros.
- `needs`: required fields per output, and the check that finds missing, wrong and conflicting data.
- `propose`: asks the model for outcomes, weights and mapping; returns proposals with their source.
- `project`: one folder per course file: copies of inputs, confirmed data, outputs, history.
- `app`: the window, and the calls between the interface and the parts above.

## Order

1. Read a specification, a grade sheet and question files into confirmed course data (no window yet), and
   measure it on real files.
2. The window with the four stages, on Mac.
3. Windows build, installer, first run that gets the model.
4. Later: evidence index, survey results, several sections, official TP-154 form, scanned PDF, Arabic report.

## Not decided

- How the 3 GB model reaches the instructor: inside the installer, or downloaded on first run.
- Free-form chat: how much of it belongs in the first version.
- Signing the app on Mac and Windows, and its cost.
- Which computers are the minimum.
