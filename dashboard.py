"""Web dashboard. Start it with: streamlit run dashboard.py --server.address localhost

This file only deals with what is on the screen. All calculations live in the
portfolio_tracker package and are shared with the command-line version.
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from portfolio_tracker.calculations import (
    Holding,
    asset_value,
    summarize,
    total,
    usd_cash_value,
)
from portfolio_tracker.inflation import InflationError, TcmbInflationSource
from portfolio_tracker.prices import (
    GOLD_SYMBOL,
    USD_TRY_SYMBOL,
    PriceFetchError,
    YahooFinanceSource,
    gram_gold_prices,
)
from portfolio_tracker.timeline import build_timeline
from portfolio_tracker.transactions import Transaction, load_transactions, parse_transactions

DATA_DIR = Path(__file__).parent / "data"
OWN_CSV = DATA_DIR / "transactions.csv"
EXAMPLE_CSV = DATA_DIR / "transactions.example.csv"

# Pixels. Wide enough for an amount like ₺1,234,567.
METRIC_WIDTH = 170

# Column name -> label of its line in the charts.
VALUE_LINES = {
    "value": "Portfolio value",
    "real_cost": "Invested, adjusted for inflation",
    "invested": "Invested",
}
RETURN_LINES = {
    "return_try": "Return in TRY",
    "real_return_try": "Real return (after inflation)",
}
# Colorblind-safe colors, with a separate set for the dark theme. A return has the
# same color as the invested amount it is compared with.
BLUE = {"light": "#257de0", "dark": "#338ced"}
ORANGE = {"light": "#f47230", "dark": "#e76624"}
GREEN = {"light": "#00b894", "dark": "#00a888"}
COLORS = {
    "value": BLUE,
    "real_cost": ORANGE,
    "invested": GREEN,
    "return_try": GREEN,
    "real_return_try": ORANGE,
}


# Streamlit runs this whole file again on every click. The cache keeps the
# downloaded data for a while, so a click does not cause new requests.
@st.cache_data(ttl="15m", max_entries=200, show_spinner="Fetching prices…")
def fetch_history(symbol: str, start: date) -> pd.Series:
    return YahooFinanceSource().history(symbol, start)


@st.cache_data(ttl="6h", show_spinner="Fetching inflation data…")
def fetch_inflation() -> dict[date, Decimal]:
    return TcmbInflationSource().monthly_rates()


def choose_transactions() -> list[Transaction]:
    """Use the uploaded file, else the user's own file, else the example."""
    with st.sidebar:
        st.header("Your purchases")
        upload = st.file_uploader("Upload a CSV file", type="csv")
        st.caption("Columns: `date, ticker, shares, price_usd, usd_try`")
        st.caption("This app does not save your file.")

        if upload is not None:
            text = io.StringIO(upload.getvalue().decode("utf-8-sig"), newline="")
            return parse_transactions(text, upload.name)
        if OWN_CSV.exists():
            st.caption(f"Showing `data/{OWN_CSV.name}`")
            return load_transactions(OWN_CSV)
        st.info("Showing example data: 5,000 TRY invested every month.")
        return load_transactions(EXAMPLE_CSV)


def percent(value: Decimal | None) -> str:
    return "n/a" if value is None else f"{value:+.2%}"


