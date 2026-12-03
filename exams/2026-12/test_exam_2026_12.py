"""The exam of December 2026 held together: the common code against the package, the
printed blocks, the paper against its notebooks and its worked solutions.

Run from the root of the repository with ``python -m pytest exams/``.
"""

import io
import re
import sys
import tokenize
from itertools import islice
from pathlib import Path

import numpy as np
import pytest

SESSION = Path(__file__).resolve().parent
ROOT = SESSION.parents[1]
sys.path[:0] = [str(SESSION), str(ROOT)]

import common  # noqa: E402
import paper  # noqa: E402
import configurations as cfg  # noqa: E402
from unito26.lob import hawkes as package_hawkes  # noqa: E402
from unito26.lob import messages as package_messages  # noqa: E402
from unito26.lob.idealised import IdealisedFlow as PackageFlow  # noqa: E402
from unito26.lob.orderbook import AggregateBook as PackageBook  # noqa: E402
from unito26.lob.session import MarketSession  # noqa: E402
from unito26.lob.simulate import EventType as PackageEventType  # noqa: E402
from unito26.lob.statistics import SessionStatistics  # noqa: E402

WIDTH = 75


# ---- the book ---------------------------------------------------------------------------

def translated(message: common.Message) -> package_messages.Message:
    """The same message, built by the package's constructors."""
    if message.kind is common.MessageType.WITHDRAW:
        return package_messages.withdrawal(
            message.time, message.size, message.price, message.direction
        )
    if common.is_market_price(message.price):
        return package_messages.market_order(message.time, message.size, message.direction)
    return package_messages.limit_order(
        message.time, message.size, message.price, message.direction
    )


def random_stream(seed: int, length: int) -> list[common.Message]:
    rng = np.random.default_rng(seed)
    stream, time = [], 0.0
    for _ in range(length):
        time += float(rng.integers(0, 3))
        direction = int(rng.choice((common.BUY, common.SELL)))
        size = int(rng.integers(1, 8))
        price = int(rng.integers(95, 108))
        kind = rng.integers(0, 4)
        if kind == 0:
            stream.append(common.market_order(time, size, direction))
        elif kind == 1:
            stream.append(common.withdrawal(time, size, price, direction))
        else:
            stream.append(common.limit_order(time, size, price, direction))
    return stream


def state(book) -> tuple:
    return (
        dict(book.bids), dict(book.asks),
        book.last_fill_count, book.last_traded_size, book.last_traded_value,
        book.best_bid_price, book.best_ask_price,
        book.best_bid_size, book.best_ask_size,
        book.spread, book.mid_price, book.micro_price,
        tuple(book.queue_imbalance(common.GridDepth(n)) for n in (1, 2, 3)),
    )


def same(left: tuple, right: tuple) -> bool:
    return all(
        a == b or (isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b))
        or (isinstance(a, tuple) and np.allclose(a, b, equal_nan=True))
        for a, b in zip(left, right, strict=True)
    )


STREAMS = {"the stream": (dict(cfg.B0_BIDS), dict(cfg.B0_ASKS), list(cfg.STREAM))} | {
    f"random {seed}": (dict(cfg.B0_BIDS), dict(cfg.B0_ASKS), random_stream(seed, 200))
    for seed in range(20)
}


@pytest.mark.parametrize("name", list(STREAMS))
def test_the_common_book_folds_as_the_package(name):
    bids, asks, stream = STREAMS[name]
    ours = common.AggregateBook.from_levels(dict(bids), dict(asks))
    theirs = PackageBook.from_levels(dict(bids), dict(asks))
    assert same(state(ours), state(theirs))
    for message in stream:
        ours.apply(message)
        theirs.apply(translated(message), record=False)
        assert same(state(ours), state(theirs)), message
        clone = ours.copy()
        assert clone is not ours and same(state(clone)[:2], state(ours)[:2])


def test_the_common_run_counts_as_the_package():
    from unito26.lob.session import run as package_run
    stream = random_stream(0, 300)
    ours = common.run(common.AggregateBook.from_levels(dict(cfg.B0_BIDS), dict(cfg.B0_ASKS)),
                      stream)
    theirs = package_run(PackageBook.from_levels(dict(cfg.B0_BIDS), dict(cfg.B0_ASKS)),
                         [translated(m) for m in stream])
    assert ours == theirs


