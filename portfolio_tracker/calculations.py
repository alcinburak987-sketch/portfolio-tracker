"""Portfolio calculations: cost, current value and returns in USD and TRY."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from portfolio_tracker.transactions import Transaction


@dataclass(frozen=True)
class Holding:
    """Everything we know about one position (or the whole portfolio)."""

    ticker: str
    shares: Decimal
    cost_usd: Decimal
    cost_try: Decimal
    value_usd: Decimal
    value_try: Decimal

    @property
    def average_cost_usd(self) -> Decimal:
        """Average price paid per share."""
        return self.cost_usd / self.shares

    @property
    def profit_usd(self) -> Decimal:
        return self.value_usd - self.cost_usd

    @property
    def profit_try(self) -> Decimal:
        return self.value_try - self.cost_try

    @property
    def return_usd(self) -> Decimal:
        """Return as a fraction, e.g. 0.05 means +5%."""
        return self.value_usd / self.cost_usd - 1

    @property
    def return_try(self) -> Decimal:
        """Return in TRY. Includes the effect of the USD/TRY exchange rate."""
        return self.value_try / self.cost_try - 1


def summarize(
    transactions: Iterable[Transaction],
    current_prices_usd: Mapping[str, Decimal],
    current_usd_try: Decimal,
) -> list[Holding]:
    """Group transactions by ticker and value each position at today's prices."""
    shares: dict[str, Decimal] = {}
    cost_usd: dict[str, Decimal] = {}
    cost_try: dict[str, Decimal] = {}

    for tx in transactions:
        shares[tx.ticker] = shares.get(tx.ticker, Decimal(0)) + tx.shares
        cost_usd[tx.ticker] = cost_usd.get(tx.ticker, Decimal(0)) + tx.cost_usd
        cost_try[tx.ticker] = cost_try.get(tx.ticker, Decimal(0)) + tx.cost_try

    missing = sorted(t for t in shares if t not in current_prices_usd)
    if missing:
        raise ValueError(f"no current price given for: {', '.join(missing)}")

    holdings = []
    for ticker in sorted(shares):
        value_usd = shares[ticker] * current_prices_usd[ticker]
        holdings.append(
            Holding(
                ticker=ticker,
                shares=shares[ticker],
                cost_usd=cost_usd[ticker],
                cost_try=cost_try[ticker],
                value_usd=value_usd,
                value_try=value_usd * current_usd_try,
            )
        )
    return holdings


def total(holdings: Iterable[Holding]) -> Holding:
    """Combine all positions into one portfolio-level summary."""
    holdings = list(holdings)
    if not holdings:
        raise ValueError("portfolio is empty")
    return Holding(
        ticker="TOTAL",
        shares=sum((h.shares for h in holdings), Decimal(0)),
        cost_usd=sum((h.cost_usd for h in holdings), Decimal(0)),
        cost_try=sum((h.cost_try for h in holdings), Decimal(0)),
        value_usd=sum((h.value_usd for h in holdings), Decimal(0)),
        value_try=sum((h.value_try for h in holdings), Decimal(0)),
    )