def show_summary(
    holdings: list[Holding], kept_in_usd: Decimal, kept_in_gold: Decimal | None
) -> None:
    portfolio = total(holdings)

    # Boxes in a horizontal container move to the next line when the window is narrow.
    with st.container(horizontal=True):
        st.metric(
            "Value today",
            f"₺{portfolio.value_try:,.0f}",
            f"{portfolio.profit_try:+,.0f} TRY",
            width=METRIC_WIDTH,
        )
        st.metric("Invested", f"₺{portfolio.cost_try:,.0f}", width=METRIC_WIDTH)
        # Adding up or averaging shares of different funds would not mean anything.
        if len(holdings) == 1:
            st.metric(
                "Shares",
                f"{portfolio.shares:,.4f}",
                help="Number of shares you own.",
                width=METRIC_WIDTH,
            )
            st.metric(
                "Average cost",
                f"${portfolio.average_cost_usd:,.2f}",
                help="Average price paid per share, in USD.",
                width=METRIC_WIDTH,
            )

    with st.container(horizontal=True):
        st.metric(
            "Return in USD",
            percent(portfolio.return_usd),
            help="Change of the fund itself.",
            width=METRIC_WIDTH,
        )
        st.metric(
            "Return in TRY",
            percent(portfolio.return_try),
            help="Also includes the change of the USD/TRY exchange rate.",
            width=METRIC_WIDTH,
        )
        st.metric(
            "Real return",
            percent(portfolio.real_return_try),
            help="Return in TRY after Turkish inflation: the change in what your money can buy.",
            width=METRIC_WIDTH,
        )

    # The same money, kept in something else.
    with st.container(horizontal=True):
        st.metric(
            "If kept in USD",
            f"₺{kept_in_usd:,.0f}",
            help="Value today if you had only exchanged the same money to US dollars on each "
            "purchase day. Compare it with the value today.",
            width=METRIC_WIDTH,
        )
        st.metric(
            "If kept in gold",
            "n/a" if kept_in_gold is None else f"₺{kept_in_gold:,.0f}",
            help="Value today if you had bought gram gold with the same money on each purchase "
            "day, at the world market price. A jeweller or bank charges more when you buy and "
            "pays less when you sell.",
            width=METRIC_WIDTH,
        )


def line_chart(
    data: pd.DataFrame, lines: dict[str, str], number_format: str, theme: str
) -> alt.LayerChart:
    """Line chart with a vertical guide and a tooltip listing every line."""
    columns = [c for c in lines if c in data]
    labels = [lines[c] for c in columns]
    wide = data[columns].rename(columns=lines).reset_index()
    long = wide.melt("date", var_name="line", value_name="amount")

    x = alt.X("date:T", title=None)
    chart = (
        alt.Chart(long)
        .mark_line(strokeWidth=2)
        .encode(
            x=x,
            y=alt.Y("amount:Q", title=None, axis=alt.Axis(format=number_format)),
            color=alt.Color(
                "line:N",
                title=None,
                scale=alt.Scale(domain=labels, range=[COLORS[c][theme] for c in columns]),
                legend=alt.Legend(orient="top", labelLimit=0),
            ),
        )
    )
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="gray").encode(y="y:Q")

    hover = alt.selection_point(on="pointermove", nearest=True, fields=["date"], empty=False)
    guide = (
        alt.Chart(wide)
        .mark_rule(color="gray")
        .encode(
            x=x,
            opacity=alt.condition(hover, alt.value(0.6), alt.value(0)),
            tooltip=[
                alt.Tooltip("date:T", title="Date", format="%d %b %Y"),
                *[alt.Tooltip(f"{label}:Q", format=number_format) for label in labels],
            ],
        )
        .add_params(hover)
    )
    return alt.layer(zero, chart, guide).properties(height=320)


def show_charts(timeline: pd.DataFrame) -> None:
    theme = "dark" if st.context.theme.type == "dark" else "light"

    st.subheader("Return over time")
    st.caption(
        "Profit or loss on all money invested up to that day. "
        "Below zero after inflation means the money buys less than before."
    )
    st.altair_chart(line_chart(timeline, RETURN_LINES, "+.1%", theme), width="stretch")

    st.subheader("Value over time (TRY)")
    st.altair_chart(line_chart(timeline, VALUE_LINES, ",.0f", theme), width="stretch")

    with st.expander("Show the chart data as a table"):
        lines = RETURN_LINES | VALUE_LINES
        table = timeline[[c for c in lines if c in timeline]].rename(columns=lines)
        table.index = table.index.date
        for label in RETURN_LINES.values():
            if label in table:
                table[label] *= 100  # fraction -> percent
        percent_column = st.column_config.NumberColumn(format="%+.2f%%")
        money_column = st.column_config.NumberColumn(format="%,.2f")
        st.dataframe(
            table.iloc[::-1],
            width="stretch",
            column_config={label: percent_column for label in RETURN_LINES.values()}
            | {label: money_column for label in VALUE_LINES.values()},
        )


