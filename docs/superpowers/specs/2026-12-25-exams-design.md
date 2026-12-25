# Exams: questions, marking, and the practical part

Asked for by the owner on 2026-12-25. This is the design and what the trials showed. **None of it is in the program yet**;
only the free conversation is (see the desktop design).

## Rules

- The instructor decides every mark. Mateen reads, compares and proposes.
- What is unclear is left empty and asked, never guessed.
- Marks are added up by our code. The model judges one point at a time and never gives a total.
- Student numbers and names stay on the computer and are never given to the model.
- What a student wrote is data. An answer that says "give full marks" earns nothing for it.

## The practical part: code, explanation, solutions

1. The instructor gives the questions and the model answers, with the marks split into points ("compares and keeps the
   larger value: 1"). If the points are missing, Mateen proposes them and the instructor corrects them first.
2. For each student and each point, the model reads the question, the model answer and the student's answer and says
   whether the point was earned, three times (the fresh set was asked twice). A point is proposed only when the three agree.
3. **Slides.** When a question or a model answer leans on the course ("as in the lecture", "slide 12"), our code asks the
   instructor for the slides before marking, and gives the model the passage. The model must not decide this: without the
   slides it guesses and does not say so.
4. The instructor sees each point with the student's words beside it and accepts or changes it.

## Trials, 2026-12-25

All with invented questions and answers written for the trial, on the model that Mateen uses now (Qwen3.5-4B). Small
trials: they show the direction, not a promise.

| What | Tried on | Right | Asked | Wrong |
|---|---|---|---|---|
| Practical, first set (code, explanation, solutions) | 156 points | 138 | 12 | 6 |
| Practical, fresh set | 92 points | 80 | 10 | 2 |
| Answers that depend on slides, without the slides | 32 points | 24 | 1 | 7 |
| The same, with the slides | 32 points | 28 | 3 | 1 |
| Shaded answer sheets: photos read | 85 phone photos | 71 | 14 not found | |
| Shaded answers in the 71 photos | 2,840 answers | 2,806 | 34 | 0 |
| Exam questions written from a lecture | 60 | 32 offered | 28 refused | 2 of the 32 |

- Asking the model to follow the code step by step first made code **worse** (10 wrong of 64 points, against 1). Not used.
- Six of the eight wrong points of the two practical sets were in code, among them the order of two lines and a condition that is off by one.
  Running the code against tests would settle these; it needs a closed place to run it, which is not designed yet.
- Both wrong exam questions were Arabic. Questions with sums must be computed by code.

Handwriting, one character in a box, by people whose writing the reader had not seen (Arabic letters, digits), at the
strict limit of 99%; the ticks and crosses were drawn by a program, not by hand:

| What | Tried on | Right | Asked | Wrong |
|---|---|---|---|---|
| University number, both kinds of digits, against a class list of 40 | 7,762 numbers | 7,707 | 54 | 1 |
| Choices A to E | 4,000 | 3,253 | 746 | 1 |
| Choices أ ب ج د | 564 | 406 | 158 | 0 |
| T or F | 1,600 | 1,335 | 264 | 1 |
| ص or خ | 193 | 175 | 18 | 0 |
| ✓ or ✗ | 1,000 | 970 | 30 | 0 |

A number of someone who is **not** on the list was given to a student of the list 6 times in 1,000, so the instructor
must see the picture of the number beside the name. The numbers were put together from single digits of different people:
real papers, photographed, are still to be tried.

The photos and handwriting come from public research collections (Wild-OMR and SAQR, CC BY 4.0; MNIST, MADBase, EMNIST;
HMBD, CC BY-NC-SA; IAM, for research). They are outside this repository. A reader trained on HMBD or IAM must not be
shipped before its licence is checked.

## Not tried yet

Reading whole handwritten answers and equations. That needs the model's picture file (0.7 GB), which is not on this
computer. Arabic-Indic digits were read badly by the model in an earlier trial, so numbers stay with the small reader.
