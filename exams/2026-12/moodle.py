"""Writes the Moodle import file of the paper of December 2026.

Each question of the paper becomes a multiple-choice question of Moodle XML, in the order of
the paper, and the common part a description item at their head. The text is HTML converted
from the TeX of the paper: a listing becomes ``<pre>``, numbered as it is in the PDF, inline
code ``<code>``, and mathematics ``\\( \\)`` for MathJax, with the macros of the notation
expanded. A command the converter does not know raises.

Writes ``paper/moodle/questions.xml``, and the front matter as
``paper/moodle/quiz_description.html`` for the description of the quiz. With ``--trial``,
writes ``paper/moodle/questions_trial.xml``, whose top category is not the real one: Moodle
drops a question whose ID number is already taken in its category.
"""
from __future__ import annotations

import html
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import paper

ROOT = paper.SESSION.parents[1]
NOTATION = ROOT / "documentation" / "tex" / "include" / "notation.tex"
MOODLE = paper.PAPER / "moodle"

TOP = "Examination December 2026"
CATEGORIES = {"common": "The common part", "book": "The book",
              "hawkes": "The Hawkes process"}

NBSP, EM_SPACE = "\u00a0", "\u2003"

MATHEMATICS = frozenset({
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "kappa",
    "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "phi", "chi", "psi", "omega",
    "Gamma", "Delta", "Lambda", "Sigma", "Phi", "Omega",
    "mathcal", "mathsf", "mathbf", "mathfrak", "mathrm", "mathbb", "text", "bar", "hat",
    "tilde", "frac", "times", "cdot", "approx", "le", "leq", "ge", "geq", "ne", "in",
    "ln", "log", "exp", "sum", "quad", "ldots", "left", "right", "lbrace", "rbrace",
})

CONTROL = re.compile(r"\\([A-Za-z]+|.)", re.S)
WORD = re.compile(r"\\([A-Za-z]+)")
STRUCTURE = re.compile(r"\\begin\{lstlisting\}.*?\\end\{lstlisting\}"
                       r"|\\begin\{center\}.*?\\end\{center\}"
                       r"|\\commoncode\{[^}]*\}\{[^}]*\}"
                       r"|\\subsection\*\{(?:[^{}]|\{[^{}]*\})*\}", re.S)
LISTING = re.compile(r"\\begin\{lstlisting\}(?:\[(.*?)\])?\n(.*?)\\end\{lstlisting\}", re.S)


def group(text: str, start: int, opening: str = "{", closing: str = "}") -> tuple[str, int]:
    """The group opening at ``text[start]``, and the index after it."""
    if start >= len(text) or text[start] != opening:
        raise ValueError(f"expected {opening} at {text[start:start + 20]!r}")
    depth, i = 0, start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == opening:
            depth += 1
        elif text[i] == closing:
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
        i += 1
    raise ValueError(f"unbalanced {opening} in {text!r}")


# ---- mathematics -------------------------------------------------------------------------

@dataclass(frozen=True)
class Macro:
    arguments: int
    default: str | None
    body: str


def notation() -> dict[str, Macro]:
    """The macros of the notation: one ``\\newcommand`` a line, the first argument
    optional when a default is given."""
    macros = {}
    for line in NOTATION.read_text().splitlines():
        head = re.match(r"\\newcommand\{\\([A-Za-z]+)\}(?:\[(\d)\])?", line)
        if not head:
            continue
        rest, default = line[head.end():], None
        if rest.startswith("["):
            default, end = group(rest, 0, "[", "]")
            rest = rest[end:]
        body, end = group(rest, 0)
        assert not rest[end:].strip(), line
        macros[head.group(1)] = Macro(int(head.group(2) or 0), default, body)
    return macros


MACROS = notation()


def argument(text: str, start: int) -> tuple[str, int]:
    while start < len(text) and text[start] == " ":
        start += 1
    if text.startswith("{", start):
        return group(text, start)
    token = CONTROL.match(text, start)
    if token:
        return token.group(0), token.end()
    return text[start], start + 1


def joined(before: str, middle: str, after: str) -> str:
    """Three pieces of TeX, with a space where a control word would run into a letter."""
    if middle[:1].isalpha() and re.search(r"\\[A-Za-z]+$", before):
        middle = " " + middle
    if after[:1].isalpha() and re.search(r"\\[A-Za-z]+$", middle):
        middle += " "
    return before + middle + after


