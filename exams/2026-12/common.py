# <imports>
from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import IntEnum
from typing import NewType

import numpy as np
# </imports>


# <messages>
BUY = 1
SELL = -1
MARKET_SELL_PRICE = 0
MARKET_BUY_PRICE = sys.maxsize
GridDepth = NewType("GridDepth", int)


def is_market_price(price: int) -> bool:
    return price == MARKET_SELL_PRICE or price == MARKET_BUY_PRICE


class MessageType(IntEnum):
    SUBMIT = 1
    WITHDRAW = 2


@dataclass(frozen=True, slots=True)
class Message:
    time: float
    size: int
    price: int
    direction: int
    kind: MessageType = MessageType.SUBMIT


def limit_order(time: float, size: int, price: int,
                direction: int) -> Message:
    return Message(time, size, price, direction, MessageType.SUBMIT)


def market_order(time: float, size: int, direction: int) -> Message:
    price = MARKET_BUY_PRICE if direction == BUY else MARKET_SELL_PRICE
    return Message(time, size, price, direction, MessageType.SUBMIT)


def withdrawal(time: float, size: int, price: int,
               direction: int) -> Message:
    return Message(time, size, price, direction, MessageType.WITHDRAW)
# </messages>


# <book>
class AggregateBook:
    def __init__(self):
        self.bids: dict[int, int] = {}
        self.asks: dict[int, int] = {}
        self.last_fill_count = 0
        self.last_traded_size = 0
        self.last_traded_value = 0

    def levels_map(self, direction: int) -> dict[int, int]:
        return self.bids if direction == BUY else self.asks

    def size_at(self, direction: int, price: int) -> int:
        return self.levels_map(direction).get(price, 0)

    def set_size(self, direction: int, price: int, size: int) -> None:
        levels = self.levels_map(direction)
        if size > 0:
            levels[price] = size
        else:
            levels.pop(price, None)

    def best_price(self, direction: int) -> int | None:
        levels = self.levels_map(direction)
        if not levels:
            return None
        return max(levels) if direction == BUY else min(levels)

    @property
    def best_bid_price(self) -> int | None:
        return self.best_price(BUY)

    @property
    def best_ask_price(self) -> int | None:
        return self.best_price(SELL)

    def bid_price(self, level: int) -> int | None:
        best = self.best_bid_price
        return None if best is None else best - (level - 1)

    def ask_price(self, level: int) -> int | None:
        best = self.best_ask_price
        return None if best is None else best + (level - 1)

    def bid_size(self, level: int) -> int:
        price = self.bid_price(level)
        if price is None or level <= 0:
            return 0
        return self.size_at(BUY, price)

    def ask_size(self, level: int) -> int:
        price = self.ask_price(level)
        if price is None or level <= 0:
            return 0
        return self.size_at(SELL, price)

    @property
    def best_bid_size(self) -> int:
        return self.bid_size(1)

    @property
    def best_ask_size(self) -> int:
        return self.ask_size(1)

    @property
    def spread(self) -> int | None:
        bid, ask = self.best_bid_price, self.best_ask_price
        return None if bid is None or ask is None else ask - bid

    @property
    def mid_price(self) -> float | None:
        bid, ask = self.best_bid_price, self.best_ask_price
        return None if bid is None or ask is None else (ask + bid) / 2

    def queue_imbalance(self, n: GridDepth) -> float:
        bid_total = sum(self.bid_size(i) for i in range(1, n + 1))
        ask_total = sum(self.ask_size(i) for i in range(1, n + 1))
        total = bid_total + ask_total
        if total == 0:
            return float("nan")
        return (bid_total - ask_total) / total

    @property
    def micro_price(self) -> float | None:
        spread, mid = self.spread, self.mid_price
        if spread is None or mid is None:
            return None
        return mid + spread * self.queue_imbalance(GridDepth(1)) / 2

    def apply(self, message: Message) -> None:
        if message.kind is MessageType.SUBMIT:
            return self.submit(message)
        return self.withdraw(message)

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
            traded_value += traded * best

        self.last_fill_count = fill_count
        self.last_traded_size = traded_size
        self.last_traded_value = traded_value

        rest_price = self.resting_price(limit_price, last_fill_price)
        if remaining > 0 and rest_price is not None:
            resting = self.size_at(direction, rest_price) + remaining
            self.set_size(direction, rest_price, resting)

    @staticmethod
    def resting_price(limit_price: int,
                      last_fill_price: int | None) -> int | None:
        if not is_market_price(limit_price):
            return limit_price
        return last_fill_price

    def withdraw(self, message: Message) -> None:
        self.last_fill_count = 0
        self.last_traded_size = 0
        self.last_traded_value = 0
        resting = self.size_at(message.direction, message.price)
        removed = min(message.size, resting)
        if removed == 0:
            return
        left = resting - removed
        self.set_size(message.direction, message.price, left)

    def copy(self) -> AggregateBook:
        clone = type(self)()
        for direction in (BUY, SELL):
            for price, size in self.levels_map(direction).items():
                clone.set_size(direction, price, size)
        return clone

    @classmethod
    def from_levels(cls, bids: dict[int, int],
                    asks: dict[int, int]) -> AggregateBook:
        book = cls()
        for direction, levels in ((BUY, bids), (SELL, asks)):
            for price, size in levels.items():
                book.set_size(direction, price, size)
        return book
