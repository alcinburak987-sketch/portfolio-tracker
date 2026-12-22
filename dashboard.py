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

# Pixels. Wide enough for an amount like ₺1,234,567, and two fit next to each other on a phone.
METRIC_WIDTH = 160

# Names in the comparison chart.
PORTFOLIO = "Your portfolio"
DOLLARS = "US dollars"
GOLD = "Gram gold"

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
GRAY = "#64748b"  # easy to see on both backgrounds
# The font of the page is downloaded and can arrive after a chart is drawn. The chart would
# then have too little room for its labels and cut off a plus or minus sign. A font that is
# already on the device avoids that.
CHART_FONT = "Arial, Helvetica, sans-serif"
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


def current_theme() -> str:
    return "dark" if st.context.theme.type == "dark" else "light"


def choose_transactions() -> tuple[list[Transaction], str]:
    """Use the uploaded file, else the user's own file, else the example.

    Also returns a short text that says which one it is.
    """
    with st.sidebar:
        st.header("Your purchases")
        upload = st.file_uploader("Upload a CSV file", type="csv")
        st.caption("Columns: `date, ticker, shares, price_usd, usd_try`")
        st.caption("This app does not save your file.")

        if upload is not None:
            text = io.StringIO(upload.getvalue().decode("utf-8-sig"), newline="")
            return parse_transactions(text, upload.name), "Your uploaded file"
    if OWN_CSV.exists():
        return load_transactions(OWN_CSV), f"Your file: data/{OWN_CSV.name}"
    return load_transactions(EXAMPLE_CSV), "Example data: 5,000 TRY invested every month"


def percent(value: Decimal) -> str:
    return f"{value:+z.2%}"  # z: show a tiny loss as +0.00%, not -0.00%


def lira(value: Decimal) -> str:
    return f"{'-' if value < 0 else ''}₺{abs(value):,.0f}"


def explain_real_return(real_return: Decimal | None) -> str:
    """Say in one sentence what the real return means."""
    if real_return is None:
        return "Not available without the inflation data."
    if abs(real_return) < Decimal("0.0005"):  # would be shown as 0.0%
        return "Your money buys about the same as when you invested it."
    direction = "more" if real_return > 0 else "less"
    return f"Your money buys {abs(real_return):.1%} {direction} than when you invested it."


def show_summary(portfolio: Holding) -> None:
    """The real return as the main number, and the numbers behind it."""
    real = portfolio.real_return_try
    # st.metric has one size for all numbers, so the main number needs its own HTML.
    st.html(
        '<p style="margin:0;opacity:0.75">Real return, after inflation</p>'
        '<p style="margin:0;font-size:3.25rem;font-weight:500;line-height:1.2">'
        f"{'n/a' if real is None else percent(real)}</p>"
        f'<p style="margin:0;font-size:1.125rem">{explain_real_return(real)}</p>'
    )
    # Boxes in a horizontal container move to the next line when the window is narrow.
    with st.container(horizontal=True):
        st.metric("Value today", lira(portfolio.value_try), border=True, width=METRIC_WIDTH)
        st.metric("Invested", lira(portfolio.cost_try), border=True, width=METRIC_WIDTH)
        st.metric(
            "Return in TRY",
            percent(portfolio.return_try),
            help="Also includes the change of the USD/TRY exchange rate.",
            border=True,
            width=METRIC_WIDTH,
        )
        st.metric(
            "Return in USD",
            percent(portfolio.return_usd),
            help="Change of the fund itself.",
            border=True,
            width=METRIC_WIDTH,
        )


def comparison_chart(
    values: dict[str, Decimal], portfolio: Holding, theme: str
) -> alt.LayerChart:
    """One bar per way to keep the money, with inflation as a dashed line."""
    rows = []
    for name, value in values.items():
        change = value / portfolio.cost_try - 1
        # The numbers are part of the label, so they never overlap a bar or the dashed line.
        label = f"{name}\n{change:+z.1%}  {lira(value)}"
        rows.append(
            {"name": name, "value": float(value), "change": float(change), "label": label}
        )
    data = pd.DataFrame(rows).sort_values("change", ascending=False)

    x = alt.X("change:Q", title=None, axis=None)
    bars = (
        alt.Chart(data)
        .mark_bar(size=22, cornerRadiusEnd=4)
        .encode(
            x=x,
            y=alt.Y(
                "label:N",
                title=None,
                sort=None,
                axis=alt.Axis(
                    labelExpr="split(datum.label, '\\n')",
                    labelFont=CHART_FONT,
                    labelFontSize=14,
                    labelLineHeight=19,
                    labelLimit=0,
                    labelPadding=12,
                    domain=False,
                    ticks=False,
                ),
            ),
            color=alt.condition(
                alt.datum.name == PORTFOLIO, alt.value(BLUE[theme]), alt.value(GRAY)
            ),
            tooltip=[
                alt.Tooltip("name:N", title="Kept in"),
                alt.Tooltip("value:Q", title="Value today (TRY)", format=",.0f"),
                alt.Tooltip("change:Q", title="Change in TRY", format="+.2%"),
            ],
        )
    )
    layers = [bars, alt.Chart(pd.DataFrame({"change": [0]})).mark_rule(color="gray").encode(x=x)]
    if portfolio.real_cost_try is not None:
        inflation = float(portfolio.real_cost_try / portfolio.cost_try - 1)
        line = alt.Chart(pd.DataFrame({"change": [inflation]}))
        layers.append(
            line.mark_rule(strokeDash=[6, 4], strokeWidth=2, color=ORANGE[theme]).encode(x=x)
        )
    return alt.layer(*layers).properties(height=len(data) * 60)


