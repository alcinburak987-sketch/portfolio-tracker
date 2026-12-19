from datetime import date
from decimal import Decimal as D

import pytest

from portfolio_tracker.__main__ import main
from portfolio_tracker.prices import USD_TRY_SYMBOL, PriceFetchError, Quote

CSV = "date,ticker,shares,price_usd,usd_try\n2026-01-01,VOO,1,100,40\n"


class FakeSource:
    """Stands in for the internet in tests: returns fixed prices and records requests."""

    def __init__(self, prices):
        self.prices = prices
        self.requested = []

    def latest(self, symbol):
        self.requested.append(symbol)
        if symbol not in self.prices:
            raise PriceFetchError(f"no price data found for {symbol!r}")
        return Quote(symbol, D(self.prices[symbol]), date(2026, 12, 16), "Fake")


@pytest.fixture
def csv_path(tmp_path):
    path = tmp_path / "transactions.csv"
    path.write_text(CSV, encoding="utf-8")
    return str(path)


def test_fetches_missing_prices(csv_path, capsys):
    source = FakeSource({"VOO": "110", USD_TRY_SYMBOL: "44"})

    assert main([csv_path], source=source) == 0

    out = capsys.readouterr().out
    assert source.requested == ["VOO", USD_TRY_SYMBOL]
    assert "(Fake, 2026-12-16)" in out
    assert "+10.00%" in out  # USD return: 110 / 100 - 1
    assert "+21.00%" in out  # TRY return: (110 * 44) / (100 * 40) - 1


def test_manual_prices_are_not_fetched(csv_path, capsys):
    source = FakeSource({})

    assert main([csv_path, "--price", "VOO=110", "--usdtry", "44"], source=source) == 0

    assert source.requested == []
    assert "(manual)" in capsys.readouterr().out


def test_can_mix_manual_and_fetched(csv_path):
    source = FakeSource({USD_TRY_SYMBOL: "44"})

    assert main([csv_path, "--price", "VOO=110"], source=source) == 0
    assert source.requested == [USD_TRY_SYMBOL]


def test_fetch_error_gives_hint_and_exit_code_1(csv_path, capsys):
    source = FakeSource({USD_TRY_SYMBOL: "44"})  # no VOO price

    assert main([csv_path], source=source) == 1

    err = capsys.readouterr().err
    assert "no price data found for 'VOO'" in err
    assert "--price" in err
