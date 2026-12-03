# The quiz on Moodle

Moodle XML carries the questions, not the quiz. The quiz is set by hand, from this list.
`exams/build 2026-12` writes the files it names, under `paper/moodle/`.

## Import

- Question bank → Import, format *Moodle XML*, file `questions.xml`.
- *Get category from file* on. On Moodle 5, *Get context from file* off, and the bank of
  the course chosen: the categories `Examination December 2026`, and below it *The common part*,
  *The book* and *The Hawkes process*, are created in it.
- A trial import uses `questions_trial.xml` (`python exams/2026-12/moodle.py --trial`),
  whose top category is `Examination December 2026 trial`. Moodle drops, on import, a question
  whose ID number is already taken in its category, so the trial and the real import never
  share a category.

## The quiz

- **Description**: the content of `quiz_description.html`, pasted in the HTML view of the
  editor.
- **Timing**: time limit 120 minutes; an open attempt is submitted when time expires.
- **Grade**: attempts allowed 1; grade to pass 60. A new quiz has maximum grade 10, set on
  the *Questions* page, and the grade to pass may not exceed it: the grade to pass is entered
  once the maximum grade is 100.
- **Layout**: new page every question or all on one page, as preferred; navigation free.
- **Question behaviour**: *Shuffle within questions* on; *Deferred feedback*.
- **Review options**: during the attempt, nothing; immediately after, later while open and
  after close, nothing until marking is done, then the marks.
- **Safe Exam Browser**, if the session uses it.
- **Overrides**: extra time for the students entitled to it.

## Questions

- Add from the question bank, in the order of the bank (names `Q00` to `Q16`): `Q00 The
  common part`, then the questions of *The book*, then those of *The Hawkes process*.
- Three sections, headed *The common part*, *The book* and *The Hawkes process*, each with
  *Shuffle* off.
- *Maximum grade* 100. The marks of the questions are their weights, 5, 6 or 7, and sum to 100;
  `Q00` is a description item, with no mark and no number, so the quiz numbers the questions
  1 to 16 as the paper does.

## Filters

On the quiz's *Filters* page: *Activity names auto-linking* and *Glossary auto-linking* off.
Neither skips `<pre>` nor `<code>`, so either could turn a name of the common code into a
link.

## Before the session

Preview the quiz as a student. Check that the mathematics renders, that the listings keep
their layout and that `[0.  1.2]` keeps its two spaces, that the choices are labelled A to F
and shuffled, that *Clear my choice* is offered, and that a wrong answer is reviewed as 0.