def expanded(tex: str) -> str:
    """``tex`` with every macro of the notation expanded, to a fixed point."""
    for _ in range(1000):
        call = next((m for m in WORD.finditer(tex) if m.group(1) in MACROS), None)
        if call is None:
            return tex
        macro, end = MACROS[call.group(1)], call.end()
        values = []
        if macro.default is not None:
            if tex.startswith("[", end):
                value, end = group(tex, end, "[", "]")
            else:
                value = macro.default
            values.append(value)
        while len(values) < macro.arguments:
            value, end = argument(tex, end)
            values.append(value)
        body = macro.body
        for k, value in enumerate(values, start=1):
            body = body.replace(f"#{k}", value)
        tex = joined(tex[:call.start()], body, tex[end:])
    raise ValueError(f"the expansion of {tex!r} does not end")


def mathematics(tex: str) -> str:
    tex = " ".join(expanded(tex).split())
    unknown = {m.group(1) for m in WORD.finditer(tex)} - MATHEMATICS
    if unknown:
        raise ValueError(f"unknown command in mathematics: {sorted(unknown)} in {tex!r}")
    return r"\(" + html.escape(tex, quote=False) + r"\)"


# ---- text --------------------------------------------------------------------------------

NUMBERS = {question.label: question.number for question in paper.questions()}
LITERAL = set("_%&#${}")
STYLES = {"textbf": "strong", "emph": "em"}
DROPPED = {"protect", "clearpage", "Large", "large"}


def code(tex: str) -> str:
    out, i = [], 0
    while i < len(tex):
        if tex[i] == "\\":
            token = CONTROL.match(tex, i)
            if token.group(1) not in LITERAL:
                raise ValueError(f"unknown command in code: {token.group(0)} in {tex!r}")
            out.append(token.group(1))
            i = token.end()
        else:
            out.append(NBSP if tex[i] == "~" else tex[i])
            i += 1
    return "<code>" + html.escape("".join(out), quote=False) + "</code>"


TYPOGRAPHY = (("---", "\u2014"), ("--", "\u2013"), ("``", "\u201c"), ("''", "\u201d"),
              ("`", "\u2018"), ("'", "\u2019"), ("~", NBSP))


def inline(tex: str) -> str:
    """A run of TeX text as inline HTML."""
    out, i = [], 0
    while i < len(tex):
        c = tex[i]
        if c == "$":
            end = tex.index("$", i + 1)
            out.append(mathematics(tex[i + 1:end]))
            i = end + 1
        elif c == "\\":
            token = CONTROL.match(tex, i)
            name, i = token.group(1), token.end()
            while name.isalpha() and tex.startswith(" ", i):
                i += 1
            if name in ("codehl", "texttt"):
                argument_, i = group(tex, i)
                out.append(code(argument_))
            elif name in STYLES:
                argument_, i = group(tex, i)
                out.append(f"<{STYLES[name]}>{inline(argument_)}</{STYLES[name]}>")
            elif name == "label":
                _, i = group(tex, i)
            elif name == "ref":
                label, i = group(tex, i)
                if label.removeprefix("question.") not in NUMBERS:
                    raise ValueError(f"reference to {label}, which is not a question")
                out.append(str(NUMBERS[label.removeprefix("question.")]))
            elif name in DROPPED:
                pass
            elif name == "quad":
                out.append(EM_SPACE)
            elif name == "\\":
                if tex.startswith("[", i):
                    _, i = group(tex, i, "[", "]")
                while tex.startswith(" ", i):
                    i += 1
                out.append("<br>")
            elif name in LITERAL:
                out.append(html.escape(name, quote=False))
            else:
                raise ValueError(f"unknown command in text: \\{name}")
        elif c in "{}":
            i += 1
        elif c == "%":
            raise ValueError(f"a comment in {tex!r}")
        else:
            for source, target in TYPOGRAPHY:
                if tex.startswith(source, i):
                    out.append(target)
                    i += len(source)
                    break
            else:
                out.append(html.escape(c, quote=False))
                i += 1
    return "".join(out)


def pre(lines: list[tuple[int, str]], numbered: bool) -> str:
    width = max(len(str(n)) for n, _ in lines)
    rows = [f"{n:>{width}}  {line}".rstrip() if numbered else line for n, line in lines]
    return "<pre>" + html.escape("\n".join(rows), quote=False) + "</pre>"


def options(text: str) -> dict[str, str]:
    """The ``key=value`` options of a listing, split at the commas outside braces."""
    found, depth, start = {}, 0, 0
    for i, c in enumerate(text + ","):
        depth += (c == "{") - (c == "}")
        if c == "," and depth == 0:
            key, _, value = text[start:i].partition("=")
            value = value.strip()
            if value.startswith("{"):
                value, _ = group(value, 0)
            found[key.strip()] = value
            start = i + 1
    return found