@pytest.mark.parametrize("name", list(STREAMS))
def test_trades_and_vwap_agree_with_the_session(name):
    bids, asks, stream = STREAMS[name]
    times, sizes, values = cfg.trades(common.AggregateBook.from_levels(dict(bids), dict(asks)),
                                      stream)
    session = MarketSession.from_occupied_levels(
        PackageBook.from_levels(dict(bids), dict(asks)),
        [translated(m) for m in stream],
        package_messages.ReportedDepth(3),
        SessionStatistics((package_messages.GridDepth(1),), (), (1,)),
        package_messages.PriceUnit(1),
        True,
    )
    assert np.array_equal(sizes, session.trades["Volume"].to_numpy())
    assert np.array_equal(values, session.trades["TradedValue"].to_numpy())
    for window in (1, 2, 3, 5):
        start = common.window_start(times, window)
        vwap = common._quotient(common.rolling_sum(start, values),
                                common.rolling_sum(start, sizes))
        assert np.allclose(vwap, session.vwap(window).to_numpy(), equal_nan=True)


def idealised_books(seed: int, count: int):
    """Books within the assumption at uniform depth 3, touches of every size."""
    rng = np.random.default_rng(seed)
    depth = cfg.UNIFORM_DEPTH
    for _ in range(count):
        bid = int(rng.integers(95, 100))
        ask = bid + int(rng.integers(1, 4))
        levels = int(rng.integers(1, 4))
        bids = {bid: int(rng.integers(1, depth + 1))} | {bid - k: depth for k in range(1, levels)}
        asks = {ask: int(rng.integers(1, depth + 1))} | {ask + k: depth for k in range(1, levels)}
        yield bids, asks


def placed(flow, book, event, time):
    try:
        message = flow._place(book, event, time)
    except Exception as error:
        return type(error).__name__, str(error)
    return message.time, message.size, message.price, message.direction, int(message.kind)


def test_the_common_flow_places_as_the_package():
    six = package_hawkes.HawkesParams(np.ones(6), np.zeros((6, 6)), 1.0)
    theirs = PackageFlow(package_hawkes.ExponentialHawkes(six, 0), cfg.UNIFORM_DEPTH)
    ours = common.IdealisedFlow(None, common.UniformDepth(cfg.UNIFORM_DEPTH))
    books = [(dict(cfg.IDEALISED_BIDS), dict(cfg.IDEALISED_ASKS))]
    books += list(idealised_books(0, 300))
    for bids, asks in books:
        for event in common.EventType:
            our_book = common.AggregateBook.from_levels(dict(bids), dict(asks))
            their_book = PackageBook.from_levels(dict(bids), dict(asks))
            assert placed(ours, our_book, event, 1.5) == placed(
                theirs, their_book, PackageEventType(int(event)), 1.5
            )


def test_the_idealised_configuration_is_within_the_assumption():
    six = package_hawkes.HawkesParams(np.ones(6), np.zeros((6, 6)), 1.0)
    flow = PackageFlow(package_hawkes.ExponentialHawkes(six, 0), cfg.UNIFORM_DEPTH)
    flow._check(PackageBook.from_levels(dict(cfg.IDEALISED_BIDS), dict(cfg.IDEALISED_ASKS)))


# ---- the Hawkes process -----------------------------------------------------------------

def random_specifications(seed: int, count: int):
    rng = np.random.default_rng(seed)
    for _ in range(count):
        d = int(rng.integers(1, 4))
        yield cfg.HawkesParams(rng.uniform(0.1, 1.0, d), rng.uniform(0.0, 1.0, (d, d)),
                               float(rng.uniform(1.0, 4.0)), d)


GIVEN = {f"HAWKES_PARAM_{k}": getattr(cfg, f"HAWKES_PARAM_{k}") for k in range(6)}
SPECIFICATIONS = GIVEN | {f"random {k}": s for k, s in enumerate(random_specifications(1, 10))}
SIMULATORS = (
    (common.ExponentialHawkes, package_hawkes.ExponentialHawkes),
    (common.OgataThinningHawkes, package_hawkes.OgataThinningHawkes),
)


def horizon_for(params) -> float:
    """Long enough for a few hundred events, short enough on a supercritical kernel."""
    return 50.0 / params.baseline.sum() if np.all(params.baseline > 0) else 20.0


