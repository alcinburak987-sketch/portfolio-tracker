"""Day-by-day history of the portfolio, used for charts."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal

import pandas as pd

from portfolio_tracker.inflation import inflation_factor
from portfolio_tracker.transactions import Transaction


def build_timeline(
    transactions: Sequence[Transaction],
    price_history: Mapping[str, pd.Series],
    usd_try_history: pd.Series,
    monthly_inflation: Mapping[date, Decimal] | None = None,
) -> pd.DataFrame:
    """Return one row per day, from the first purchase to the latest price.

    Amounts are in TRY: `value`, `invested` and `real_cost` (the invested money
    converted to the money of that day). Returns are fractions: `return_try` and
    `real_return_try`. The "real" columns only exist with inflation data.

    Charts do not need cent-level precision, so this uses fast pandas floats.
    The exact numbers shown as text come from `calculations.summarize`.
    """
    if not transactions:
        raise ValueError("there are no transactions")

    first_day = pd.Timestamp(min(tx.date for tx in transactions))
    last_day = max(s.index.max() for s in [usd_try_history, *price_history.values()])
    days = pd.date_range(first_day, max(first_day, last_day), freq="D")

    usd_try = _fill_days(usd_try_history, days, "USD/TRY")
    prices = {t: _fill_days(s, days, t) for t, s in price_history.items()}

    value = pd.Series(0.0, index=days)
    invested = pd.Series(0.0, index=days)
    real_cost = pd.Series(0.0, index=days)

    for tx in transactions:
        owned = days >= pd.Timestamp(tx.date)  # False before the purchase, True after
        value += owned * float(tx.shares) * prices[tx.ticker] * usd_try
        invested += owned * float(tx.cost_try)
        if monthly_inflation is not None:
            real_cost += owned * float(tx.cost_try) * _factors(monthly_inflation, tx.date, days)

    timeline = pd.DataFrame({"value": value, "invested": invested})
    timeline["return_try"] = value / invested - 1
    if monthly_inflation is not None:
        timeline["real_cost"] = real_cost
        timeline["real_return_try"] = value / real_cost - 1
    timeline.index.name = "date"
    return timeline


def _fill_days(history: pd.Series, days: pd.DatetimeIndex, name: str) -> pd.Series:
    """Give every calendar day a price: weekends and holidays use the last known one."""
    filled = history.reindex(history.index.union(days)).ffill().reindex(days)
    if filled.isna().any():
        raise ValueError(f"no price history for {name} on {days[0]:%Y-%m-%d}")
    return filled


def _factors(
    rates: Mapping[date, Decimal], since: date, days: pd.DatetimeIndex
) -> pd.Series:
    """Inflation factor from `since` until each day. It changes once a month."""
    months = days.to_period("M")
    by_month = {
        month: float(inflation_factor(rates, since, until=month.start_time.date()))
        for month in months.unique()
    }
    return pd.Series([by_month[m] for m in months], index=days)