def listing(tex: str) -> str:
    match = LISTING.fullmatch(tex)
    given = options(match.group(1) or "")
    lines = list(enumerate(match.group(2).rstrip("\n").split("\n"), start=1))
    caption = f"<p><strong>{inline(given['caption'])}</strong></p>" if "caption" in given else ""
    return caption + pre(lines, given.get("numbers") != "none")


def paragraphs(tex: str) -> list[str]:
    return [f"<p>{inline(' '.join(block.split()))}</p>"
            for block in re.split(r"\n[ \t]*\n", tex) if block.strip()]


def structure(tex: str) -> str:
    if tex.startswith(r"\begin{lstlisting}"):
        return listing(tex)
    if tex.startswith(r"\begin{center}"):
        body = tex.removeprefix(r"\begin{center}").removesuffix(r"\end{center}")
        return f"<p>{inline(' '.join(body.split()))}</p>"
    if tex.startswith(r"\commoncode"):
        file, block = re.fullmatch(r"\\commoncode\{(.*)\}\{(.*)\}", tex).groups()
        return pre(paper.blocks(paper.SESSION / file)[block], True)
    title, _ = group(tex, len(r"\subsection*"))
    return f"<h4>{inline(' '.join(title.split()))}</h4>"


def blocks(tex: str) -> str:
    """TeX as HTML: listings, centred lines, common code and headings break paragraphs."""
    out, start = [], 0
    for match in STRUCTURE.finditer(tex):
        out += paragraphs(tex[start:match.start()])
        out.append(structure(match.group(0)))
        start = match.end()
    out += paragraphs(tex[start:])
    return "\n".join(out)


# ---- the import file ---------------------------------------------------------------------

def text(parent: ET.Element, tag: str, value: str, html_format: bool = False) -> ET.Element:
    element = ET.SubElement(parent, tag, {"format": "html"} if html_format else {})
    ET.SubElement(element, "text").text = value
    return element


def field(parent: ET.Element, tag: str, value: str) -> None:
    ET.SubElement(parent, tag).text = value


def category(quiz: ET.Element, path: str) -> None:
    question = ET.SubElement(quiz, "question", type="category")
    text(question, "category", f"$course$/top/{path}")


def description(quiz: ET.Element) -> None:
    question = ET.SubElement(quiz, "question", type="description")
    text(question, "name", f"Q00 {CATEGORIES['common']}")
    tex = "\n\n".join((paper.PAPER / f"{name}.tex").read_text()
                      for name in ("conventions", "common"))
    text(question, "questiontext", blocks(tex), True)
    field(question, "defaultgrade", "0")
    field(question, "penalty", "0")
    field(question, "idnumber", "commonPart")


def multichoice(quiz: ET.Element, q: paper.Question) -> None:
    question = ET.SubElement(quiz, "question", type="multichoice")
    text(question, "name", f"Q{q.number:02d} {q.label}")
    text(question, "questiontext", blocks(q.stem), True)
    field(question, "defaultgrade", str(q.weight))
    field(question, "penalty", "0")
    field(question, "idnumber", q.label)
    field(question, "single", "true")
    field(question, "shuffleanswers", "true")
    field(question, "answernumbering", "ABCD")
    field(question, "showstandardinstruction", "0")
    for k, choice in enumerate(q.choices):
        answer = ET.SubElement(question, "answer",
                               fraction="100" if k == q.right else "0", format="html")
        ET.SubElement(answer, "text").text = inline(" ".join(choice.split()))


def quiz(top: str) -> ET.Element:
    root = ET.Element("quiz")
    category(root, top)
    category(root, f"{top}/{CATEGORIES['common']}")
    description(root)
    for section in paper.SECTIONS:
        category(root, f"{top}/{CATEGORIES[section]}")
        for q in paper.questions():
            if q.section == section:
                multichoice(root, q)
    return root


def main(trial: bool) -> None:
    MOODLE.mkdir(exist_ok=True)
    tree = ET.ElementTree(quiz(f"{TOP} trial" if trial else TOP))
    ET.indent(tree)
    tree.write(MOODLE / ("questions_trial.xml" if trial else "questions.xml"),
               encoding="UTF-8", xml_declaration=True)
    (MOODLE / "quiz_description.html").write_text(
        blocks((paper.PAPER / "front_matter.tex").read_text()) + "\n")


if __name__ == "__main__":
    main("--trial" in sys.argv[1:])
