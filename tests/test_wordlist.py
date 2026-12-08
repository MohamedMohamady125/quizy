"""The nickname blacklist must catch disguised blocked words — numbers,
symbols and spaces must not get a player past the filter."""
from wapa.wordlist import is_blocked


def test_plain_blocked_word():
    assert is_blocked("shit")
    assert is_blocked("SHIT")
    assert is_blocked("TotallyShitNick")


def test_leet_digits_blocked():
    assert is_blocked("sh1t")
    assert is_blocked("5h1t")
    assert is_blocked("b1tch")


def test_symbols_blocked():
    assert is_blocked("a$$... sh!t")
    assert is_blocked("f.u.c.k")


def test_spaces_and_underscores_blocked():
    assert is_blocked("f u c k")
    assert is_blocked("s_h_i_t")


def test_clean_names_pass():
    assert not is_blocked("Ava")
    assert not is_blocked("Lope2026")
    assert not is_blocked("Math Wizard")
    assert not is_blocked("")
