"""Portfolio calculations: cost, current value and returns in USD and TRY."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from portfolio_tracker.inflation import inflation_factor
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
    # Cost in today's money. None when no inflation data was given.
    real_cost_try: Decimal | None = None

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

    @property
    def real_return_try(self) -> Decimal | None:
        """Return in TRY after inflation, i.e. the change in purchasing power."""
        if self.real_cost_try is None:
            return None
        return self.value_try / self.real_cost_try - 1


def summarize(
    transactions: Iterable[Transaction],
    current_prices_usd: Mapping[str, Decimal],
    current_usd_try: Decimal,
    monthly_inflation: Mapping[date, Decimal] | None = None,
) -> list[Holding]:
    """Group transactions by ticker and value each position at today's prices.

    With `monthly_inflation`, every purchase is also converted to today's money.
    This is done per purchase because older money has lost more of its value.
    """
    shares: dict[str, Decimal] = {}
    cost_usd: dict[str, Decimal] = {}
    cost_try: dict[str, Decimal] = {}
    real_cost_try: dict[str, Decimal] = {}

    for tx in transactions:
        shares[tx.ticker] = shares.get(tx.ticker, Decimal(0)) + tx.shares
        cost_usd[tx.ticker] = cost_usd.get(tx.ticker, Decimal(0)) + tx.cost_usd
        cost_try[tx.ticker] = cost_try.get(tx.ticker, Decimal(0)) + tx.cost_try
        if monthly_inflation is not None:
            real_cost = tx.cost_try * inflation_factor(monthly_inflation, tx.date)
            real_cost_try[tx.ticker] = real_cost_try.get(tx.ticker, Decimal(0)) + real_cost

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
                real_cost_try=real_cost_try.get(ticker),
            )
        )
    return holdings


def usd_cash_value(transactions: Iterable[Transaction], current_usd_try: Decimal) -> Decimal:
    """Value today in TRY if the money had been kept in US dollars instead.

    Every purchase is exchanged at the rate of its own day. Interest is not included.
    """
    dollars = sum((tx.cost_try / tx.usd_try for tx in transactions), Decimal(0))
    return dollars * current_usd_try


def asset_value(transactions: Iterable[Transaction], prices_try: Mapping[date, Decimal]) -> Decimal:
    """Value today in TRY if the money had bought another asset instead, e.g. gold.

    `prices_try` maps days to the price of one unit. A purchase on a day without a
    price (weekend, holiday) uses the last price before it. The latest price is
    used as the price of today.
    """
    days = sorted(prices_try)
    units = Decimal(0)
    for tx in transactions:
        position = bisect_right(days, tx.date)  # number of days up to the purchase
        if position == 0:
            raise ValueError(f"no price on or before {tx.date}")
        units += tx.cost_try / prices_try[days[position - 1]]
    return units * prices_try[days[-1]] if units else Decimal(0)


def total(holdings: Iterable[Holding]) -> Holding:
    """Combine all positions into one portfolio-level summary."""
    holdings = list(holdings)
    if not holdings:
        raise ValueError("portfolio is empty")

    # One unknown position makes the real total unknown too.
    real_costs = [h.real_cost_try for h in holdings if h.real_cost_try is not None]
    has_all_real_costs = len(real_costs) == len(holdings)

    return Holding(
        ticker="TOTAL",
        shares=sum((h.shares for h in holdings), Decimal(0)),
        cost_usd=sum((h.cost_usd for h in holdings), Decimal(0)),
        cost_try=sum((h.cost_try for h in holdings), Decimal(0)),
        value_usd=sum((h.value_usd for h in holdings), Decimal(0)),
        value_try=sum((h.value_try for h in holdings), Decimal(0)),
        real_cost_try=sum(real_costs, Decimal(0)) if has_all_real_costs else None,
    )
