"""Scoring unit tests (spec §9). Expected values for a 20 s / 1000-point
question: 2 s -> 950, 4 s -> 900, 10 s -> 750, 20 s -> 500."""
from wapa.scoring import classic_points, order_points, compute_points


# --- classic / truefalse / type curve (20 s, 1000 pts) -------------------
def test_sub_half_second_full_points():
    assert classic_points(0.4, 20, 1000) == 1000          # anti-lag rule


def test_two_seconds():
    assert classic_points(2, 20, 1000) == 950


def test_four_seconds():
    assert classic_points(4, 20, 1000) == 900


def test_ten_seconds():
    assert classic_points(10, 20, 1000) == 750


def test_full_timer_is_fifty_percent_floor():
    assert classic_points(20, 20, 1000) == 500


def test_truefalse_five_seconds_ten_timer():
    # 10 s / 500-point question answered at 5 s -> 375 (scoring table, p.16)
    assert classic_points(5, 10, 500) == 375


# --- compute_points: correctness + over-timer gating ---------------------
def test_wrong_answer_is_zero():
    assert compute_points(correct=False, response_ms=2000, timer_s=20,
                          max_points=1000) == 0


def test_over_timer_correct_is_zero():
    # answered after the timer -> 0 even though the flag says correct
    assert compute_points(correct=True, response_ms=21000, timer_s=20,
                          max_points=1000) == 0


def test_compute_matches_curve():
    assert compute_points(correct=True, response_ms=2000, timer_s=20,
                          max_points=1000) == 950
    assert compute_points(correct=True, response_ms=400, timer_s=20,
                          max_points=1000) == 1000


# --- order type partial credit (spec §9 rule 4) --------------------------
def test_order_all_correct_gets_bonus():
    # instant-ish: 300*4*1.0 = 1200, +200 bonus = 1400
    assert order_points(0.0, 25, 4, 4) == 1400


def test_order_partial_three_of_four():
    # at t=0: speed_factor 1.0 -> 300*3 = 900, no bonus
    assert order_points(0.0, 25, 3, 4) == 900


def test_order_partial_with_speed_factor():
    # 25 s timer, answered at 25 s -> speed_factor 0.5; 2 placed -> 300*2*0.5 = 300
    assert order_points(25, 25, 2, 4) == 300


def test_order_capped_at_1400():
    assert order_points(0.0, 25, 10, 10) <= 1400


def test_order_over_timer_zero_via_compute():
    assert compute_points(correct=True, response_ms=26000, timer_s=25,
                          max_points=1200, qtype="order",
                          order_correct=4, order_total=4) == 0
