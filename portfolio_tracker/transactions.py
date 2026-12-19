"""Loading purchase transactions from a CSV file."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TextIO

REQUIRED_COLUMNS = ("date", "ticker", "shares", "price_usd", "usd_try")


@dataclass(frozen=True)
class Transaction:
    """A single purchase of a fund or stock."""

    date: date
    ticker: str
    shares: Decimal
    price_usd: Decimal  # price per share at purchase time, in USD
    usd_try: Decimal  # USD/TRY exchange rate on the purchase day

    @property
    def cost_usd(self) -> Decimal:
        return self.shares * self.price_usd

    @property
    def cost_try(self) -> Decimal:
        return self.cost_usd * self.usd_try


def load_transactions(path: str | Path) -> list[Transaction]:
    """Read transactions from a CSV file and return them sorted by date."""
    path = Path(path)
    # "utf-8-sig" also accepts the invisible marker (BOM) that Excel adds to CSV files.
    with path.open(newline="", encoding="utf-8-sig") as f:
        return parse_transactions(f, path.name)


def parse_transactions(file: TextIO, name: str) -> list[Transaction]:
    """Read transactions from an open CSV file, e.g. one uploaded in the dashboard."""
    reader = csv.DictReader(file)
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"{name}: missing columns: {', '.join(missing)}")
    # Line 1 is the header, so data starts on line 2.
    transactions = [_parse_row(row, line_no) for line_no, row in enumerate(reader, start=2)]
    return sorted(transactions, key=lambda t: t.date)


def _parse_row(row: dict[str, str | None], line_no: int) -> Transaction:
    # A row with too few columns gives None: treat it like an empty cell.
    row = {column: row[column] or "" for column in REQUIRED_COLUMNS}
    try:
        tx_date = date.fromisoformat(row["date"].strip())
    except ValueError as e:
        raise ValueError(f"line {line_no}: invalid date {row['date']!r}, expected YYYY-MM-DD") from e

    ticker = row["ticker"].strip().upper()
    if not ticker:
        raise ValueError(f"line {line_no}: ticker is empty")

    return Transaction(
        date=tx_date,
        ticker=ticker,
        shares=_positive_decimal(row["shares"], "shares", line_no),
        price_usd=_positive_decimal(row["price_usd"], "price_usd", line_no),
        usd_try=_positive_decimal(row["usd_try"], "usd_try", line_no),
    )


def _positive_decimal(text: str, column: str, line_no: int) -> Decimal:
    """Parse text as a Decimal and make sure it is a positive, finite number."""
    try:
        value = Decimal(text)
    except InvalidOperation as e:
        raise ValueError(f"line {line_no}: {column} is not a number: {text!r}") from e
    if not value.is_finite() or value <= 0:
        raise ValueError(f"line {line_no}: {column} must be a positive number, got {text!r}")
    return value
