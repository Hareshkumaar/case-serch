from datetime import date
from app.services.limitation import check_limitation


def test_limitation_within_180_days():
    res = check_limitation("2026-10-15", "Cheque dishonour", today=date(2026, 12, 5))
    assert res.days_passed == 51
    assert res.status == "within_limit"


def test_limitation_near_limit_over_one_year():
    res = check_limitation("2025-07-01", "Firing 324 PPC", today=date(2026, 12, 5))
    assert res.days_passed == 522
    assert res.status == "near_limit"


def test_limitation_expired_over_3_years():
    res = check_limitation("2020-01-01", "Contract breach", today=date(2026, 12, 5))
    assert res.status == "expired"


def test_limitation_missing_date():
    res = check_limitation("", "Cheque dishonour")
    assert res.status == "unknown"
    assert res.days_passed is None
