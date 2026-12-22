"""Runs the real dashboard script without a browser and without internet."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from portfolio_tracker.inflation import InflationError, TcmbInflationSource
from portfolio_tracker.prices import GOLD_SYMBOL, USD_TRY_SYMBOL, PriceFetchError, YahooFinanceSource
from portfolio_tracker.transactions import Transaction

DASHBOARD = Path(__file__).parent.parent / "dashboard.py"


def fake_history(self, symbol, start):
    days = pd.date_range(start, periods=400, freq="D")
    return pd.Series(50.0 if symbol == USD_TRY_SYMBOL else 700.0, index=days)


def fake_rates(self):
    months = pd.period_range("2005-01", "2030-12", freq="M")
    return {date(m.year, m.month, 1): D("1") for m in months}


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    st.cache_data.clear()
    monkeypatch.setattr(YahooFinanceSource, "history", fake_history)
    monkeypatch.setattr(TcmbInflationSource, "monthly_rates", fake_rates)


def run():
    app = AppTest.from_file(str(DASHBOARD), default_timeout=30).run()
    assert not app.exception
    return app


def metrics(app):
    return {m.label: m.value for m in app.metric}


def use_purchases(monkeypatch, *purchases):
    """Replace the CSV file with (ticker, shares, price_usd) purchases."""
    transactions = [
        Transaction(date(2026, 6, 2), ticker, D(shares), D(price), D("45"))
        for ticker, shares, price in purchases
    ]
    monkeypatch.setattr(
        "portfolio_tracker.transactions.load_transactions", lambda path: transactions
    )


def test_shows_all_returns():
    app = run()

    shown = metrics(app)
    assert list(shown) == [
        "Value today", "Invested", "Shares", "Average cost",
        "Return in USD", "Return in TRY", "Real return", "If kept in USD", "If kept in gold",
    ]
    assert "n/a" not in shown.values()
    assert not app.error and not app.warning


def test_shares_and_average_cost_of_one_fund(monkeypatch):
    use_purchases(monkeypatch, ("VOO", "1", "600"), ("VOO", "3", "700"))

    shown = metrics(run())
    assert shown["Shares"] == "4.0000"
    # (1 x 600 + 3 x 700) / 4 shares, not simply (600 + 700) / 2
    assert shown["Average cost"] == "$675.00"
    # 2,700 USD at the fake rate of 50 TRY
    assert shown["If kept in USD"] == "₺135,000"
    # The fake gold price never changes, so the 121,500 TRY paid keeps its value
    assert shown["If kept in gold"] == "₺121,500"


def test_shares_and_average_cost_are_hidden_for_different_funds(monkeypatch):
    use_purchases(monkeypatch, ("QQQ", "1", "500"), ("VOO", "1", "700"))

    shown = metrics(run())
    assert "Shares" not in shown
    assert "Average cost" not in shown
    assert "Value today" in shown


def test_missing_inflation_shows_warning_but_keeps_the_rest(monkeypatch):
    def offline(self):
        raise InflationError("offline")

    monkeypatch.setattr(TcmbInflationSource, "monthly_rates", offline)
    app = run()

    assert "offline" in app.warning[0].value
    assert metrics(app)["Real return"] == "n/a"
    assert metrics(app)["Return in TRY"] != "n/a"


def test_missing_gold_price_shows_warning_but_keeps_the_rest(monkeypatch):
    def no_gold(self, symbol, start):
        if symbol == GOLD_SYMBOL:
            raise PriceFetchError("no gold today")
        return fake_history(self, symbol, start)

    monkeypatch.setattr(YahooFinanceSource, "history", no_gold)
    app = run()

    assert "no gold today" in app.warning[0].value
    assert metrics(app)["If kept in gold"] == "n/a"
    assert "n/a" not in metrics(app)["If kept in USD"]


def test_missing_prices_show_an_error(monkeypatch):
    def offline(self, symbol, start):
        raise PriceFetchError("offline")

    monkeypatch.setattr(YahooFinanceSource, "history", offline)
    app = run()

    assert "offline" in app.error[0].value
    assert not app.metric
