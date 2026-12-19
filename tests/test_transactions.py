from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from portfolio_tracker.transactions import load_transactions

HEADER = "date,ticker,shares,price_usd,usd_try\n"


def write_csv(tmp_path, body, header=HEADER):
    path = tmp_path / "transactions.csv"
    path.write_text(header + body, encoding="utf-8")
    return path


def test_loads_and_sorts_by_date(tmp_path):
    path = write_csv(
        tmp_path,
        "2026-02-01,voo,0.5,600,42\n"
        "2026-01-01,VOO,0.25,590.5,41\n",
    )
    txs = load_transactions(path)

    assert [t.date for t in txs] == [date(2026, 1, 1), date(2026, 2, 1)]
    assert txs[1].ticker == "VOO"  # ticker is normalised to upper case
    assert txs[0].price_usd == D("590.5")


def test_missing_column_is_reported(tmp_path):
    path = write_csv(tmp_path, "2026-01-01,VOO,1,600\n", header="date,ticker,shares,price_usd\n")
    with pytest.raises(ValueError, match="usd_try"):
        load_transactions(path)


@pytest.mark.parametrize(
    "row, message",
    [
        ("2026-13-01,VOO,1,600,42", "invalid date"),
        ("2026-01-01,,1,600,42", "ticker is empty"),
        ("2026-01-01,VOO,abc,600,42", "shares is not a number"),
        ("2026-01-01,VOO,1,600", "usd_try is not a number"),
        ("2026-01-01,VOO,-1,600,42", "shares must be a positive"),
        ("2026-01-01,VOO,1,600,NaN", "usd_try must be a positive"),
    ],
)
def test_bad_rows_report_line_number(tmp_path, row, message):
    path = write_csv(tmp_path, row + "\n")
    with pytest.raises(ValueError, match=f"line 2: {message}"):
        load_transactions(path)


def test_accepts_csv_saved_by_excel(tmp_path):
    path = write_csv(tmp_path, "2026-01-01,VOO,1,600,42\n", header="\ufeff" + HEADER)
    assert len(load_transactions(path)) == 1


def test_example_file_loads():
    example = Path(__file__).parent.parent / "data" / "transactions.example.csv"
    txs = load_transactions(example)
    assert len(txs) == 6
