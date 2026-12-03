"""Writes the verification notebooks of the paper of December 2026.

Every listing of a question is copied from the paper into a code cell of its own, as
plain code. A listing that prints runs under ``%%capture out``, so that what it prints is
held in ``out.stdout``. Each choice is then a boolean computed from that output, and
``verify`` asserts that exactly one choice holds. The last cell prints the key found, which
the test compares with the key of the paper.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from paper import PAPER, SECTIONS  # noqa: E402

QUESTION = re.compile(r"\\begin\{question\}\{\d\}\n\\label\{question\.(\w+)\}(.*?)"
                      r"\\end\{question\}", re.S)
LISTING = re.compile(r"\\begin\{lstlisting\}\[([^\n]*)\]\n(.*?)\\end\{lstlisting\}",
                     re.S)


def questions() -> list[tuple[str, list[str]]]:
    found = []
    for section in SECTIONS:
        text = (PAPER / f"{section}.tex").read_text()
        for label, body in QUESTION.findall(text):
            snippets = [code for options, code in LISTING.findall(body)
                        if "numbers=none" not in options]
            found.append((label, snippets))
    return found


SETUP = '''\
import json
import sys
from pathlib import Path

SESSION = Path.cwd().parent
sys.path.insert(0, str(SESSION))

from itertools import islice

import numpy as np
from scipy import stats

from common import *
from common import _quotient
from configurations import *

KEY = {}


def verify(number, choices):
    held = [letter for letter, holds in choices.items() if holds]
    assert list(choices) == ["A", "B", "C", "D", "E", "F"]
    assert len(held) == 1, (number, held)
    KEY[number] = held[0]
    print(number, held[0])


def printed(number, text, choices):
    verify(number, {letter: text.strip() == choice
                    for letter, choice in choices.items()})
'''

LETTERS = tuple("ABCDEF")


def printed(number: int, texts) -> str:
    lines = ["print(out.stdout)", f"printed({number}, out.stdout, {{"]
    for letter, text in zip(LETTERS, texts):
        lines.append(f"    {letter!r}: {text!r},")
    lines.append("})")
    return "\n".join(lines)


def then(*lines: str) -> str:
    return "\n".join(lines)


CHECKS = {
    "microPriceTowardsTheThinSide": printed(1, [
        "101.67 101.33 0.6", "101.33 101.33 5.5", "101.33 101.67 1.1",
        "101.67 101.67 1.1", "101.5 101.5 102.6", "101.33 101.67 0.6"]),
    "sizeIsNotVolume": printed(2, [
        "19 19", "5 5", "4 19", "5 6", "5 19", "5 21"]),
    "eligibleBidsWalkedFromTheLowest": printed(3, [
        then("12 98 5 99", "3 100 2 102", "12 98 5 99", "3 101 1 102"),
        then("12 98 5 99", "3 100 2 102", "12 98 5 99", "3 100 2 102"),
        then("12 98 5 99", "3 101 1 102", "12 98 5 99", "3 100 2 102"),
        then("12 98 5 99", "3 101 1 102", "12 98 5 99", "3 101 1 102"),
        then("12 98 5 99", "3 100 2 102", "raises RuntimeError"),
        then("12 98 5 99", "3 100 2 102", "12 98 5 102", "3 101 1 102")]),
    "fillsPricedAtTheIncomingOrder": printed(4, [
        then("-0.12 -0.2", "-0.12 -0.2"), then("-0.25 -0.25", "-0.25 -0.25"),
        then("-0.05 -0.15", "-0.25 -0.25"), then("0.12 0.2", "0.25 0.25"),
        then("-0.12 -0.12", "-0.25 -0.25"), then("-0.12 -0.2", "-0.25 -0.25")]),
    "priceTestWithoutTheDirection": printed(5, [
        "1", "4", "2", "3", "6", "never"]),
    "idealisedLimitBuyAtAFullTouch": printed(6, [
        "[100, 100, 101] 100 4 102 3", "[100, 100, 100] 100 5 101 1",
        "[100, 99, 99] 100 3 101 1", "[100, 101, 101] 101 1 102 3",
        "[100, 101, 102] 100 3 102 2", "raises AssumptionBreach"]),
    "vwapWindowAtATiedTimestamp": printed(7, [
        "101.0", "nan", "99.0", "101.06", "100.45", "45.91"]),
    "typeDrawnBeforeTheDecay": printed(10, [
        then("1 [1.75, 1.5]", "1 [1.75, 1.5]"),
        then("1 [1.75, 1.5]", "0 [2.75, 0.5]"),
        then("1 [1.75, 1.5]", "0 [4.5, 1.0]"),
        then("0 [2.75, 0.5]", "0 [2.25, 0.5]"),
        then("0 [3.917, 0.833]", "0 [3.75, 0.833]"),
        then("1 [1.75, 1.5]", "0 [2.25, 0.5]")]),
    "palmMeanOfTheTotalIntensity": printed(11, [
        "2.0 2.0 3.2", "2.0 2.6 3.8", "2.0 0.9 2.1", "2.0 2.9 4.1",
        "2.9 2.9 4.1", "2.0 4.1 5.3"]),
    "groundResidualsCannotSeeTheTypes": printed(12, [
        then("True True True", "True True True"),
        then("True True True", "True False False"),
        then("True True True", "False False False"),
        then("True True True", "False True True"),
        then("True True True", "True False True"),
        then("True True True", "True True False")]),
    "buysWithNeitherImmigrantsNorExciters": printed(14, [
        "[0.  1.2]", "[0.  0.9]", "[0.  1.1]", "[0.  1.8]",
        "does not end", "raises ValueError"]),
    "balanceOfBuysAndSellsAgainstImmigrants": printed(15, [
        "0.25", "0.52", "0.6", "0.32", "0.4", "1.5"]),
}

RUNS = {
    "spreadsRefoldedFromEmpty": '''\
from time import perf_counter


def stream(n, rng):
    book = AggregateBook.from_levels(B0_BIDS, B0_ASKS)
    messages = []
    for k in range(n):
        d = BUY if rng.random() < 0.5 else SELL
        touch = book.best_price(d)
        price = touch - d * int(rng.integers(0, 5))
        if rng.random() < 0.6 or book.size_at(d, price) == 0:
            message = limit_order(float(k), int(rng.integers(1, 4)), price, d)
        else:
            message = withdrawal(float(k), 1, price, d)
        book.apply(message)
        messages.append(message)
    return messages


def seconds(function, messages, repeats=3):
    best = np.inf
    for _ in range(repeats):
        start = perf_counter()
        function(messages)
        best = min(best, perf_counter() - start)
    return best


rng = np.random.default_rng(4)
ratios, equal, shifted = {}, True, True
for n in (250, 500, 1000):
    messages = stream(n, rng)
    a, b = spreads_i(messages), spreads_ii(messages)
    equal &= a == b
    shifted &= a[1:] == b[:-1] and a != b
    ratios[n] = seconds(spreads_i, messages) / seconds(spreads_ii, messages)
growth = [ratios[500] / ratios[250], ratios[1000] / ratios[500]]
equal, ratios, growth''',
    "thinningBoundAfterTheJump": '''\
print(out.stdout)
rate_i, rate_ii = map(float, out.stdout.split())
rate_i, rate_ii''',
    "lookalikeKernelsOneSupercritical": '''\
print(out.stdout)
first, second = map(int, out.stdout.split())
first, second''',
    "expectedStateAtTheEndOfTheLongPath": '''\
print(out.stdout)
z = np.array(json.loads(out.stdout))
h = 0.4
rng = np.random.default_rng(16)
ahead = []
for _ in range(20_000):
    continuation = ExponentialHawkes.from_state(params, z, rng)
    last, state = 0.0, z.copy()
    for time, _ in continuation.events(h):
        last, state = time, continuation.decayed_counts.copy()
    ahead.append(state * np.exp(-params.decay * (h - last)))
mean = np.mean(ahead, axis=0)
error = np.std(ahead, axis=0) / np.sqrt(len(ahead))
mean, error''',
}

STATEMENTS = {
    "spreadsRefoldedFromEmpty": '''\
faster = all(ratio < 1 for ratio in ratios.values())
verify(8, {
    "A": equal and all(g < 1.3 for g in growth),
    "B": equal and all(1.5 < g < 3.0 for g in growth),
    "C": equal and all(g > 3.0 for g in growth),
    "D": faster,
    "E": shifted,
    "F": not equal and not shifted,
})''',
    "thinningBoundAfterTheJump": '''\
total_rate, baseline, error = 2.0, 0.8, 0.03


def close(rate, value):
    return abs(rate - value) < 3 * error


def below(rate, value):
    return rate < value - 5 * error


verify(9, {
    "A": close(rate_i, total_rate) and below(rate_ii, total_rate)
         and rate_ii > baseline + 5 * error,
    "B": close(rate_i, total_rate) and close(rate_ii, total_rate),
    "C": below(rate_i, total_rate) and close(rate_ii, total_rate),
    "D": close(rate_i, total_rate) and rate_ii > total_rate + 5 * error,
    "E": below(rate_i, total_rate) and below(rate_ii, total_rate),
    "F": close(rate_i, total_rate) and close(rate_ii, baseline),
})''',
    "expectedStateAtTheEndOfTheLongPath": '''\
def near(*choice):
    return bool(np.all(np.abs(mean - choice) < 4 * error + 0.005))


verify(16, {
    "A": near(0.20, 0.06),
    "B": near(0.28, 0.42),
    "C": near(0.96, 0.57),
    "D": near(0.36, 0.30),
    "E": near(0.14, 0.02),
    "F": near(0.52, 0.53),
})''',
    "lookalikeKernelsOneSupercritical": '''\
cap = 100_000


def about(count, value):
    return abs(count - value) < 0.15 * value


verify(13, {
    "A": about(first, 1e4) and about(second, 1e4),
    "B": first == cap and second == cap,
    "C": about(first, 1e4) and about(second, 2.3e4),
    "D": False,
    "E": about(first, 1e4) and second == cap,
    "F": first == cap and about(second, 1e4),
})''',
}

NOTEBOOKS = {
    "01-the-book": (1, 8, "The book: questions 1 to 8 of the paper of December 2026."),
    "02-the-hawkes-process": (9, 16, "The Hawkes process: questions 9 to 16 of the "
                                     "paper of December 2026."),
}


def listing_cell(code: str) -> str:
    """A listing as a code cell: captured if it prints, plain if it only defines."""
    return f"%%capture out\n{code}" if "print(" in code else code


def notebook(first: int, last: int, title: str) -> nbformat.NotebookNode:
    cells = [nbformat.v4.new_markdown_cell(
        f"# {title}\n\n"
        "Each listing is copied from the paper. A listing that prints runs under "
        "`%%capture out`, and its output is printed again in the next cell. Every choice "
        "is a boolean, and `verify` asserts that exactly one holds. Choices are named by "
        "the letters they are printed with."),
        nbformat.v4.new_code_cell(SETUP)]
    for number, (label, snippets) in enumerate(questions(), start=1):
        if not first <= number <= last:
            continue
        cells.append(nbformat.v4.new_markdown_cell(
            f"## Question {number}: `{label}`"))
        cells += [nbformat.v4.new_code_cell(listing_cell(s)) for s in snippets]
        if label in RUNS:
            cells.append(nbformat.v4.new_code_cell(RUNS[label]))
        cells.append(nbformat.v4.new_code_cell(STATEMENTS.get(label) or CHECKS[label]))
    cells.append(nbformat.v4.new_code_cell("print(json.dumps(KEY))"))
    book = nbformat.v4.new_notebook(cells=cells)
    book.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3 (ipykernel)",
                                   "language": "python"}
    return book


def executed(book: nbformat.NotebookNode) -> nbformat.NotebookNode:
    NotebookClient(book, timeout=600, kernel_name="python3",
                   resources={"metadata": {"path": str(HERE)}}).execute()
    return book


def main() -> None:
    for name, (first, last, title) in NOTEBOOKS.items():
        nbformat.write(executed(notebook(first, last, title)),
                       HERE / f"{name}.ipynb")


if __name__ == "__main__":
    main()
