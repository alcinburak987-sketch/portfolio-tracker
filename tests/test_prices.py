"""Tests for YahooFinanceSource. The yfinance package is replaced by a fake,
so these tests never touch the internet."""

import sys
import types
from datetime import date
from decimal import Decimal as D

import pandas as pd
import pytest

from portfolio_tracker.prices import PriceFetchError, YahooFinanceSource, gram_gold_prices


def install_fake_yfinance(monkeypatch, history=None, error=None):
    class FakeTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, **kwargs):
            if error:
                raise error
            return history

    fake = types.ModuleType("yfinance")
    fake.Ticker = FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake)


def test_uses_last_close_and_rounds_float_noise(monkeypatch):
    history = pd.DataFrame(
        {"Close": [630.0, 640.3200073242188]},
        index=pd.to_datetime(["2026-12-15", "2026-12-16"]),
    )
    install_fake_yfinance(monkeypatch, history=history)

    quote = YahooFinanceSource().latest("VOO")

    assert quote.price == D("640.3200")
    assert quote.as_of == date(2026, 12, 16)
    assert quote.source == "Yahoo Finance"


def test_empty_history_raises(monkeypatch):
    install_fake_yfinance(monkeypatch, history=pd.DataFrame())

    with pytest.raises(PriceFetchError, match="no price data"):
        YahooFinanceSource().latest("NOPE")


def test_network_error_is_wrapped(monkeypatch):
    install_fake_yfinance(monkeypatch, error=ConnectionError("offline"))

    with pytest.raises(PriceFetchError, match="could not fetch VOO: offline"):
        YahooFinanceSource().latest("VOO")


def test_gram_gold_price_is_converted_from_ounces_and_dollars():
    ounce_usd = pd.Series([3110.34768], index=pd.to_datetime(["2026-12-15"]))
    usd_try = pd.Series([50.0], index=pd.to_datetime(["2026-12-15"]))

    # An ounce is 31.1034768 grams: 100 USD per gram, at 50 TRY per dollar
    assert gram_gold_prices(ounce_usd, usd_try) == {date(2026, 12, 15): D("5000.0000")}


def test_gram_gold_uses_the_last_known_value_when_one_market_is_closed():
    ounce_usd = pd.Series([3110.34768], index=pd.to_datetime(["2026-12-15"]))
    usd_try = pd.Series([40.0, 50.0, 51.0], index=pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"]))

    # No gold price is known yet on the 14th, so that day is left out.
    assert gram_gold_prices(ounce_usd, usd_try) == {
        date(2026, 12, 15): D("5000.0000"),
        date(2026, 12, 16): D("5100.0000"),
    }
