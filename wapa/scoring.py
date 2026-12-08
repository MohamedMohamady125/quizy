"""Scoring — implemented exactly as documented in the Sprint 1 report (spec §9).
Pure functions, no Flask. Do not "improve" the formula.

    points = round( (1 - ((response_time / timer) / 2)) * max_points )

Rules, in order:
  1. Wrong answer            -> 0, always.
  2. Correct, response < 0.5s -> full max_points (anti-lag rule).
  3. Otherwise the formula, with a hard floor of 50% of max_points.
  4. order type: 300 * correctly_placed * speed_factor, +200 if all correct.
     Maximum 1400.
"""
from __future__ import annotations

ANTI_LAG_S = 0.5


def speed_factor(response_s: float, timer_s: float) -> float:
    """1 - ((response_time / timer) / 2). 1.0 instant, 0.5 at the buzzer."""
    return 1.0 - ((response_s / timer_s) / 2.0)


def classic_points(response_s: float, timer_s: float, max_points: int) -> int:
    """Points for a CORRECT classic / truefalse / type answer."""
    if response_s < ANTI_LAG_S:
        return max_points
    raw = round(speed_factor(response_s, timer_s) * max_points)
    floor = round(max_points * 0.5)  # a correct answer never earns less than 50%
    return max(raw, floor)


def order_points(response_s: float, timer_s: float,
                 correct_placed: int, total: int) -> int:
    """Partial credit for the order type (spec §9 rule 4). Max 1400."""
    sf = speed_factor(response_s, timer_s)
    pts = round(300 * correct_placed * sf)
    if total > 0 and correct_placed == total:
        pts += 200  # flat perfect-order bonus
    return min(pts, 1400)


def compute_points(*, correct: bool, response_ms: int, timer_s: float,
                   max_points: int, qtype: str = "classic",
                   order_correct: int = 0, order_total: int = 4) -> int:
    """Top-level entry the game state machine calls once per answer.

    A late answer (response_ms past the timer) must arrive here already marked
    correct=False by the caller — the server owns the clock (spec §7).
    """
    response_s = response_ms / 1000.0

    if qtype == "order":
        if response_s > timer_s:
            return 0
        return order_points(response_s, timer_s, order_correct, order_total)

    if not correct:
        return 0
    if response_s > timer_s:
        return 0
    return classic_points(response_s, timer_s, max_points)
