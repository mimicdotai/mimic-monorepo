"""How well a card is remembered, and when it should come back: the FSRS-6 memory model.

Each card has a *stability* (the days until the chance of recalling it falls to 90%) and a
*difficulty* (1 easy to 10 hard). Every answer updates both, taking into account how long it
really was since the card was last seen: recalling a card that was nearly forgotten strengthens
it more than recalling one seen yesterday. The next interval is the time until recall would
fall to the learner's target.

The formulas and default weights are those of the open-source FSRS project
(github.com/open-spaced-repetition, MIT licence), Ye et al., "A Stochastic Shortest Path
Algorithm for Optimizing Spaced Repetition Scheduling", KDD 2022.
"""

import math
from typing import Literal

Rating = Literal["again", "hard", "good", "easy"]

_GRADE = {"again": 1, "hard": 2, "good": 3, "easy": 4}

# The project's default weights, fitted on millions of reviews.
W = (
    0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
    1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542,
)  # fmt: skip
_DECAY = -W[20]
_FACTOR = 0.9 ** (1 / _DECAY) - 1

MIN_STABILITY = 0.001
MIN_DIFFICULTY, MAX_DIFFICULTY = 1.0, 10.0
DEFAULT_RETENTION = 0.9
MAX_INTERVAL_DAYS = 36500


def _clamp_difficulty(difficulty: float) -> float:
    return min(max(difficulty, MIN_DIFFICULTY), MAX_DIFFICULTY)


def _initial_difficulty(grade: int) -> float:
    return W[4] - math.e ** (W[5] * (grade - 1)) + 1


def initial(rating: Rating) -> tuple[float, float]:
    """(stability, difficulty) after a card's very first answer."""
    grade = _GRADE[rating]
    return max(W[grade - 1], MIN_STABILITY), _clamp_difficulty(_initial_difficulty(grade))


def retrievability(elapsed_days: float, stability: float) -> float:
    """The chance the card is recalled this many days after it was last seen."""
    return (1 + _FACTOR * max(0.0, elapsed_days) / stability) ** _DECAY


def interval_days(stability: float, retention: float = DEFAULT_RETENTION) -> int:
    """Whole days until recall falls to ``retention``: at least one."""
    days = (stability / _FACTOR) * (retention ** (1 / _DECAY) - 1)
    return min(max(round(days), 1), MAX_INTERVAL_DAYS)


def _next_difficulty(difficulty: float, grade: int) -> float:
    delta = -(W[6] * (grade - 3))
    moved = difficulty + (10.0 - difficulty) * delta / 9.0
    return _clamp_difficulty(W[7] * _initial_difficulty(4) + (1 - W[7]) * moved)


def _same_day_stability(stability: float, grade: int) -> float:
    increase = math.e ** (W[17] * (grade - 3 + W[18])) * stability ** -W[19]
    if grade >= 2:
        increase = max(increase, 1.0)
    return stability * increase


def _recalled_stability(difficulty: float, stability: float, recall: float, grade: int) -> float:
    hard_penalty = W[15] if grade == 2 else 1
    easy_bonus = W[16] if grade == 4 else 1
    return stability * (
        1
        + math.e ** W[8]
        * (11 - difficulty)
        * stability ** -W[9]
        * (math.e ** ((1 - recall) * W[10]) - 1)
        * hard_penalty
        * easy_bonus
    )


def _forgotten_stability(difficulty: float, stability: float, recall: float) -> float:
    long_term = W[11] * difficulty ** -W[12] * ((stability + 1) ** W[13] - 1) * math.e ** ((1 - recall) * W[14])
    return min(long_term, stability / math.e ** (W[17] * W[18]))


def after_answer(stability: float, difficulty: float, elapsed_days: int, rating: Rating) -> tuple[float, float]:
    """(stability, difficulty) after an answer given ``elapsed_days`` whole days after the
    card was last seen. An answer on the same day is a smaller, short-term update."""
    grade = _GRADE[rating]
    if elapsed_days < 1:
        new_stability = _same_day_stability(stability, grade)
    else:
        recall = retrievability(elapsed_days, stability)
        if grade == 1:
            new_stability = _forgotten_stability(difficulty, stability, recall)
        else:
            new_stability = _recalled_stability(difficulty, stability, recall, grade)
    return max(new_stability, MIN_STABILITY), _next_difficulty(difficulty, grade)


def from_old_schedule(interval: float, ease_factor: float) -> tuple[float, float]:
    """A starting point for a card scheduled before this model: its interval was chosen for
    about 90% recall, which is what stability means, and a low ease marks a hard card
    (ease 2.5 is the middle, 1.3 the hardest)."""
    difficulty = 5.0 + (2.5 - ease_factor) / 1.2 * 5.0
    return max(interval, 0.5), _clamp_difficulty(difficulty)
