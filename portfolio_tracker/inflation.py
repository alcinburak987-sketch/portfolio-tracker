"""Turkish consumer price inflation (CPI / TÜFE) and inflation adjustment."""

from __future__ import annotations

import http.client
import re
import urllib.request
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Protocol

TCMB_CPI_URL = (
    "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/"
    "Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari"
)

# One table row: month ("11-2026"), yearly % change, monthly % change.
_ROW = re.compile(
    r"<td[^>]*>\s*(\d{2})-(\d{4})\s*</td>"
    r"\s*<td[^>]*>[^<]*</td>"
    r"\s*<td[^>]*>\s*(-?\d*[.,]?\d+)\s*</td>"
)


class InflationError(Exception):
    """Raised when inflation data cannot be fetched or is incomplete."""


class InflationSource(Protocol):
    """Anything that can give us monthly inflation rates."""

    name: str

    def monthly_rates(self) -> dict[date, Decimal]:
        """Map the first day of each month to its monthly CPI change in percent."""
        ...


class TcmbInflationSource:
    """Official monthly CPI changes from the website of the Turkish central bank."""

    name = "TCMB"

    def monthly_rates(self) -> dict[date, Decimal]:
        try:
            with urllib.request.urlopen(TCMB_CPI_URL, timeout=10) as response:
                html = response.read().decode("utf-8")
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise InflationError(f"could not fetch inflation data: {e}") from e
        return parse_tcmb_table(html)


def parse_tcmb_table(html: str) -> dict[date, Decimal]:
    """Extract the monthly rates from the HTML of the TCMB inflation page."""
    rates = {
        date(int(year), int(month), 1): Decimal(rate.replace(",", "."))
        for month, year, rate in _ROW.findall(html)
    }
    if not rates:
        raise InflationError("no inflation data found, the TCMB page may have changed")
    return rates


def inflation_factor(
    rates: Mapping[date, Decimal], since: date, until: date | None = None
) -> Decimal:
    """How many times prices have multiplied from the month of `since` until the
    latest published month, e.g. 1.30 means prices went up 30%.

    With `until`, stop at that month if it is earlier than the latest one.

    The rate of the purchase month itself is not counted: it describes the change
    from the previous month, which mostly happened before the purchase.
    """
    if not rates:
        raise InflationError("no inflation data")

    latest = max(rates)
    if until is not None:
        latest = min(latest, until.replace(day=1))
    factor = Decimal(1)
    month = _next_month(since)
    while month <= latest:
        if month not in rates:
            raise InflationError(f"inflation data is missing for {month:%Y-%m}")
        factor *= 1 + rates[month] / 100
        month = _next_month(month)
    return factor


def _next_month(day: date) -> date:
    """Return the first day of the following month."""
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)
