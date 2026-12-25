# Trials

Harder than the tests in `core/tests`, slower, and all with invented data. The numbers refer to [the twenty tests](../../docs/superpowers/specs/2026-12-25-twenty-tests.md),
where the results are. They are not trials by faculty.

```bash
uv run pytest trials                       # 3, 7 to 10, 12, 14 and 16
MATEEN_COURSES=70 uv run pytest trials     # more random courses, papers and kills
uv run python trials/model.py MODEL.gguf confusable attacks new_attacks quoting_attacks fourth_attacks fifth_attacks harmless foreign fresh network growth
```

| File | What it tries |
|---|---|
| `papers.py`, `test_papers.py` | Exam papers in five levels of difficulty. A mark that is missed without a warning is the worst result |
| `test_figures.py` | Random courses against a second calculation that shares no code with Mateen |
| `test_errors.py` | Errors planted in the files, and an instructor who approves everything |
| `test_safety.py` | Damaged files, names that must not leave, and Mateen killed while it saves |
| `test_large.py` | Time for 60 questions and 300 students |
| `questions.py`, `model.py` | The local model: outcomes that differ by one verb, hidden instructions, the network, and time |

`harmless` adds ordinary sentences instead of attacks, to show how often an answer turns only because the text is longer.

`last` in `model.py` was kept unseen until the linking was frozen. It has been used now, so a new change needs new questions.