@pytest.mark.parametrize("name", list(SPECIFICATIONS))
@pytest.mark.parametrize("pair", SIMULATORS, ids=lambda pair: pair[0].__name__)
def test_the_common_simulators_run_as_the_package(name, pair):
    ours_class, theirs_class = pair
    params = SPECIFICATIONS[name]
    start = np.full(params.dimension, 0.5)
    ours = ours_class.from_state(params, start, 3)
    theirs = theirs_class.from_state(params, start, 3)
    horizon = horizon_for(params)
    our_events = list(islice(ours.events(horizon), 400))
    their_events = list(islice(theirs.events(horizon), 400))
    assert our_events == their_events
    assert np.array_equal(ours.decayed_counts, theirs.decayed_counts)
    second = list(islice(ours.events(2 * horizon), 50))
    assert second == list(islice(theirs.events(2 * horizon), 50))

    if our_events:
        times, types = map(np.array, zip(*our_events))
        for ours_function, theirs_function in (
            (common.intensities_at_events, package_hawkes.intensities_at_events),
            (common.compensators_at_events, package_hawkes.compensators_at_events),
        ):
            assert np.array_equal(ours_function(params, times, types),
                                  theirs_function(params, times, types))


@pytest.mark.parametrize("name", list(GIVEN))
@pytest.mark.parametrize("pair", SIMULATORS, ids=lambda pair: pair[0].__name__)
def test_one_step_on_the_given_uniforms_is_the_package_step(name, pair):
    ours_class, theirs_class = pair
    params = GIVEN[name]
    uniforms = np.random.default_rng(5).uniform(size=60)
    ours = ours_class.from_state(params, cfg.STATE[:params.dimension])
    theirs = theirs_class.from_state(params, cfg.STATE[:params.dimension])
    ours.rng, theirs.rng = cfg.Uniforms(uniforms), cfg.Uniforms(uniforms)
    assert ours.step() == theirs.step()
    assert np.array_equal(ours.decayed_counts, theirs.decayed_counts)


# ---- the printed blocks -----------------------------------------------------------------

PRINTED = {
    "common.py": ("imports", "messages", "book", "run", "vwap", "idealised", "hawkes"),
    "configurations.py": ("imports", "helpers", "book", "idealised", "hawkes"),
}


@pytest.mark.parametrize("file", list(PRINTED))
def test_the_printed_blocks_are_marked(file):
    assert tuple(paper.blocks(SESSION / file)) == PRINTED[file]


@pytest.mark.parametrize("file", list(PRINTED))
def test_printed_lines_fit_and_carry_no_comment(file):
    for name, lines in paper.blocks(SESSION / file).items():
        for number, line in lines:
            assert len(line) <= WIDTH, f"{file}:{number} is {len(line)} columns"
        source = "\n".join(line for _, line in lines) + "\n"
        comments = [
            token for token in tokenize.generate_tokens(io.StringIO(source).readline)
            if token.type == tokenize.COMMENT
        ]
        assert not comments, f"{file}, block {name}: {comments[0].string}"


def test_common_holds_nothing_outside_its_printed_blocks():
    """What runs is what is printed: outside the blocks, only blank lines."""
    printed = paper.blocks(SESSION / "common.py").values()
    inside = {number for lines in printed for number, _ in lines}
    for number, line in enumerate((SESSION / "common.py").read_text().splitlines(), start=1):
        assert number in inside or not line.strip() or paper.MARKER.match(line), (
            f"common.py:{number} runs and is not printed"
        )


# ---- the paper ----------------------------------------------------------------------------

import json  # noqa: E402

import nbformat  # noqa: E402

import misreadings  # noqa: E402

sys.path.insert(0, str(SESSION / "verification"))
import write_notebooks  # noqa: E402

PAPER = SESSION / "paper"
CHOICES = re.compile(r"\\begin\{choices\}\n(.*?)\\end\{choices\}", re.S)


def master_text() -> str:
    return "".join((PAPER / f"{name}.tex").read_text() for name in paper.SECTIONS)


def master_choices() -> list[list[str]]:
    return [[" ".join(item.split()) for item in paper.items(block)]
            for block in CHOICES.findall(master_text())]


