"""The right computation of each question and the misreadings behind its wrong choices.

Each function takes the module of configurations and returns a dictionary from the name of
a reading to the choice it yields, the right reading first under the key ``"right"``. A
choice is the text the snippet prints, or, for a question on a statistic of a long path, the
quantities a statement is made of. Everything is computed from the configurations, so that a
change of a number shows at once which choices coincide.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from scipy.linalg import expm

from common import (
    BUY, SELL, AggregateBook, EventType, ExponentialHawkes, IdealisedFlow,
    Message, MessageType, OgataThinningHawkes, UniformDepth, limit_order,
    market_order, run,
)


Q = SimpleNamespace(
    Q1_3_J=4, Q1_3_SIZE=5, Q1_3_TIME=4.5,
    Q2_4_K=4, Q2_4_PRICE=99, Q2_4_SIZES=(12, 3), Q2_4_TIME=4.5,
    Q2_5_SIZE=5, Q2_5_BUY=103, Q2_5_SELL=98, Q2_5_T_BUY=4.5,
    Q2_5_T_SELLS=(4.6, 6.5),
    Q3_6_WINDOW=2.0, Q3_6_AT=8.0,
    Q8_3_HORIZON=2500.0, Q8_3_CAP=100_000,
    Q8_5_SEED=5, Q8_5_HORIZON=2e4,
    Q10_1_HORIZON=0.4,
)


# The alternatives printed in the paper, as printed.

class VariantQ3(AggregateBook):
    def submit(self, message):
        remaining, d, p = message.size, message.direction, message.price
        side = self.levels_map(-d)
        eligible = [price for price in side if price * d <= p * d]
        for price in sorted(eligible):
            if remaining == 0:
                break
            traded = min(remaining, side[price])
            remaining -= traded
            self.set_size(-d, price, side[price] - traded)
        if remaining > 0:
            self.set_size(d, p, self.size_at(d, p) + remaining)


class VariantQ4(AggregateBook):
    def submit(self, message: Message) -> None:
        remaining = message.size
        direction = message.direction
        limit_price = message.price
        last_fill_price = None
        fill_count = traded_size = traded_value = 0

        while remaining > 0:
            best = self.best_price(-direction)
            if best is None or best * direction > limit_price * direction:
                break
            resting = self.size_at(-direction, best)
            traded = min(remaining, resting)
            remaining -= traded
            self.set_size(-direction, best, resting - traded)
            last_fill_price = best
            fill_count += 1
            traded_size += traded
            traded_value += traded * limit_price

        self.last_fill_count = fill_count
        self.last_traded_size = traded_size
        self.last_traded_value = traded_value

        rest_price = self.resting_price(limit_price, last_fill_price)
        if remaining > 0 and rest_price is not None:
            resting = self.size_at(direction, rest_price) + remaining
            self.set_size(direction, rest_price, resting)


class VariantQ5(AggregateBook):
    def submit(self, message: Message) -> None:
        remaining = message.size
        direction = message.direction
        limit_price = message.price
        last_fill_price = None
        fill_count = traded_size = traded_value = 0

        while remaining > 0:
            best = self.best_price(-direction)
            if best is None or best > limit_price:
                break
            resting = self.size_at(-direction, best)
            traded = min(remaining, resting)
            remaining -= traded
            self.set_size(-direction, best, resting - traded)
            last_fill_price = best
            fill_count += 1
            traded_size += traded
            traded_value += traded * best

        self.last_fill_count = fill_count
        self.last_traded_size = traded_size
        self.last_traded_value = traded_value

        rest_price = self.resting_price(limit_price, last_fill_price)
        if remaining > 0 and rest_price is not None:
            resting = self.size_at(direction, rest_price) + remaining
            self.set_size(direction, rest_price, resting)


class VariantQ9(OgataThinningHawkes):
    def __init__(self, params, rng=None):
        super().__init__(params, rng)
        self.bound = self.total_intensity

    def step(self):
        bound = self.bound
        while True:
            self._advance(-np.log(self.rng.random()) / bound)
            accepted = self.total_intensity
            if self.rng.random() * bound <= accepted:
                self.bound = accepted
                return self.time, self._draw_type_and_jump()
            bound = accepted


class VariantQ10(ExponentialHawkes):
    def step(self) -> tuple[float, int]:
        beta = self.params.decay
        excess = self.total_intensity - self._baseline_total
        u1, u2 = self.rng.random(2)
        wait_baseline = -np.log(u1) / self._baseline_total
        if excess <= 0.0:
            wait_excited = np.inf
        else:
            remaining = 1.0 + beta * np.log(u2) / excess
            if remaining > 0.0:
                wait_excited = -np.log(remaining) / beta
            else:
                wait_excited = np.inf
        event_type = self._draw_type_and_jump()
        self._advance(min(wait_baseline, wait_excited))
        return self.time, event_type


def book_after(cfg, k: int) -> AggregateBook:
    book = AggregateBook.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    run(book, cfg.STREAM[:k])
    return book


def fmt(value) -> str:
    return str(value)


def pair(*values) -> str:
    return " ".join(fmt(value) for value in values)


def alternatives(first: str, second: str) -> str:
    """A choice on alternatives (i) and (ii), as the paper words it."""
    if first == second:
        return f"(i) and (ii) print {first}"
    return f"(i) prints {first}; (ii) prints {second}"


def same(a: AggregateBook, b: AggregateBook) -> bool:
    return (a.bids, a.asks) == (b.bids, b.asks)


# --- 1.3 -------------------------------------------------------------------

def weighted_mid(book):
    bid, ask = book.best_bid_price, book.best_ask_price
    b, a = book.best_bid_size, book.best_ask_size
    return (bid * b + ask * a) / (b + a)


def q1_3(cfg):
    book, q = book_after(cfg, Q.Q1_3_J), Q.Q1_3_SIZE
    micro, weighted = round(book.micro_price, 2), round(weighted_mid(book), 2)
    mid, ask = book.mid_price, book.best_ask_price
    book.apply(market_order(Q.Q1_3_TIME, q, BUY))
    value = book.last_traded_value
    cost = round(value / q - mid, 2)
    against_the_ask = round(value / q - ask, 2)
    not_divided = round(value - q * mid, 2)
    per_share = round(value / q, 2)
    return {
        "right": pair(micro, weighted, cost),
        "swapped, against the ask": pair(weighted, micro, against_the_ask),
        "both micro-price, not divided by Q": pair(micro, micro, not_divided),
        "both size-weighted": pair(weighted, weighted, cost),
        "both mid, the price per share": pair(mid, mid, per_share),
        "against the ask": pair(micro, weighted, against_the_ask),
    }


# --- 1.6 -------------------------------------------------------------------

def q1_6(cfg):
    book = AggregateBook.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    drops = drops_at_the_old_price = moves = traded = 0
    market_sells = withdrawn = 0
    before, before_price = book.best_bid_size, book.best_bid_price
    for message in cfg.STREAM:
        book.apply(message)
        drops += max(before - book.best_bid_size, 0)
        drops_at_the_old_price += max(
            before - book.size_at(BUY, before_price), 0)
        moves += abs(before - book.best_bid_size)
        traded += book.last_traded_size
        if message.kind is MessageType.WITHDRAW:
            withdrawn += message.size
        elif message.direction == SELL and message.price == 0:
            market_sells += book.last_traded_size
        before, before_price = book.best_bid_size, book.best_bid_price
    return {
        "right": pair(drops, traded),
        "size is volume": pair(traded, traded),
        "volume is size": pair(drops, drops),
        "level kept at zero": pair(drops_at_the_old_price, traded),
        "only market sells traded": pair(drops, market_sells),
        "withdrawals traded": pair(drops, traded + withdrawn),
    }


# --- 2.4 -------------------------------------------------------------------

def rests_nothing(book, message):
    """The walk of ``VariantQ3`` read as dropping what it leaves unfilled."""
    held = book.size_at(message.direction, message.price)
    VariantQ3.submit(book, message)
    book.set_size(message.direction, message.price, held)


def q2_4(cfg):
    k, price, sizes = Q.Q2_4_K, Q.Q2_4_PRICE, Q.Q2_4_SIZES

    def lines(book_class, submit=None):
        out = []
        for q in sizes:
            book = book_class.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
            run(book, cfg.STREAM[:k])
            order = limit_order(Q.Q2_4_TIME, q, price, SELL)
            if submit is None:
                book.apply(order)
            else:
                submit(book, order)
            out.append(pair(q, book.best_bid_price, book.best_bid_size,
                            book.best_ask_price))
        return ", then ".join(out)

    folded = VariantQ3.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    run(folded, cfg.STREAM[:k])
    assert same(folded, book_after(cfg, k))
    package, variant = lines(AggregateBook), lines(VariantQ3)
    return {
        "right": alternatives(package, variant),
        "variant taken for the package": alternatives(package, package),
        "the two swapped": alternatives(variant, package),
        "package taken for the variant": alternatives(variant, variant),
        "dictionary changes size": (
            f"(i) prints {package}; (ii) raises RuntimeError: "
            "the dictionary changes size while it is iterated"),
        "remainder not rested": alternatives(
            package, lines(VariantQ3, rests_nothing)),
    }


# --- 2.5 -------------------------------------------------------------------

def round_trip(cfg, book_class, t_buy, t_sell, stream=None):
    """The change in cash of the round trip of question 2.5, its two orders
    merged by time into ``stream``."""
    stream = cfg.STREAM if stream is None else stream
    q = Q.Q2_5_SIZE
    buy = limit_order(t_buy, q, Q.Q2_5_BUY, BUY)
    sell = limit_order(t_sell, q, Q.Q2_5_SELL, SELL)
    book = book_class.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    value = 0
    for message in sorted(stream + (buy, sell), key=lambda m: m.time):
        book.apply(message)
        if message == buy or message == sell:
            assert book.last_traded_size == q
            value += message.direction * -book.last_traded_value
    return round(value * cfg.TICK_SIZE, 2)


def at_the_touch(cfg, t_buy, t_sell):
    """Each leg priced at the touch it meets, as if all of it filled there."""
    q = Q.Q2_5_SIZE
    times = [m.time for m in cfg.STREAM]
    ask = book_after(cfg, sum(t < t_buy for t in times)).best_ask_price
    book = AggregateBook.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    for message in sorted(cfg.STREAM + (limit_order(t_buy, q, Q.Q2_5_BUY, BUY),),
                          key=lambda m: m.time):
        if message.time > t_sell:
            break
        book.apply(message)
    return round(q * (book.best_bid_price - ask) * cfg.TICK_SIZE, 2)


def q2_5(cfg):
    t_buy, t_sells = Q.Q2_5_T_BUY, Q.Q2_5_T_SELLS

    def line(book_class, stream=None):
        return pair(*(round_trip(cfg, book_class, t_buy, t, stream)
                      for t in t_sells))

    package, variant = line(AggregateBook), line(VariantQ4)
    touch = pair(*(at_the_touch(cfg, t_buy, t) for t in t_sells))
    flipped = [pair(*(-float(x) for x in text.split()))
               for text in (package, variant)]
    without_6 = cfg.STREAM[:5] + cfg.STREAM[6:]
    return {
        "right": alternatives(package, variant),
        "variant changes nothing": alternatives(package, package),
        "package fills at the limit": alternatives(variant, variant),
        "legs at the touch": alternatives(touch, variant),
        "sign flipped": alternatives(*flipped),
        "message 6 missed": alternatives(line(AggregateBook, without_6),
                                         variant),
    }


# --- 2.6 -------------------------------------------------------------------

def q2_6(cfg):
    package = AggregateBook.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    variant = VariantQ5.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    right = None
    for k, message in enumerate(cfg.STREAM, start=1):
        package.apply(message)
        variant.apply(message)
        if not same(package, variant):
            right = k
            break
    stream = cfg.STREAM
    sells = [k for k, m in enumerate(stream, start=1)
             if m.direction == SELL and m.kind is MessageType.SUBMIT]
    market_sells = [k for k in sells if stream[k - 1].price == 0]
    walking = []
    book = AggregateBook.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    for k, message in enumerate(stream, start=1):
        book.apply(message)
        if book.last_fill_count > 1:
            walking.append(k)
    return {
        "right": fmt(right),
        "every order": "1",
        "the first sell": fmt(sells[0]),
        "the first order that walks": fmt(walking[0]),
        "the first market sell": fmt(market_sells[0]),
        "never": "never",
    }


# --- 2.11 ------------------------------------------------------------------

class Misplacing(IdealisedFlow):
    """``_place`` under one misreading, named by ``reading``."""

    def __init__(self, uniform_depth, reading):
        super().__init__(None, uniform_depth)
        self.reading = reading

    def _place(self, book, event, time):
        direction = event.direction
        touch = book.best_price(direction)
        full = book.size_at(direction, touch) >= self.uniform_depth
        if self.reading == "at most":
            full = book.size_at(direction, touch) > self.uniform_depth
        if self.reading == "always join" or not full:
            return limit_order(time, 1, touch, direction)
        if self.reading == "inside is behind":
            return limit_order(time, 1, touch - direction, direction)
        if self.reading == "always take":
            opposite = book.best_price(-direction)
            return limit_order(time, 1, opposite, direction)
        return super()._place(book, event, time)


def q2_11(cfg):
    def output(flow):
        book = AggregateBook.from_levels(cfg.IDEALISED_BIDS,
                                         cfg.IDEALISED_ASKS)
        prices = []
        for time in (1.0, 2.0, 3.0):
            message = flow._place(book, EventType.LIMIT_BUY, time)
            book.apply(message)
            prices.append(message.price)
        return pair(prices, book.best_bid_price, book.best_bid_size,
                    book.best_ask_price, book.best_ask_size)

    depth = UniformDepth(cfg.UNIFORM_DEPTH)
    return {
        "right": output(IdealisedFlow(None, depth)),
        "at most the depth": output(Misplacing(depth, "at most")),
        "always join": output(Misplacing(depth, "always join")),
        "inside is behind": output(Misplacing(depth, "inside is behind")),
        "always take": output(Misplacing(depth, "always take")),
        "breach at the second": "AssumptionBreach at the second event",
    }


# --- 3.6 -------------------------------------------------------------------

def stream_trades(cfg, book_class=AggregateBook):
    book = book_class.from_levels(cfg.B0_BIDS, cfg.B0_ASKS)
    return cfg.trades(book, cfg.STREAM)


def vwap_over(volume, value, first: int, last: int) -> str:
    """The VWAP of rows ``first`` to ``last``, printed as the snippet prints it."""
    traded = volume[first:last + 1].sum()
    if traded == 0:
        return "nan"
    return fmt(round(float(value[first:last + 1].sum() / traded), 2))


def q3_6(cfg):
    times, volume, value = stream_trades(cfg)
    w, at = Q.Q3_6_WINDOW, Q.Q3_6_AT
    row = int(np.searchsorted(times, at, side="right")) - 1
    after = int(np.searchsorted(times, at))
    start = np.searchsorted(times, times - w, side="right")
    _, _, fill_value = stream_trades(cfg, VariantQ4)
    return {
        "right": vwap_over(volume, value, start[row], row),
        "window measured from the time asked": vwap_over(
            volume, value, int(np.searchsorted(times, at - w, side="right")), row),
        "the first row after the time asked": vwap_over(
            volume, value, start[after], after),
        "own row only": vwap_over(volume, value, row, row),
        "whole prefix": vwap_over(volume, value, 0, row),
        "fills at the limit": vwap_over(volume, fill_value, start[row], row),
    }


# --- 4.7 -------------------------------------------------------------------

def q4_7(cfg):
    return {
        "right": "equal; (i) slower by a factor that doubles with n",
        "constant factor": "equal; (i) slower by a constant factor",
        "quadratic factor": "equal; (i) slower by a factor that quadruples",
        "run records nothing": "(i) faster",
        "off by one": "differ by one position",
        "from_levels aliases": "differ: each refold starts where the last ended",
    }


# --- The Hawkes process ----------------------------------------------------

def stationary(params) -> np.ndarray:
    branching = params.excitation / params.decay
    return np.linalg.solve(np.eye(params.dimension) - branching,
                           params.baseline)


def branching_ratio(params) -> float:
    return float(max(abs(np.linalg.eigvals(
        params.excitation / params.decay))))


def q6_1(cfg):
    params = cfg.HAWKES_PARAM_0
    return {
        "total rate": float(stationary(params).sum()),
        "baseline": float(params.baseline.sum()),
    }


def exact_step(params, state, uniforms, draw_first=False):
    beta = params.decay
    z = np.array(state, dtype=float)
    u1, u2, u3 = uniforms
    baseline_total = params.baseline.sum()
    excess = params.excitation.sum(axis=0) @ z
    wait_baseline = -np.log(u1) / baseline_total
    remaining = 1.0 + beta * np.log(u2) / excess
    wait_excited = -np.log(remaining) / beta if remaining > 0 else np.inf
    decay = np.exp(-beta * min(wait_baseline, wait_excited))

    def draw(z):
        intensities = params.baseline + params.excitation @ z
        cumulative = np.cumsum(intensities)
        return int(np.searchsorted(cumulative, u3 * cumulative[-1]))

    if draw_first:
        event_type = draw(z)
        z[event_type] += 1.0
        return event_type, z * decay
    z = z * decay
    event_type = draw(z)
    z[event_type] += 1.0
    return event_type, z


def step_line(event_type, z):
    return pair(event_type, np.round(z, 3).tolist())


def q6_5(cfg):
    params = cfg.HAWKES_PARAM_5
    z, u = cfg.STATE, cfg.UNIFORMS
    right = step_line(*exact_step(params, z, u))
    first = step_line(*exact_step(params, z, u, draw_first=True))
    first_type, _ = exact_step(params, z, u, draw_first=True)
    _, decayed = exact_step(params, z, u)
    decayed = decayed.copy()
    decayed[exact_step(params, z, u)[0]] -= 1.0
    jump_after = decayed.copy()
    jump_after[first_type] += 1.0
    undecayed = np.array(z, dtype=float)
    undecayed[first_type] += 1.0
    swapped = (u[1], u[0], u[2])
    return {
        "right": f"{right}, then {first}",
        "same draw": f"{right}, then {right}",
        "jump after the decay": f"{right}, then "
                                f"{step_line(first_type, jump_after)}",
        "no decay": f"{right}, then {step_line(first_type, undecayed)}",
        "package draws first too": f"{step_line(first_type, jump_after)}, "
                                   f"then {first}",
        "u1 and u2 swapped": (
            f"{step_line(*exact_step(params, z, swapped))}, then "
            f"{step_line(*exact_step(params, z, swapped, True))}"),
    }


def q7_1(cfg):
    params = cfg.HAWKES_PARAM_0
    jumps = params.excitation.sum(axis=0)
    assert np.allclose(jumps, jumps[0])
    c, beta = jumps[0], params.decay
    total = stationary(params).sum()
    rho = branching_ratio(params)
    variance = total / (2 * beta * (1 - rho))
    second_moment = c ** 2 * variance + total ** 2

    def line(before, shift=c):
        return pair(round(total, 1), round(before, 1),
                    round(before + shift, 1))

    palm = second_moment / total
    return {
        "right": line(palm),
        "time average": line(total),
        "jump omitted from the variance": line((variance + total ** 2)
                                               / total),
        "mean omitted": line(c ** 2 * variance / total),
        "rate read at the events": pair(round(palm, 1), round(palm, 1),
                                        round(palm + c, 1)),
        "after the jump": line(palm + c),
    }


def q7_6(cfg):
    lines = {
        "right": ("True True True", "True False False"),
        "kernels unseen": ("True True True", "True True True"),
        "ground sees the kernel": ("True True True", "False False False"),
        "ground alone rejects": ("True True True", "False True True"),
        "buys alone reject": ("True True True", "True False True"),
        "sells alone reject": ("True True True", "True True False"),
    }
    return {name: ", then ".join(pair) for name, pair in lines.items()}


def q8_3(cfg):
    lookalike = cfg.HAWKES_PARAM_3
    supercritical = cfg.HAWKES_PARAM_2
    horizon, cap = Q.Q8_3_HORIZON, Q.Q8_3_CAP
    return {
        "lookalike rate": float(stationary(lookalike).sum()),
        "lookalike branching ratio": branching_ratio(lookalike),
        "supercritical branching ratio": branching_ratio(supercritical),
        "lookalike column sums": (lookalike.excitation.sum(axis=0)
                                  / lookalike.decay).tolist(),
        "fixed point count": float(abs(stationary(supercritical).sum())
                                   * horizon),
        "lookalike count": float(stationary(lookalike).sum() * horizon),
        "cap": cap,
    }


def q8_4(cfg):
    params = cfg.HAWKES_PARAM_4
    mu = params.baseline[1]
    own = params.excitation[1, 1]
    beta = params.decay
    return {
        "right": round(mu / (1 - own / beta), 1),
        "immigrants": round(mu, 1),
        "first generation": round(mu * (1 + own / beta), 1),
        "decay omitted": round(mu / (1 - own), 1),
        "branching ratio": branching_ratio(params),
    }


def q8_5(cfg):
    params = cfg.HAWKES_PARAM_5
    rate = stationary(params)
    mu = params.baseline
    branching = params.excitation / params.decay
    first = mu + branching @ mu
    transposed = np.linalg.solve(np.eye(2) - branching.T, mu)
    return {
        "right": round(rate[0] / rate.sum(), 2),
        "immigrants": round(mu[0] / mu.sum(), 2),
        "first generation": round(first[0] / first.sum(), 2),
        "transposed kernel": round(transposed[0] / transposed.sum(), 2),
        "sells": round(rate[1] / rate.sum(), 2),
        "ratio": round(rate[0] / rate[1], 2),
    }


def q10_1(cfg):
    params = cfg.HAWKES_PARAM_5
    simulator = ExponentialHawkes(params, rng=Q.Q8_5_SEED)
    last, z = 0.0, np.zeros(params.dimension)
    for time, _ in simulator.events(Q.Q8_5_HORIZON):
        last, z = time, simulator.decayed_counts.copy()
    z = np.round(z * np.exp(-params.decay * (Q.Q8_5_HORIZON - last)), 3)
    h, beta = Q.Q10_1_HORIZON, params.decay
    K = params.excitation - beta * np.eye(params.dimension)
    E = expm(K * h)
    m = stationary(params) / beta
    m_transposed = np.linalg.solve(-K.T, params.baseline)

    def vector(x):
        return "$({:.2f}, {:.2f})$".format(*x)

    return {
        "right": vector(m + E @ (z - m)),
        "mean omitted": vector(E @ z),
        "kernel transposed": vector(m_transposed + expm(K.T * h) @ (z - m_transposed)),
        "relaxation at the decay": vector(m + np.exp(-beta * h) * (z - m)),
        "no event ahead": vector(np.exp(-beta * h) * z),
        "stationary intensity for the mean": vector(
            beta * m + E @ (z - beta * m)),
    }


QUESTIONS = {
    "1.3": q1_3, "1.6": q1_6, "2.4": q2_4, "2.5": q2_5, "2.6": q2_6,
    "2.11": q2_11, "3.6": q3_6, "4.7": q4_7,
    "6.1": q6_1, "6.5": q6_5, "7.1": q7_1, "7.6": q7_6, "8.3": q8_3,
    "8.4": q8_4, "8.5": q8_5, "10.1": q10_1,
}
