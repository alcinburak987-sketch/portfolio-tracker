"""Runs the real dashboard script without a browser and without internet."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.dataframe_util import convert_arrow_bytes_to_pandas_df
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


def headline(app):
    """The large real return and the sentence below it."""
    return app.get("html")[0].proto.body


def comparison(app):
    """Name -> (value in TRY, change) of every bar in the comparison chart."""
    for chart in app.get("vega_lite_chart"):
        for dataset in chart.proto.datasets:
            data = convert_arrow_bytes_to_pandas_df(dataset.data.data)
            if "name" in data:
                return {r["name"]: (r["value"], round(r["change"], 4)) for _, r in data.iterrows()}
    return {}


def captions(app):
    return " ".join(c.value for c in app.caption)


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
        "Value today", "Invested", "Return in TRY", "Return in USD",
        "Shares", "Average cost", "Profit or loss",
    ]
    assert [tab.label for tab in app.tabs] == ["Return", "Value", "Purchases"]
    assert set(comparison(app)) == {"US dollars", "Your portfolio", "Gram gold"}
    assert "Example data" in captions(app)
    assert "n/a" not in shown.values()
    assert not app.error and not app.warning


@pytest.mark.parametrize(
    ("price", "number", "sentence"),
    [
        # Worth 35,000 TRY today: 700 USD at the fake rate of 50. Bought at 45 TRY per USD.
        ("700", "+11.11%", "Your money buys 11.1% more than when you invested it."),
        ("1000", "-22.22%", "Your money buys 22.2% less than when you invested it."),
        ("777.78", "+0.00%", "Your money buys about the same as when you invested it."),
    ],
)
def test_headline_explains_the_real_return(monkeypatch, price, number, sentence):
    no_inflation = {month: D("0") for month in fake_rates(None)}
    monkeypatch.setattr(TcmbInflationSource, "monthly_rates", lambda self: no_inflation)
    use_purchases(monkeypatch, ("VOO", "1", price))

    text = headline(run())
    assert number in text
    assert sentence in text


def test_comparison_is_sorted_and_shows_the_change(monkeypatch):
    use_purchases(monkeypatch, ("VOO", "1", "600"), ("VOO", "3", "700"))

    # 121,500 TRY was paid. The 2,700 USD are worth 135,000 TRY at the fake rate of 50,
    # the 4 shares 140,000 TRY, and the fake gold price never changes.
    assert list(comparison(run()).items()) == [
        ("Your portfolio", (140_000, 0.1523)),
        ("US dollars", (135_000, 0.1111)),
        ("Gram gold", (121_500, 0)),
    ]


def test_shares_and_average_cost_of_one_fund(monkeypatch):
    use_purchases(monkeypatch, ("VOO", "1", "600"), ("VOO", "3", "700"))

    shown = metrics(run())
    assert shown["Shares"] == "4.0000"
    # (1 x 600 + 3 x 700) / 4 shares, not simply (600 + 700) / 2
    assert shown["Average cost"] == "$675.00"
    assert shown["Profit or loss"] == "₺18,500"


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
    assert "n/a" in headline(app)
    assert metrics(app)["Return in TRY"] != "n/a"
    assert len(comparison(app)) == 3
    assert "dashed line" not in captions(app).lower()


def test_missing_gold_price_shows_warning_but_keeps_the_rest(monkeypatch):
    def no_gold(self, symbol, start):
        if symbol == GOLD_SYMBOL:
            raise PriceFetchError("no gold today")
        return fake_history(self, symbol, start)

    monkeypatch.setattr(YahooFinanceSource, "history", no_gold)
    app = run()

    assert "no gold today" in app.warning[0].value
    assert set(comparison(app)) == {"US dollars", "Your portfolio"}


def test_missing_prices_show_an_error(monkeypatch):
    def offline(self, symbol, start):
        raise PriceFetchError("offline")

    monkeypatch.setattr(YahooFinanceSource, "history", offline)
    app = run()

    assert "offline" in app.error[0].value
    assert not app.metric