def purchase_table(
    transactions: list[Transaction],
    prices: dict[str, Decimal],
    usd_try: Decimal,
    rates: dict[date, Decimal] | None,
) -> pd.DataFrame:
    """One row per purchase, each valued as if it were its own small portfolio."""
    rows = []
    for tx in transactions:
        [h] = summarize([tx], prices, usd_try, rates)
        real = h.real_return_try
        rows.append(
            {
                "Date": tx.date,
                "Ticker": tx.ticker,
                "Shares": float(tx.shares),
                "Price (USD)": float(tx.price_usd),
                "USD/TRY": float(tx.usd_try),
                "Cost (TRY)": float(h.cost_try),
                "Value (TRY)": float(h.value_try),
                "Return in TRY": float(h.return_try) * 100,
                "Real return": None if real is None else float(real) * 100,
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    st.set_page_config(page_title="Portfolio Tracker", page_icon="📈", layout="wide")
    st.title("Portfolio Tracker")

    try:
        transactions = choose_transactions()
    except (OSError, ValueError) as e:
        st.error(f"This file could not be read: {e}")
        return
    if not transactions:
        st.info("This file has no purchases yet.")
        return

    # Start a few days early, so a purchase on a weekend still has a price.
    start = transactions[0].date - timedelta(days=10)
    tickers = sorted({tx.ticker for tx in transactions})
    try:
        history = {t: fetch_history(t, start) for t in tickers}
        usd_try_history = fetch_history(USD_TRY_SYMBOL, start)
        source = YahooFinanceSource()
        quotes = {t: source.last_quote(t, history[t]) for t in tickers}
        usd_try = source.last_quote(USD_TRY_SYMBOL, usd_try_history)
    except PriceFetchError as e:
        st.error(f"Prices are not available right now: {e}")
        return

    prices = {t: q.price for t, q in quotes.items()}
    try:
        rates = fetch_inflation()
        holdings = summarize(transactions, prices, usd_try.price, rates)
    except InflationError as e:
        st.warning(f"The real return is not available: {e}")
        rates = None
        holdings = summarize(transactions, prices, usd_try.price)

    try:
        gold_prices = gram_gold_prices(fetch_history(GOLD_SYMBOL, start), usd_try_history)
        kept_in_gold = asset_value(transactions, gold_prices)
    except (PriceFetchError, ValueError) as e:
        st.warning(f"The gold comparison is not available: {e}")
        gold_prices = {}
        kept_in_gold = None

    show_summary(holdings, usd_cash_value(transactions, usd_try.price), kept_in_gold)

    try:
        timeline = build_timeline(transactions, history, usd_try_history, rates)
    except ValueError as e:
        st.warning(f"The charts are not available: {e}")
    else:
        show_charts(timeline)

    st.subheader("Purchases")
    money = st.column_config.NumberColumn(format="%,.2f")
    change = st.column_config.NumberColumn(format="%+.2f%%")
    st.dataframe(
        purchase_table(transactions, prices, usd_try.price, rates),
        hide_index=True,
        width="stretch",
        column_config={
            "Shares": st.column_config.NumberColumn(format="%.4f"),
            "Price (USD)": money,
            "USD/TRY": money,
            "Cost (TRY)": money,
            "Value (TRY)": money,
            "Return in TRY": change,
            "Real return": change,
        },
    )

    used = [f"{t} {q.price:,.2f} USD ({q.as_of})" for t, q in quotes.items()]
    used.append(f"USD/TRY {usd_try.price:.4f} ({usd_try.as_of})")
    if gold_prices:
        gold_day = max(gold_prices)
        used.append(f"gram gold {gold_prices[gold_day]:,.2f} TRY ({gold_day})")
    sources = f"Prices: {', '.join(used)}, {YahooFinanceSource.name}."
    if rates:
        sources += f" Inflation: CPI through {max(rates):%Y-%m}, {TcmbInflationSource.name}."
    st.caption(f"{sources} This is a learning project, not financial advice.")


main()