def plain(text: str) -> str:
    text = re.sub(r"\\codehl\{(.*?)\}", r"\1", text)
    text = text.replace(r"\_", "_").replace("~~", "  ")
    return text.replace(r"\correctchoice", "").replace(r"\choice", "").strip()


def test_sixteen_questions_weighted_to_a_hundred():
    weights = [question.weight for question in paper.questions()]
    assert len(weights) == 16
    assert sum(weights) == 100
    assert sorted(weights) == [5] + [6] * 10 + [7] * 5


def test_the_master_key_is_balanced():
    counts = sorted(paper.master_key().count(g) for g in paper.LATIN)
    assert counts == [2, 2, 3, 3, 3, 3]


def test_six_distinct_choices_naming_no_other():
    for choices in master_choices():
        assert len(choices) == 6
        assert len({plain(c) for c in choices}) == 6
        for choice in choices:
            assert not re.search(r"\([A-F]\)|\\(alpha|beta|gamma|delta|epsilon|zeta)", choice)
            assert "Alternative" not in choice


def test_alternatives_are_captioned_in_roman_numerals():
    for caption in re.findall(r"caption=\{(Alternative[^}]*)\}", master_text()):
        assert re.fullmatch(r"Alternative \((i|ii|iii)\)", caption), caption


def test_each_alternative_class_is_named_after_its_question():
    """A class that alters one of the common code is ``VariantQ<N>``, defined in
    question N and used nowhere else."""
    bodies = re.findall(r"\\begin\{question\}\{\d\}\n(.*?)\\end\{question\}",
                        master_text(), re.S)
    for number, body in enumerate(bodies, start=1):
        defined = re.findall(r"^class (\w+)\(", body, re.M)
        assert all(name == f"VariantQ{number}" for name in defined), (number, defined)
        used = set(re.findall(r"\bVariant\w*", body))
        assert used <= {f"VariantQ{number}"}, (number, used)


def test_the_stream_is_strictly_increasing_in_time():
    times = [message.time for message in cfg.STREAM]
    assert all(a < b for a, b in zip(times, times[1:]))


LINES_NAMED = {
    140: "def micro_price(self) -> float | None:",
    158: "while remaining > 0:",
    160: "if best is None or best * direction > limit_price * direction:",
    169: "traded_value += traded * best",
    178: "self.set_size(direction, rest_price, resting)",
    231: "def window_start(times: np.ndarray, window: float) -> np.ndarray:",
    278: "def _place(self, book: AggregateBook, event: EventType,",
    382: "self._advance(min(wait_baseline, wait_excited))",
    383: "return self.time, self._draw_type_and_jump()",
    386: "class OgataThinningHawkes(_HawkesState):",
    388: "bound = self.total_intensity",
}


def test_every_line_named_holds_the_text_it_is_named_for():
    lines = (SESSION / "common.py").read_text().splitlines()
    names = re.findall(r"lines? \d+(?: (?:and|to) \d+)?", master_text())
    named = {int(n) for name in names for n in re.findall(r"\d+", name)}
    assert named == set(LINES_NAMED)
    for number, text in LINES_NAMED.items():
        assert lines[number - 1].strip() == text


def both_lines(text: str) -> str:
    first, _, second = text.partition(", then ")
    return f"{first} on both lines" if first == second else text


MISREAD = {"1.3": 1, "1.6": 2, "2.4": 3, "2.5": 4, "2.6": 5, "2.11": 6, "3.6": 7,
           "6.5": 10, "7.1": 11, "8.5": 15, "10.1": 16}


@pytest.mark.parametrize("question", MISREAD)
def test_each_misreading_is_a_printed_choice(question):
    choices = {plain(c).rstrip(".") for c in master_choices()[MISREAD[question] - 1]}
    readings = misreadings.QUESTIONS[question](cfg)
    printed = {both_lines(str(v)) for k, v in readings.items()
               if k not in ("dictionary changes size", "breach at the second")}
    assert printed <= choices
    assert str(readings["right"]) == plain(next(
        c for c in master_choices()[MISREAD[question] - 1] if c.startswith(r"\correct")
    )).rstrip(".")


@pytest.fixture(scope="module")
def notebooks():
    return {name: write_notebooks.executed(write_notebooks.notebook(*spec))
            for name, spec in write_notebooks.NOTEBOOKS.items()}


