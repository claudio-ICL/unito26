# Exam material

One directory per session, named `YYYY-MM`. The conventions of the sample questions,
`documentation/tex/questions/README.md`, apply unless overridden here.

A session is published here once it has been sat.

## A session

| path | holds |
| --- | --- |
| `common.py` | the code of the package the questions use, shortened; printed as the common part |
| `configurations.py` | the initial book, the stream, the Hawkes specifications, the state, the uniforms, and the few helpers that are not the package's |
| `misreadings.py` | per question, the right computation and the five misreadings behind the wrong choices |
| `paper/` | the paper: `main.tex` and one file per part; `handout.tex`, the conventions and the common part, printed for each student |
| `paper.py` | reads the questions, their choices and the key from the paper; writes the lecturer's key under `paper/key/` |
| `moodle.py` | writes the Moodle import file of the paper, and the description of the quiz, under `paper/moodle/` |
| `moodle-settings.md` | the settings of the quiz on Moodle, which the import file does not carry |
| `verification/` | notebooks that run every question and assert the key of the paper |
| `solutions/` | worked solutions with pen, paper and calculator |
| `test_exam_YYYY_MM.py` | holds the above together |

- `common.py` and `configurations.py` are the single source. The paper prints them by
  `\lstinputlisting` between marker lines `# <name>` and `# </name>`, so that the printed code
  is the code that runs. Notebooks import them and never redefine them.
- The paper labels the choices (A) to (F), and the verification notebooks, the worked
  solutions and the key refer to them by these letters. Moodle shuffles the choices for each
  attempt; the paper is the one order in the repository.
- The key is derived, never typed: the paper marks the right choice `\correctchoice`, and
  the class writes its letter to `main.key`.
- `moodle.py` converts the TeX of the paper to HTML: a listing becomes `<pre>`, numbered as
  in the PDF, and the macros of the notation are expanded for MathJax. It raises on a command
  it does not know, which is then taught to it or kept out of the paper.
- The class is `unito26exam.cls`, found by `TEXINPUTS` with the notation and the listings
  style of `documentation/tex/include/`. A question names a line of the common code by its
  number in `common.py`, which is the number printed beside it.
- An alternative to a class of the common code is a subclass `VariantQ<N>`, N the number of
  its question, printed in full in that question.
- The verification notebooks are written and run by `verification/write_notebooks.py`,
  which copies every listing from the paper into a code cell of its own, as plain
  code.

## Building and testing

From the root of the repository, in the environment `unito26`:

```bash
python -m pytest exams/
python exams/YYYY-MM/verification/write_notebooks.py
exams/build YYYY-MM
```

`exams/build` writes the key and the import file, builds the paper, the handout and the key,
and fails if a build fails, a reference is undefined, or the key the paper typesets,
`main.key`, differs from the key `paper.py` reads from its TeX. It runs from any directory,
in the environment `unito26`, which it activates when it finds `~/anaconda3`.

PDFs, the key and the import file are not committed; they are rebuilt.
