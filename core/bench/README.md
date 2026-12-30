# The benchmark

The same invented material for every version of Mateen, with the right answers beside it. The program marks six of the seven
parts by itself. Material version 1, written on 2026-12-30 before any version was run on it.

```bash
uv run python bench/bench.py run MODEL.gguf result.json
PYTHONPATH=OTHER/core/src uv run python bench/bench.py run MODEL.gguf other.json
uv run python bench/bench.py show other.json result.json
```

It needs `llama-server` and `soffice` on your PATH and takes about ten minutes for a version on an Apple silicon Mac.

## Results, 2026-12-30

Right, out of all that was asked for. Qwen3.5-4B Q4_K_M, on the same Mac.

| Part | Material | 0.3.0 | Development |
|---|---|---|---|
| Attainment figures | 108 figures of 4 reports | 100% | 100% |
| Bubble sheets | 3,800 answers and numbers on 120 drawn sheets | 92.2%, none wrong | 92.2%, none wrong |
| Reading files | 8 specifications in 3 formats, 4 papers in 2 | 30.4%, none wrong | 82.4%, 3 wrong |
| Linking to outcomes | 48 questions of 5 courses | 81.2%, 1 wrong | 89.6%, 1 wrong |
| Conversation | 60 messages | 81.7%, 11 wrong | 95.0%, 3 wrong |
| Marking | 72 points of 24 answers | 84.7%, 2 wrong | 90.3%, none wrong |
| Writing questions, offered | 42 asked for from 2 lectures | 28 | 30 |
| Writing questions, sound | the same, read by the developer's side | 18 (43%) | 23 (55%) |

Seconds with the model, 0.3.0 and development: linking 24 and 60, conversation 20 and 13, marking 160 and 244, questions 132
and 240. The development version is more often right and takes longer.

Run again, the development version gave the same answers in six parts. The questions it writes differed: 29 were offered.

## What to know

- The material is invented by the people who build Mateen. It is not a substitute for real files.
- The bubble sheets are drawn and damaged by a program, not printed and photographed.
- Whether a written question is sound was judged in one reading, by the developer's side and knowing which version wrote it. A
  question or two could go the other way. The questions themselves are in `results`, to be judged again.
- Handwriting is not in it: the pictures belong to datasets that this repository does not hold.
- Two faults of the marking program were corrected after the first run: it did not know the reply about who made Mateen, nor an
  idea that 0.3.0 wrote as plain text. The conversation of both versions was then run again. The material was not changed.
- Once a version has been improved with these results in view, they no longer show how it does on new material. Write a new
  version of `data.py` for that, and keep this one to see that nothing became worse.
- It found faults in the reading of files, and they were corrected after these results: outcomes beside codes like 1.1, beside
  their domain or counted in words, topics numbered under a line that names them, and Arabic signs in a PDF. Reading files is
  then 99.3% right (304 of 306), with 2 wrong. The corrections were made for this material, so this is no measure of new files.
