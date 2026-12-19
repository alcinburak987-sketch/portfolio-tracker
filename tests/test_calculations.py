from datetime import date
from decimal import Decimal as D

import pytest

from portfolio_tracker.calculations import summarize, total
from portfolio_tracker.transactions import Transaction


def tx(ticker="VOO", shares="1", price="100", usd_try="40", day=1):
    return Transaction(date(2026, 1, day), ticker, D(shares), D(price), D(usd_try))


def test_cost_and_value_for_single_purchase():
    [h] = summarize([tx(shares="2", price="100", usd_try="40")], {"VOO": D("110")}, D("40"))

    assert h.shares == D("2")
    assert h.cost_usd == D("200")
    assert h.cost_try == D("8000")
    assert h.value_usd == D("220")
    assert h.value_try == D("8800")
    assert h.return_usd == D("0.1")


def test_average_cost_uses_all_purchases():
    purchases = [tx(shares="1", price="100"), tx(shares="3", price="120", day=2)]
    [h] = summarize(purchases, {"VOO": D("120")}, D("40"))

    # (1*100 + 3*120) / 4 = 115
    assert h.average_cost_usd == D("115")


def test_currency_effect_shows_up_only_in_try_return():
    # Price did not move, but USD/TRY went from 40 to 44.
    [h] = summarize([tx(price="100", usd_try="40")], {"VOO": D("100")}, D("44"))

    assert h.return_usd == 0
    assert h.return_try == D("0.1")


def test_holdings_are_grouped_by_ticker():
    purchases = [tx("VOO"), tx("QQQ", price="50"), tx("VOO", day=2)]
    holdings = summarize(purchases, {"VOO": D("100"), "QQQ": D("50")}, D("40"))

    assert [h.ticker for h in holdings] == ["QQQ", "VOO"]
    assert holdings[1].shares == D("2")


def test_missing_current_price_raises():
    with pytest.raises(ValueError, match="VOO"):
        summarize([tx("VOO")], {}, D("40"))


def test_total_combines_positions():
    holdings = summarize(
        [tx("VOO", price="100"), tx("QQQ", price="50")],
        {"VOO": D("110"), "QQQ": D("40")},
        D("40"),
    )
    t = total(holdings)

    assert t.cost_usd == D("150")
    assert t.value_usd == D("150")
    assert t.return_usd == 0


def test_total_of_empty_portfolio_raises():
    with pytest.raises(ValueError):
        total([])
