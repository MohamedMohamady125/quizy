"""Type-answer matching tests (spec §9). Threshold is 0.85."""
from wapa.matching import normalise, is_match

ACCEPTED = ["sudo raspi-config", "raspi-config", "raspiconfig"]


def test_normalise_lowercases_and_collapses_whitespace():
    assert normalise("  Sudo   RASPI-config ") == "sudo raspi-config"


def test_exact_match_after_normalise():
    assert is_match("RASPI-CONFIG", ACCEPTED) is True


def test_close_typo_matches():
    # one missing char against "raspi-config" is well above 0.85
    assert is_match("raspi-confg", ACCEPTED) is True


def test_whitespace_variant_matches():
    assert is_match("sudo  raspi-config", ACCEPTED) is True


def test_clearly_wrong_answer_rejected():
    assert is_match("ifconfig", ACCEPTED) is False


def test_empty_rejected():
    assert is_match("   ", ACCEPTED) is False


def test_threshold_boundary():
    # identical strings are ratio 1.0
    assert is_match("raspiconfig", ["raspiconfig"]) is True
