# <imports>
from dataclasses import dataclass

import numpy as np

from common import (
    BUY, SELL, AggregateBook, Message, limit_order, market_order,
    withdrawal,
)
# </imports>


# <helpers>
@dataclass
class HawkesParams:
    baseline: np.ndarray
    excitation: np.ndarray
    decay: float
    dimension: int


class Uniforms:
    def __init__(self, values):
        self.values = list(values)

    def random(self, size=None):
        if size is None:
            return self.values.pop(0)
        return np.array([self.values.pop(0) for _ in range(size)])


def trades(book: AggregateBook, messages):
    times, sizes, values = [], [], []
    for message in messages:
        book.apply(message)
        times.append(message.time)
        sizes.append(book.last_traded_size)
        values.append(book.last_traded_value)
    return np.array(times), np.array(sizes), np.array(values)
# </helpers>


# <book>
TICK_SIZE = 0.01
B0_BIDS = {100: 4, 99: 6, 98: 5}
B0_ASKS = {102: 3, 103: 5, 105: 4}

STREAM = (
    limit_order(1.0, 2, 101, BUY),
    limit_order(2.0, 1, 101, SELL),
    limit_order(3.0, 5, 103, BUY),
    limit_order(4.0, 2, 102, SELL),
    withdrawal(5.0, 2, 99, BUY),
    market_order(6.0, 6, SELL),
    limit_order(7.0, 3, 103, BUY),
    limit_order(7.5, 2, 98, SELL),
    limit_order(12.0, 3, 101, SELL),
    market_order(13.0, 2, BUY),
)
# </book>


# <idealised>
UNIFORM_DEPTH = 3
IDEALISED_BIDS = {100: 2, 99: 3, 98: 3}
IDEALISED_ASKS = {101: 1, 102: 3, 103: 3}
# </idealised>


# <hawkes>
HAWKES_PARAM_0 = HawkesParams(
    baseline=np.array([0.4, 0.4]),
    excitation=np.array([[0.2, 1.0], [1.0, 0.2]]),
    decay=2.0,
    dimension=2,
)

HAWKES_PARAM_1 = HawkesParams(
    baseline=np.array([0.4, 0.4]),
    excitation=np.array([[1.0, 0.2], [0.2, 1.0]]),
    decay=2.0,
    dimension=2,
)

HAWKES_PARAM_2 = HawkesParams(
    baseline=np.array([0.4, 0.4]),
    excitation=np.array([[0.2, 4.0], [1.0, 0.2]]),
    decay=2.0,
    dimension=2,
)

HAWKES_PARAM_3 = HawkesParams(
    baseline=np.array([0.4, 0.4]),
    excitation=np.array([[0.2, 1.96], [1.0, 0.2]]),
    decay=2.0,
    dimension=2,
)

HAWKES_PARAM_4 = HawkesParams(
    baseline=np.array([0.0, 0.9]),
    excitation=np.array([[3.0, 0.0], [1.0, 0.5]]),
    decay=2.0,
    dimension=2,
)

HAWKES_PARAM_5 = HawkesParams(
    baseline=np.array([0.25, 0.75]),
    excitation=np.array([[0.5, 2.0], [0.5, 0.5]]),
    decay=2.0,
    dimension=2,
)

STATE = (3.5, 1.0)


UNIFORMS = (np.exp(-0.5), np.exp(-1.5), 0.55)
# </hawkes>
