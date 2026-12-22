from datetime import date
from decimal import Decimal as D

import pytest

from portfolio_tracker.calculations import asset_value, summarize, total, usd_cash_value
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


def test_usd_cash_exchanges_every_purchase_at_its_own_rate():
    purchases = [
        tx(shares="1", price="100", usd_try="40"),  # 4,000 TRY -> 100 USD
        tx(shares="2", price="100", usd_try="50", day=2),  # 10,000 TRY -> 200 USD
    ]

    assert usd_cash_value(purchases, D("60")) == D("18000")


def test_usd_cash_matches_hand_calculation():
    # 5,000 TRY at 45.93 is 108.86 USD, which is worth 5,592 TRY at 51.365.
    purchase = tx(shares="1", price=D("5000") / D("45.93"), usd_try="45.93")

    assert round(usd_cash_value([purchase], D("51.365"))) == 5592


def test_asset_value_buys_at_the_price_of_each_purchase_day():
    purchases = [
        tx(shares="1", price="100", usd_try="40"),  # 4,000 TRY at 2,000 -> 2 units
        tx(shares="1", price="100", usd_try="50", day=3),  # 5,000 TRY at 2,500 -> 2 units
    ]
    prices = {date(2026, 1, 1): D("2000"), date(2026, 1, 3): D("2500"), date(2026, 1, 9): D("3000")}

    assert asset_value(purchases, prices) == D("12000")


def test_asset_value_uses_the_last_price_before_a_closed_day():
    # Bought on the 4th, when the market was closed: the price of the 2nd counts, not the 5th.
    prices = {date(2026, 1, 2): D("2000"), date(2026, 1, 5): D("4000")}

    assert asset_value([tx(price="100", usd_try="40", day=4)], prices) == D("8000")


def test_asset_value_without_a_price_for_the_purchase_day_raises():
    with pytest.raises(ValueError, match="no price on or before 2026-01-01"):
        asset_value([tx()], {date(2026, 1, 2): D("2000")})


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


def test_real_return_adjusts_each_purchase_separately():
    # 10% inflation in February: only the January purchase lost value.
    purchases = [
        Transaction(date(2026, 1, 5), "VOO", D("1"), D("100"), D("40")),
        Transaction(date(2026, 2, 5), "VOO", D("1"), D("100"), D("40")),
    ]
    rates = {date(2026, 2, 1): D("10")}
    [h] = summarize(purchases, {"VOO": D("105")}, D("40"), rates)

    assert h.real_cost_try == D("8400")  # 4000 * 1.10 + 4000
    assert h.return_try == D("0.05")  # looks like a 5% gain...
    assert h.real_return_try == 0  # ...but purchasing power did not change


def test_real_return_is_unknown_without_inflation_data():
    holdings = summarize([tx()], {"VOO": D("100")}, D("40"))

    assert holdings[0].real_return_try is None
    assert total(holdings).real_return_try is None


def test_total_combines_real_costs():
    rates = {date(2026, 2, 1): D("10")}
    prices = {"VOO": D("110"), "QQQ": D("55")}
    holdings = summarize([tx("VOO"), tx("QQQ", price="50")], prices, D("40"), rates)

    assert total(holdings).real_cost_try == D("6600")
    assert total(holdings).real_return_try == 0
