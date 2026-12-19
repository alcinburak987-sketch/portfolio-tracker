"""Tests for YahooFinanceSource. The yfinance package is replaced by a fake,
so these tests never touch the internet."""

import sys
import types
from datetime import date
from decimal import Decimal as D

import pandas as pd
import pytest

from portfolio_tracker.prices import PriceFetchError, YahooFinanceSource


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
