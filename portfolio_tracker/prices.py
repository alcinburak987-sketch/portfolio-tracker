"""Fetching current prices and exchange rates from the internet."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

# Yahoo Finance symbol for the USD/TRY exchange rate.
USD_TRY_SYMBOL = "TRY=X"


class PriceFetchError(Exception):
    """Raised when a price cannot be fetched."""


@dataclass(frozen=True)
class Quote:
    """The latest known price of a symbol."""

    symbol: str
    price: Decimal
    as_of: date
    source: str


class PriceSource(Protocol):
    """Anything that can give us the latest price of a symbol.

    The rest of the program only depends on this small interface, so the real
    internet source can be swapped for a fake one in tests.
    """

    def latest(self, symbol: str) -> Quote: ...


class YahooFinanceSource:
    """Latest daily closing prices from Yahoo Finance (via the yfinance package)."""

    name = "Yahoo Finance"

    def latest(self, symbol: str) -> Quote:
        # Imported here so the rest of the program still works without yfinance.
        import yfinance as yf

        try:
            # A few days of history so weekends and holidays still return data.
            history = yf.Ticker(symbol).history(period="5d", auto_adjust=False)
        except Exception as e:  # yfinance raises many different error types
            raise PriceFetchError(f"could not fetch {symbol}: {e}") from e

        if history.empty or "Close" not in history:
            raise PriceFetchError(f"no price data found for {symbol!r}")

        close = history["Close"].iloc[-1]
        # yfinance gives a float. Going through a rounded string avoids
        # carrying binary float noise (640.3200073...) into Decimal.
        price = Decimal(f"{float(close):.4f}")
        if not price.is_finite() or price <= 0:
            raise PriceFetchError(f"invalid price for {symbol!r}: {close}")

        return Quote(symbol, price, history.index[-1].date(), self.name)


def fetch_quotes(symbols: Iterable[str], source: PriceSource) -> dict[str, Quote]:
    """Fetch the latest quote for every symbol, failing on the first error."""
    return {symbol: source.latest(symbol) for symbol in symbols}