# </book>


# <run>
def run(book: AggregateBook, messages: Iterable[Message]) -> Counter:
    tally: Counter = Counter()
    for message in messages:
        book.apply(message)
        tally["messages"] += 1
        tally["fills"] += book.last_fill_count
        tally["traded"] += book.last_traded_size
        if message.kind is MessageType.WITHDRAW:
            tally["withdrawals"] += 1
    return tally
# </run>


# <vwap>
def window_start(times: np.ndarray, window: float) -> np.ndarray:
    return np.searchsorted(times, times - window, side="right")


def rolling_sum(start: np.ndarray, values: np.ndarray) -> np.ndarray:
    cumulative = np.concatenate(([0.0], np.cumsum(values)))
    return cumulative[1:] - cumulative[start]


def _quotient(numerator: np.ndarray,
              denominator: np.ndarray) -> np.ndarray:
    return np.divide(
        numerator,
        denominator,
        out=np.full(len(denominator), np.nan),
        where=denominator > 0,
    )
# </vwap>


# <idealised>
UniformDepth = NewType("UniformDepth", int)


class EventType(IntEnum):
    MARKET_BUY = 0
    MARKET_SELL = 1
    LIMIT_BUY = 2
    LIMIT_SELL = 3
    WITHDRAW_BUY = 4
    WITHDRAW_SELL = 5

    @property
    def direction(self) -> int:
        return BUY if self % 2 == 0 else SELL


class AssumptionBreach(RuntimeError):
    pass


class IdealisedFlow:
    def __init__(self, hawkes: ExponentialHawkes,
                 uniform_depth: UniformDepth):
        self.hawkes = hawkes
        self.uniform_depth = uniform_depth

    def _place(self, book: AggregateBook, event: EventType,
               time: float) -> Message:
        direction = event.direction
        if event in (EventType.MARKET_BUY, EventType.MARKET_SELL):
            opposite = self._consumable_touch(book, -direction, time)
            return limit_order(time, 1, opposite, direction)
        if event in (EventType.WITHDRAW_BUY, EventType.WITHDRAW_SELL):
            own = self._consumable_touch(book, direction, time)
            return withdrawal(time, 1, own, direction)
        touch = book.best_price(direction)
        if book.size_at(direction, touch) < self.uniform_depth:
            return limit_order(time, 1, touch, direction)
        inside = touch + direction
        if inside == book.best_price(-direction):
            opposite = self._consumable_touch(book, -direction, time)
            return limit_order(time, 1, opposite, direction)
        return limit_order(time, 1, inside, direction)

    @staticmethod
    def _consumable_touch(book: AggregateBook, direction: int,
                          time: float) -> int:
        touch = book.best_price(direction)
        behind = book.size_at(direction, touch - direction)
        if book.size_at(direction, touch) == 1 and behind == 0:
            side = "bid" if direction == BUY else "ask"
            raise AssumptionBreach(f"at {time:.6f} s the {side} side "
                                   "would empty")
        return touch
