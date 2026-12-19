from datetime import date
from decimal import Decimal as D

import pytest

from portfolio_tracker import inflation
from portfolio_tracker.inflation import (
    InflationError,
    TcmbInflationSource,
    inflation_factor,
    parse_tcmb_table,
)

RATES = {
    date(2025, 12, 1): D("50"),
    date(2026, 1, 1): D("10"),
    date(2026, 2, 1): D("20"),
}

# Same structure as the real page: month, yearly change, monthly change.
HTML = """
<table><thead><tr><th>Ay-Yil</th><th>Yearly</th><th>Monthly</th></tr></thead><tbody>
  <tr>
    <td style="width: 120px;">11-2026</td>
    <td style="text-align: center;">30.08</td>
    <td style="text-align: center;">1.11</td>
  </tr>
  <tr><td>10-2026</td><td>29,77</td><td>-0,25</td></tr>
</tbody></table>
"""


def test_factor_compounds_months_after_purchase():
    # Bought in December: only January and February count, 1.10 * 1.20.
    assert inflation_factor(RATES, date(2025, 12, 15)) == D("1.32")


def test_factor_is_one_when_no_later_month_is_published():
    assert inflation_factor(RATES, date(2026, 2, 3)) == 1
    assert inflation_factor(RATES, date(2026, 5, 3)) == 1


def test_factor_can_stop_at_an_earlier_month():
    assert inflation_factor(RATES, date(2025, 12, 15), until=date(2026, 1, 20)) == D("1.10")


def test_missing_month_raises_instead_of_being_skipped():
    rates = {date(2026, 1, 1): D("10"), date(2026, 3, 1): D("10")}
    with pytest.raises(InflationError, match="2026-02"):
        inflation_factor(rates, date(2025, 12, 1))


def test_parses_monthly_column_of_tcmb_table():
    assert parse_tcmb_table(HTML) == {
        date(2026, 11, 1): D("1.11"),
        date(2026, 10, 1): D("-0.25"),
    }


def test_changed_page_layout_raises():
    with pytest.raises(InflationError, match="page may have changed"):
        parse_tcmb_table("<html><p>maintenance</p></html>")


def test_network_error_is_wrapped(monkeypatch):
    def offline(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(inflation.urllib.request, "urlopen", offline)
    with pytest.raises(InflationError, match="offline"):
        TcmbInflationSource().monthly_rates()
