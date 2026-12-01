import datetime as dt

from crf_agent.textutil import fuzzy_equal, parse_amount, parse_date, similarity


def test_azeri_equivalence():
    assert fuzzy_equal("ESTIE MMC", "ƏSTİE MMC", 0.85)
    assert fuzzy_equal("ESTIE MMC", "ƏSTIE MMC", 0.85)
    assert similarity("ESTIE MMC", "ƏSTİE MMC") == 1.0


def test_fuzzy_rejects_different_contractor():
    assert not fuzzy_equal("ESTIE MMC", "TERMOSERVIS MMC", 0.85)


def test_parse_amount():
    assert parse_amount("1 560,00") == 1560.0
    assert parse_amount("1560.00") == 1560.0
    assert parse_amount(1560) == 1560.0
    assert parse_amount("21 450 AZN") == 21450.0
    assert parse_amount("nefer") is None
    assert parse_amount("") is None


def test_parse_date_formats():
    d, was_text = parse_date("30/12/2026")
    assert d == dt.datetime(2026, 12, 30) and was_text
    d, _ = parse_date("31.05.2027")
    assert d == dt.datetime(2027, 5, 31)
    d, _ = parse_date(dt.datetime(2026, 11, 20))
    assert d == dt.datetime(2026, 11, 20)
    d, was_text = parse_date("11/18/206")
    assert d is None and was_text          # typo date is flagged, not guessed
    d, _ = parse_date("")
    assert d is None
