"""Command-line entry point.

    python -m portfolio_tracker data/transactions.csv                      # fetch prices online
    python -m portfolio_tracker data/transactions.csv --price VOO=640 --usdtry 43.1   # manual
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

from portfolio_tracker.calculations import Holding, summarize, total
from portfolio_tracker.inflation import InflationError, InflationSource, TcmbInflationSource
from portfolio_tracker.prices import (
    USD_TRY_SYMBOL,
    PriceFetchError,
    PriceSource,
    Quote,
    YahooFinanceSource,
    fetch_quotes,
)
from portfolio_tracker.transactions import Transaction, load_transactions


def parse_price(text: str) -> tuple[str, Decimal]:
    """Turn 'VOO=640.5' into ('VOO', Decimal('640.5'))."""
    ticker, sep, price = text.partition("=")
    try:
        value = Decimal(price)
    except InvalidOperation:
        value = Decimal(0)
    if not sep or not ticker.strip() or not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError(f"expected TICKER=PRICE, got {text!r}")
    return ticker.strip().upper(), value


def positive_decimal(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        value = Decimal(0)
    if not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError(f"expected a positive number, got {text!r}")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="portfolio_tracker",
        description="Show the value and returns of your portfolio. Prices that are not "
        "given with --price/--usdtry are fetched from the internet.",
    )
    parser.add_argument("csv", help="path to the transactions CSV file")
    parser.add_argument(
        "--price",
        action="append",
        type=parse_price,
        default=[],
        metavar="TICKER=PRICE",
        help="set a current price in USD by hand, can be repeated (e.g. --price VOO=640)",
    )
    parser.add_argument("--usdtry", type=positive_decimal, help="set the USD/TRY rate by hand")
    parser.add_argument(
        "--no-inflation",
        action="store_true",
        help="do not fetch inflation data, skip the real return",
    )
    return parser


def format_row(h: Holding) -> str:
    real = "n/a" if h.real_return_try is None else f"{h.real_return_try:+.2%}"
    return (
        f"{h.ticker:<6} {h.shares:>10.4f} {h.cost_try:>12,.2f} {h.value_try:>12,.2f} "
        f"{h.profit_try:>+11,.2f} {h.return_usd:>+8.2%} {h.return_try:>+8.2%} {real:>8}"
    )


def describe(label: str, price: Decimal, quote: Quote | None) -> str:
    origin = f"{quote.source}, {quote.as_of}" if quote else "manual"
    return f"  {label:<8} {price:>10.4f}  ({origin})"


def add_real_return(
    holdings: list[Holding],
    transactions: list[Transaction],
    prices: dict[str, Decimal],
    usd_try: Decimal,
    source: InflationSource,
) -> tuple[list[Holding], date | None]:
    """Return holdings with inflation applied and the last month of the data.

    Inflation is extra information: if it is unavailable, warn and keep the rest.
    """
    try:
        rates = source.monthly_rates()
        return summarize(transactions, prices, usd_try, rates), max(rates)
    except InflationError as e:
        print(f"warning: real return not available: {e}", file=sys.stderr)
        return holdings, None


def main(
    argv: list[str] | None = None,
    source: PriceSource | None = None,
    inflation_source: InflationSource | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    manual_prices = dict(args.price)

    try:
        transactions = load_transactions(args.csv)

        # Only fetch what the user did not type in by hand.
        tickers = sorted({tx.ticker for tx in transactions})
        to_fetch = [t for t in tickers if t not in manual_prices]
        if args.usdtry is None:
            to_fetch.append(USD_TRY_SYMBOL)

        quotes: dict[str, Quote] = {}
        if to_fetch:
            quotes = fetch_quotes(to_fetch, source or YahooFinanceSource())

        prices = {t: manual_prices.get(t) or quotes[t].price for t in tickers}
        usd_try = args.usdtry or quotes[USD_TRY_SYMBOL].price
        holdings = summarize(transactions, prices, usd_try)
    except (PriceFetchError, ImportError) as e:
        print(f"error: {e}", file=sys.stderr)
        print("hint: enter prices by hand with --price TICKER=PRICE and --usdtry RATE", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    inflation_until: date | None = None
    if not args.no_inflation:
        inflation_source = inflation_source or TcmbInflationSource()
        holdings, inflation_until = add_real_return(
            holdings, transactions, prices, usd_try, inflation_source
        )

    print("Prices used:")
    for t in tickers:
        print(describe(t, prices[t], quotes.get(t)))
    print(describe("USD/TRY", usd_try, quotes.get(USD_TRY_SYMBOL)))
    if inflation_until:
        print(f"Inflation: CPI through {inflation_until:%Y-%m} ({inflation_source.name})")
    print()

    header = (
        f"{'Ticker':<6} {'Shares':>10} {'Cost (TRY)':>12} {'Value (TRY)':>12} "
        f"{'P/L (TRY)':>11} {'Ret USD':>8} {'Ret TRY':>8} {'Real TRY':>8}"
    )
    print(header)
    print("-" * len(header))
    for h in holdings:
        print(format_row(h))
    if len(holdings) > 1:
        print("-" * len(header))
        print(format_row(total(holdings)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
