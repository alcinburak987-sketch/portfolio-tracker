# Portfolio Tracker

[![Tests](https://github.com/alcinburak987-sketch/portfolio-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/alcinburak987-sketch/portfolio-tracker/actions/workflows/tests.yml)

A small Python tool to track regular investment purchases (for example a monthly
ETF purchase) and see the real picture: total cost, current value and returns
**in USD, in TRY and after inflation**, so the effects of the exchange rate and
of inflation are visible.

> Status: **v0.4** – web dashboard and command-line version with live prices and real returns. See the [roadmap](#roadmap).

**[Open the live demo](https://real-return-tracker.streamlit.app/)** (example data; it may need a minute to wake up)

![Dashboard with the example data](docs/dashboard.png)

## Example

```text
$ python -m portfolio_tracker data/transactions.example.csv

Prices used:
  VOO        670.7000  (Yahoo Finance, 2026-12-18)
  USD/TRY     51.3650  (Yahoo Finance, 2026-12-19)
Inflation: CPI through 2026-11 (TCMB)

Ticker     Shares   Cost (TRY)  Value (TRY)   P/L (TRY)  Ret USD  Ret TRY Real TRY
----------------------------------------------------------------------------------
VOO        0.9012    30,000.02    31,046.45   +1,046.44   -3.58%   +3.49%   -1.05%
```

The same investment, seen in three ways:

- **-3.58% in USD:** the fund itself lost value.
- **+3.49% in TRY:** it looks like a gain, because the lira weakened against the dollar.
- **-1.05% real:** after Turkish inflation, the money buys slightly less than before.

## Features

- Web dashboard for desktop and phone, in light and dark mode, that leads with the real return in one plain sentence
- Interactive charts of the value and the returns over time
- Fetches the latest price and USD/TRY rate from Yahoo Finance automatically
- Calculates the inflation-adjusted (real) return with official Turkish CPI data
- Compares the result with keeping the same money in US dollars or in gram gold
- Any price can also be entered by hand (works offline)
- Reads purchases from a simple CSV file
- Groups purchases by ticker and calculates average cost
- Shows profit/loss and returns in USD and TRY
- Uses `Decimal` instead of `float` for money, so there are no rounding surprises
- Clear error messages with line numbers for bad CSV rows
- Unit tests with `pytest`

## Built with

- **Python**, with `Decimal` for exact money calculations
- **pandas** for the daily history
- **Streamlit** and **Altair** for the dashboard and charts
- **yfinance** for market prices, the TCMB website for official inflation data
- **pytest** for unit tests and a test of the whole dashboard, with the internet replaced by fakes

## Getting started

Requires Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt

streamlit run dashboard.py --server.address localhost       # open the web dashboard
python -m portfolio_tracker data/transactions.example.csv   # or use the command line
python -m pytest                                            # run the tests (no internet needed)
```

## Dashboard

The dashboard opens at <http://localhost:8501>. With `--server.address localhost` it can
only be reached from your own computer; without it, others on the same network could
open it too. It shows your own `data/transactions.csv` if it exists, otherwise the
example data. You can also upload another CSV file in the sidebar.

The [live demo](https://real-return-tracker.streamlit.app/) runs on Streamlit Community
Cloud. A file uploaded there is sent to that server, so use the dashboard on your own
computer for your real purchases.

- **Real return:** the main number, with a sentence that says what it means.
- **The same money, kept elsewhere:** the portfolio next to US dollars and gram gold. Only
  a bar that passes the dashed inflation line gained purchasing power.
- **Return tab:** the gap between the two lines is the effect of inflation.
- **Value tab:** portfolio value next to the invested money.
- **Purchases tab:** shares, average cost and the result of every single purchase.

## Command line

Prices you give by hand on the command line are used as they are; everything else is fetched:

```bash
python -m portfolio_tracker data/transactions.csv --price VOO=640    # VOO price by hand
python -m portfolio_tracker data/transactions.csv --price VOO=640 --usdtry 51.2 --no-inflation   # fully offline
```

Yahoo Finance data is free but unofficial and can be delayed by about 15 minutes
during market hours.

## How the real return works

Every purchase is converted to today's money before it is compared with the
current value:

```text
real cost   = cost in TRY x (1 + monthly inflation) x (1 + monthly inflation) x ...
real return = current value in TRY / total real cost - 1
```

- The months after the purchase month are counted, up to the latest published one.
- Monthly CPI rates come from the public
  [inflation table of the Turkish central bank (TCMB)](https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari).
- CPI is published once a month with a delay, so inflation of the last few weeks is
  not included and the real return is slightly optimistic when prices are rising.
- If the data cannot be fetched, the tool prints a warning and shows `n/a`.

## How the gold comparison works

The TRY amount of every purchase is divided by the gram gold price of that day. The
total grams are then valued at the latest price:

```text
gram gold in TRY = gold in USD per ounce x USD/TRY / 31.1034768
```

The gold price is the New York futures price from Yahoo Finance. It does not include
the difference between the buying and selling price of a jeweller or bank, so real
results would be a little lower.

## Your own data

Copy `data/transactions.example.csv` to `data/transactions.csv` and enter your
own purchases. `data/transactions.csv` is listed in `.gitignore`, so your
personal financial data is never committed.

| Column      | Meaning                                   | Example      |
|-------------|-------------------------------------------|--------------|
| `date`      | Purchase date (YYYY-MM-DD)                | `2026-06-02` |
| `ticker`    | Fund or stock symbol                      | `VOO`        |
| `shares`    | Number of shares bought (can be fractional) | `0.207710` |
| `price_usd` | Price per share in USD                    | `590.00`     |
| `usd_try`   | USD/TRY rate on that day                  | `40.80`      |

The example file uses real closing prices for its dates, with a 5,000 TRY
purchase each month.

## Project structure

```text
dashboard.py        # web dashboard (Streamlit), only the screen
portfolio_tracker/  # all calculations, shared by dashboard and command line
  transactions.py   # Transaction model + CSV loading and validation
  calculations.py   # cost, value and return calculations
  prices.py         # PriceSource interface + Yahoo Finance implementation
  inflation.py      # Turkish CPI data + inflation adjustment
  timeline.py       # day-by-day history for the charts
  __main__.py       # command-line interface
docs/               # screenshot
tests/              # pytest unit tests (internet replaced by fakes)
data/               # example transactions
```

## Roadmap

- [x] Fetch current prices and USD/TRY automatically
- [x] Inflation-adjusted (real) return using Turkish CPI data
- [x] Compare with keeping the money in US dollars
- [x] Compare with gram gold
- [ ] Compare with a Turkish mutual fund (TEFAS)
- [ ] Compare with a TRY deposit
- [ ] Include broker fees and FX spread
- [x] Web dashboard with charts (Streamlit)

## Limitations

- Only purchases are supported: no sales, dividends, taxes or fees yet.
- Stock splits after a purchase are not handled.

## Disclaimer

This is a personal learning project. It is not financial advice.
