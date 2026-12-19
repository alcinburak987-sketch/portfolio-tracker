"""Runs the real dashboard script without a browser and without internet."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from portfolio_tracker.inflation import InflationError, TcmbInflationSource
from portfolio_tracker.prices import USD_TRY_SYMBOL, PriceFetchError, YahooFinanceSource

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


def test_shows_all_returns():
    app = run()

    shown = metrics(app)
    assert list(shown) == [
        "Value today", "Invested", "Return in USD", "Return in TRY", "Real return",
    ]
    assert "n/a" not in shown.values()
    assert not app.error and not app.warning


def test_missing_inflation_shows_warning_but_keeps_the_rest(monkeypatch):
    def offline(self):
        raise InflationError("offline")

    monkeypatch.setattr(TcmbInflationSource, "monthly_rates", offline)
    app = run()

    assert "offline" in app.warning[0].value
    assert metrics(app)["Real return"] == "n/a"
    assert metrics(app)["Return in TRY"] != "n/a"


def test_missing_prices_show_an_error(monkeypatch):
    def offline(self, symbol, start):
        raise PriceFetchError("offline")

    monkeypatch.setattr(YahooFinanceSource, "history", offline)
    app = run()

    assert "offline" in app.error[0].value
    assert not app.metric