def show_comparison(portfolio: Holding, values: dict[str, Decimal]) -> None:
    st.subheader("The same money, kept elsewhere")
    note = "Change in TRY if the same amounts had been exchanged on the same days."
    if portfolio.real_cost_try is not None:
        inflation = portfolio.real_cost_try / portfolio.cost_try - 1
        note += (
            f" The dashed line is inflation ({inflation:+z.1%}): only a bar that passes it"
            " gained purchasing power."
        )
    st.caption(note)
    st.altair_chart(comparison_chart(values, portfolio, current_theme()), width="stretch")
    if GOLD in values:
        st.caption(
            "Gold is valued at the world market price. A jeweller or bank charges more when "
            "you buy and pays less when you sell."
        )


def line_chart(
    data: pd.DataFrame, lines: dict[str, str], number_format: str, theme: str
) -> alt.LayerChart:
    """Line chart with a vertical guide and a tooltip listing every line."""
    columns = [c for c in lines if c in data]
    labels = [lines[c] for c in columns]
    wide = data[columns].rename(columns=lines).reset_index()
    long = wide.melt("date", var_name="line", value_name="amount")

    x = alt.X("date:T", title=None, axis=alt.Axis(labelFont=CHART_FONT))
    chart = (
        alt.Chart(long)
        .mark_line(strokeWidth=2)
        .encode(
            x=x,
            y=alt.Y(
                "amount:Q",
                title=None,
                axis=alt.Axis(format=number_format, labelFont=CHART_FONT),
            ),
            color=alt.Color(
                "line:N",
                title=None,
                scale=alt.Scale(domain=labels, range=[COLORS[c][theme] for c in columns]),
                # One name per line, so long names are not cut off on a phone.
                legend=alt.Legend(
                    orient="top", direction="vertical", labelLimit=0, labelFont=CHART_FONT
                ),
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


def show_return_chart(timeline: pd.DataFrame) -> None:
    st.caption(
        "Profit or loss on all money invested up to that day. "
        "Below zero after inflation means the money buys less than before."
    )
    st.altair_chart(line_chart(timeline, RETURN_LINES, "+.1%", current_theme()), width="stretch")


def show_value_chart(timeline: pd.DataFrame) -> None:
    st.caption("In TRY. Every step up is a new purchase.")
    st.altair_chart(line_chart(timeline, VALUE_LINES, ",.0f", current_theme()), width="stretch")

    with st.expander("Show the data of both charts as a table"):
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


def show_purchases(holdings: list[Holding], table: pd.DataFrame) -> None:
    portfolio = total(holdings)
    with st.container(horizontal=True):
        # Adding up or averaging shares of different funds would not mean anything.
        if len(holdings) == 1:
            st.metric("Shares", f"{portfolio.shares:,.4f}", border=True, width=METRIC_WIDTH)
            st.metric(
                "Average cost",
                f"${portfolio.average_cost_usd:,.2f}",
                help="Average price paid per share, in USD.",
                border=True,
                width=METRIC_WIDTH,
            )
        st.metric(
            "Profit or loss",
            lira(portfolio.profit_try),
            help="Value today minus the invested money, in TRY, before inflation.",
            border=True,
            width=METRIC_WIDTH,
        )

    money = st.column_config.NumberColumn(format="%,.2f")
    change = st.column_config.NumberColumn(format="%+.2f%%")
    st.dataframe(
        table,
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


def main() -> None:
    st.set_page_config(
        page_title="Portfolio Tracker", page_icon=":material/show_chart:", layout="wide"
    )
    st.title("Portfolio Tracker")

    try:
        transactions, source_text = choose_transactions()
    except (OSError, ValueError) as e:
        st.error(f"This file could not be read: {e}")
        return
    if not transactions:
        st.info("This file has no purchases yet.")
        return
    st.caption(source_text)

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

    portfolio = total(holdings)
    kept_as = {
        PORTFOLIO: portfolio.value_try,
        DOLLARS: usd_cash_value(transactions, usd_try.price),
    }
    try:
        gold_prices = gram_gold_prices(fetch_history(GOLD_SYMBOL, start), usd_try_history)
        kept_as[GOLD] = asset_value(transactions, gold_prices)
    except (PriceFetchError, ValueError) as e:
        st.warning(f"The gold comparison is not available: {e}")
        gold_prices = {}

    show_summary(portfolio)
    show_comparison(portfolio, kept_as)

    return_tab, value_tab, purchases_tab = st.tabs(["Return", "Value", "Purchases"])
    try:
        timeline = build_timeline(transactions, history, usd_try_history, rates)
    except ValueError as e:
        st.warning(f"The charts are not available: {e}")
    else:
        with return_tab:
            show_return_chart(timeline)
        with value_tab:
            show_value_chart(timeline)
    with purchases_tab:
        show_purchases(holdings, purchase_table(transactions, prices, usd_try.price, rates))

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