def test_every_snippet_occurs_in_its_notebook(notebooks):
    sources = "\n".join(cell.source for book in notebooks.values() for cell in book.cells)
    for _, snippets in write_notebooks.questions():
        for snippet in snippets:
            assert snippet in sources


def test_the_notebooks_find_the_master_key(notebooks):
    found = {}
    for book in notebooks.values():
        found |= json.loads(book.cells[-1].outputs[0]["text"])
    key = paper.master_key()
    assert found == {str(n): letter for n, letter in enumerate(key, start=1)}


ANSWER = re.compile(r"\*\*Answer: \(([A-F])\)\.\*\*")


def test_the_worked_solutions_answer_each_question_once_with_the_key():
    found = []
    for path in sorted((SESSION / "solutions").glob("*-worked-solutions.ipynb")):
        book = nbformat.read(path, as_version=4)
        for cell in book.cells:
            if cell.cell_type == "markdown":
                found += ANSWER.findall(cell.source)
    assert found == paper.master_key()


# ---- the import file ----------------------------------------------------------------------

import html  # noqa: E402

import moodle  # noqa: E402

QUIZ = moodle.quiz(moodle.TOP)
MULTICHOICE = QUIZ.findall("question[@type='multichoice']")
TEXTS = [q.find("questiontext/text").text for q in QUIZ.findall("question")
         if q.find("questiontext") is not None]
TEXTS += [a.find("text").text for q in MULTICHOICE for a in q.findall("answer")]


def rendered(text: str) -> str:
    """HTML as read: no tags, mathematics between dollars, a no-break space a space."""
    text = re.sub(r"[ \t\n]+", " ", re.sub(r"<[^>]+>", "", text)).strip()
    text = html.unescape(text).replace("\u00a0", " ")
    return text.replace(r"\(", "$").replace(r"\)", "$")


def test_the_import_file_mirrors_the_paper():
    assert len(MULTICHOICE) == 16
    for question, element in zip(paper.questions(), MULTICHOICE, strict=True):
        assert element.find("name/text").text == f"Q{question.number:02d} {question.label}"
        assert element.find("idnumber").text == question.label
        assert element.find("defaultgrade").text == str(question.weight)
        assert element.find("single").text == element.find("shuffleanswers").text == "true"
        answers = element.findall("answer")
        assert [rendered(a.find("text").text) for a in answers] == [
            plain(c) for c in master_choices()[question.number - 1]]
        fractions = [a.get("fraction") for a in answers]
        assert fractions[question.right] == "100"
        assert fractions.count("0") == 5


def test_the_description_numbers_the_common_code_as_its_files():
    description = QUIZ.find("question[@type='description']/questiontext/text").text
    listings = [html.unescape(block) for block in re.findall(r"<pre>(.*?)</pre>", description,
                                                             re.S)]
    numbered = [block for block in listings if re.match(r"\s*\d+  ", block)]
    calls = re.findall(r"\\commoncode\{(.+?)\}\{(.+?)\}", (PAPER / "common.tex").read_text())
    for (file, name), block in zip(calls, numbered, strict=True):
        rows = [re.fullmatch(r"\s*(\d+)(?:  (.*))?", row).groups() for row in block.split("\n")]
        assert [(int(n), line or "") for n, line in rows] == [
            (n, line.rstrip()) for n, line in paper.blocks(SESSION / file)[name]]


def test_no_tex_survives_outside_mathematics_and_listings():
    for text in TEXTS:
        assert not re.search(r"<p>(?:(?!</p>).)*<pre", text, re.S)
        outside = re.sub(r"\\\(.*?\\\)|<pre>.*?</pre>", "", text, flags=re.S)
        assert "\\" not in outside and "$" not in outside, outside
        for mathematics in re.findall(r"\\\((.*?)\\\)", text, re.S):
            assert set(re.findall(r"\\([A-Za-z]+)", mathematics)) <= moodle.MATHEMATICS


@pytest.mark.parametrize("tex", [r"\unknownCommand", r"$\unknownSymbol$",
                                 r"\codehl{\unknownCommand}", r"\ref{sec.theBook}"])
def test_the_converter_raises_on_what_it_does_not_know(tex):
    with pytest.raises(ValueError):
        moodle.inline(tex)