# </idealised>


# <hawkes>
class _HawkesState:
    def __init__(self, params,
                 rng: np.random.Generator | int | None = None):
        self.params = params
        if isinstance(rng, np.random.Generator):
            self.rng = rng
        else:
            self.rng = np.random.default_rng(rng)
        self.time = 0.0
        self.decayed_counts = np.zeros(params.dimension)
        self._crossing: tuple[float, int] | None = None
        self._total_jump = params.excitation.sum(axis=0)
        self._baseline_total = float(params.baseline.sum())

    @classmethod
    def from_state(cls, params, state: np.ndarray,
                   rng: np.random.Generator | int | None = None):
        state = np.array(state, dtype=float)
        simulator = cls(params, rng)
        simulator.decayed_counts = state
        return simulator

    @property
    def intensities(self) -> np.ndarray:
        return (self.params.baseline
                + self.params.excitation @ self.decayed_counts)

    @property
    def total_intensity(self) -> float:
        return (self._baseline_total
                + float(self._total_jump @ self.decayed_counts))

    def _advance(self, elapsed: float) -> None:
        self.time += elapsed
        self.decayed_counts *= np.exp(-self.params.decay * elapsed)

    def _draw_type_and_jump(self) -> int:
        intensities = self.intensities
        cumulative = np.cumsum(intensities)
        threshold = self.rng.random() * cumulative[-1]
        event_type = min(int(np.searchsorted(cumulative, threshold)),
                         self.params.dimension - 1)
        self.decayed_counts[event_type] += 1.0
        return event_type

    def events(self, horizon: float) -> Iterator[tuple[float, int]]:
        while True:
            if self._crossing is not None:
                time, event_type = self._crossing
                self._crossing = None
            else:
                time, event_type = self.step()
            if time > horizon:
                self._crossing = (time, event_type)
                return
            yield time, event_type


class ExponentialHawkes(_HawkesState):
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
        self._advance(min(wait_baseline, wait_excited))
        return self.time, self._draw_type_and_jump()


class OgataThinningHawkes(_HawkesState):
    def step(self) -> tuple[float, int]:
        bound = self.total_intensity
        while True:
            self._advance(-np.log(self.rng.random()) / bound)
            accepted = self.total_intensity
            if self.rng.random() * bound <= accepted:
                return self.time, self._draw_type_and_jump()
            bound = accepted


def intensities_at_events(params, times: np.ndarray,
                          types: np.ndarray) -> np.ndarray:
    times = np.asarray(times, dtype=float)
    types = np.asarray(types, dtype=int)
    beta = params.decay
    decayed = np.zeros(params.dimension)
    previous_time = 0.0
    out = np.empty((times.size, params.dimension))
    for k, (time, event_type) in enumerate(zip(times, types)):
        decayed *= np.exp(-beta * (time - previous_time))
        out[k] = params.baseline + params.excitation @ decayed
        decayed[event_type] += 1.0
        previous_time = time
    return out


def compensators_at_events(params, times: np.ndarray,
                           types: np.ndarray) -> np.ndarray:
    times = np.asarray(times, dtype=float)
    types = np.asarray(types, dtype=int)
    d = params.dimension
    beta = params.decay
    decayed = np.zeros(d)
    counts = np.zeros(d)
    previous_time = 0.0
    out = np.empty((times.size, d))
    for k, (time, event_type) in enumerate(zip(times, types)):
        decayed *= np.exp(-beta * (time - previous_time))
        out[k] = (params.baseline * time
                  + params.excitation @ ((counts - decayed) / beta))
        decayed[event_type] += 1.0
        counts[event_type] += 1.0
        previous_time = time
    return out
# </hawkes>
