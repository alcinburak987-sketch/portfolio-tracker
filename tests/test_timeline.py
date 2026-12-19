from datetime import date
from decimal import Decimal as D

import pandas as pd
import pytest

from portfolio_tracker.calculations import summarize
from portfolio_tracker.timeline import build_timeline
from portfolio_tracker.transactions import Transaction


def series(values):
    """{'2026-01-30': 100} -> a price history like the one from Yahoo Finance."""
    return pd.Series(
        [float(v) for v in values.values()], index=pd.to_datetime(list(values)), dtype=float
    )


# 31 January and 1 February 2026 are a weekend.
PRICES = {"VOO": series({"2026-01-30": 100, "2026-02-02": 110, "2026-02-03": 120})}
USD_TRY = series({"2026-01-30": 40, "2026-02-02": 40, "2026-02-03": 50})
RATES = {date(2026, 2, 1): D("10")}

FIRST = Transaction(date(2026, 1, 30), "VOO", D("1"), D("100"), D("40"))
SECOND = Transaction(date(2026, 2, 2), "VOO", D("2"), D("110"), D("40"))


def test_purchases_count_from_their_own_day():
    t = build_timeline([FIRST, SECOND], PRICES, USD_TRY)

    assert t.loc["2026-01-30", "invested"] == 4000
    assert t.loc["2026-02-02", "invested"] == 4000 + 8800
    assert t.loc["2026-02-02", "value"] == 3 * 110 * 40
    assert "real_cost" not in t


def test_weekend_uses_last_known_price():
    t = build_timeline([FIRST], PRICES, USD_TRY)

    assert len(t) == 5  # every calendar day from 30 January to 3 February
    assert t.loc["2026-02-01", "value"] == 100 * 40


def test_real_cost_grows_with_inflation():
    t = build_timeline([FIRST], PRICES, USD_TRY, RATES)

    assert t.loc["2026-01-31", "real_cost"] == 4000
    assert t.loc["2026-02-03", "real_cost"] == pytest.approx(4400)


def test_last_day_matches_the_exact_summary():
    purchases = [FIRST, SECOND]
    last = build_timeline(purchases, PRICES, USD_TRY, RATES).iloc[-1]
    [h] = summarize(purchases, {"VOO": D("120")}, D("50"), RATES)

    assert last["value"] == pytest.approx(float(h.value_try))
    assert last["invested"] == pytest.approx(float(h.cost_try))
    assert last["real_cost"] == pytest.approx(float(h.real_cost_try))
    assert last["return_try"] == pytest.approx(float(h.return_try))
    assert last["real_return_try"] == pytest.approx(float(h.real_return_try))


def test_missing_price_history_raises():
    late = {"VOO": series({"2026-02-03": 120})}
    with pytest.raises(ValueError, match="no price history for VOO on 2026-01-30"):
        build_timeline([FIRST], late, USD_TRY)
