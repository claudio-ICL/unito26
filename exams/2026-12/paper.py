"""The paper of December 2026, read from its TeX: its questions, their choices, and the key.

Run as a script, writes the lecturer's key to ``paper/key/main.tex``: for each question its
number, label, weight, letter and right choice.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SESSION = Path(__file__).resolve().parent
PAPER = SESSION / "paper"

LATIN = ("A", "B", "C", "D", "E", "F")
SECTIONS = ("book", "hawkes")

QUESTION = re.compile(r"\\begin\{question\}\{(\d+)\}\n\\label\{question\.(\w+)\}\n"
                      r"(.*?)\\end\{question\}", re.S)
CHOICES = re.compile(r"\\begin\{choices\}\n(.*?)\\end\{choices\}", re.S)
ITEM = re.compile(r"^ \\(?:correct)?choice\b", re.M)
MARKER = re.compile(r"^# <(/?)([\w-]+)>$")


def items(block: str) -> list[str]:
    starts = [match.start() for match in ITEM.finditer(block)]
    return [block[a:b] for a, b in zip(starts, starts[1:] + [len(block)])]


@dataclass(frozen=True)
class Question:
    """A question as typeset: the TeX of its stem and of its choices, in the order printed."""
    number: int
    label: str
    section: str
    weight: int
    stem: str
    choices: tuple[str, ...]
    right: int

    @property
    def letter(self) -> str:
        return LATIN[self.right]


def questions() -> list[Question]:
    found = []
    for section in SECTIONS:
        text = (PAPER / f"{section}.tex").read_text()
        for weight, label, body in QUESTION.findall(text):
            stem, _, rest = body.partition("\\begin{choices}\n")
            block = CHOICES.search("\\begin{choices}\n" + rest).group(1)
            choices = items(block)
            assert len(choices) == 6, label
            right = [i for i, c in enumerate(choices) if c.startswith(r" \correctchoice")]
            assert len(right) == 1, label
            found.append(Question(
                len(found) + 1, label, section, int(weight), stem.strip(),
                tuple(ITEM.sub("", c, count=1).strip() for c in choices), right[0]))
    return found


def master_key() -> list[str]:
    return [question.letter for question in questions()]


def blocks(path: Path) -> dict[str, list[tuple[int, str]]]:
    """Every marked block of a file: its name, and its lines with their line numbers."""
    found: dict[str, list[tuple[int, str]]] = {}
    current = None
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        marker = MARKER.match(line)
        if marker:
            closing, name = marker.groups()
            assert (current is None) != bool(closing), f"{path.name}:{number}: unbalanced"
            assert not closing or name == current, f"{path.name}:{number}: closes {name}"
            if not closing:
                assert name not in found, f"{path.name}: {name} marked twice"
                found[name] = []
            current = None if closing else name
        elif current is not None:
            found[current].append((number, line))
    assert current is None, f"{path.name}: {current} never closed"
    return found


def key_tex() -> str:
    rows = [rf"{q.number} & \texttt{{{q.label}}} & {q.weight} & ({q.letter}) & "
            + " ".join(q.choices[q.right].split()) + r" \\"
            for q in questions()]
    return "\n".join([
        r"\documentclass[11pt,a4paper]{article}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage{mathpazo}",
        r"\usepackage[margin=2.2cm]{geometry}",
        r"\usepackage{amsmath, amssymb, booktabs, longtable, array, xcolor}",
        r"\input{snippets_stylerendering}",
        r"\input{notation}",
        r"\pagestyle{empty}",
        r"\begin{document}",
        r"\section*{Python for Finance --- Examination, December 2026: the key}",
        r"\begin{longtable}{@{}r l c c >{\raggedright\arraybackslash}p{6.2cm}@{}}",
        r"\toprule",
        r"Question & Label & Weight & Answer & Right choice \\",
        r"\midrule",
        *rows,
        r"\bottomrule",
        r"\end{longtable}",
        r"\end{document}",
        "",
    ])


def main() -> None:
    directory = PAPER / "key"
    directory.mkdir(exist_ok=True)
    (directory / "main.tex").write_text(key_tex())


if __name__ == "__main__":
    main()
