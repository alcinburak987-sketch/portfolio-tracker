"""Fetching current prices and exchange rates from the internet."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import pandas as pd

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
        # A few days of history so weekends and holidays still return data.
        return self.last_quote(symbol, self._closes(symbol, period="5d"))

    def history(self, symbol: str, start: date) -> pd.Series:
        """Daily closing prices since `start`, indexed by day."""
        return self._closes(symbol, start=start.isoformat())

    def last_quote(self, symbol: str, closes: pd.Series) -> Quote:
        """Turn the last closing price of a history into a quote."""
        # yfinance gives a float. Going through a rounded string avoids
        # carrying binary float noise (640.3200073...) into Decimal.
        price = Decimal(f"{float(closes.iloc[-1]):.4f}")
        if not price.is_finite() or price <= 0:
            raise PriceFetchError(f"invalid price for {symbol!r}: {price}")
        return Quote(symbol, price, closes.index[-1].date(), self.name)

    def _closes(self, symbol: str, **period: str) -> pd.Series:
        # Imported here so the rest of the program still works without yfinance.
        import yfinance as yf

        try:
            history = yf.Ticker(symbol).history(auto_adjust=False, **period)
        except Exception as e:  # yfinance raises many different error types
            raise PriceFetchError(f"could not fetch {symbol}: {e}") from e

        if history.empty or "Close" not in history or history["Close"].isna().all():
            raise PriceFetchError(f"no price data found for {symbol!r}")

        closes = history["Close"].dropna()
        # Markets are in different time zones: keep only the local calendar day.
        closes.index = closes.index.tz_localize(None).normalize()
        return closes


def fetch_quotes(symbols: Iterable[str], source: PriceSource) -> dict[str, Quote]:
    """Fetch the latest quote for every symbol, failing on the first error."""
    return {symbol: source.latest(symbol) for symbol in symbols}
