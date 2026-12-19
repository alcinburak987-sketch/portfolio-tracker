# Portfolio Tracker

A small Python tool to track regular investment purchases (for example a monthly
ETF purchase) and see the real picture: total cost, current value and returns
**both in USD and in TRY**, so the effect of the exchange rate is visible.

> Status: **v0.2** – command-line version with live prices. See the [roadmap](#roadmap).

## Example

```text
$ python -m portfolio_tracker data/transactions.example.csv

Prices used:
  VOO        640.2900  (Yahoo Finance, 2026-12-16)
  USD/TRY     51.2724  (Yahoo Finance, 2026-12-16)

Ticker     Shares   Cost (TRY)  Value (TRY)   P/L (TRY)  Ret USD  Ret TRY
-------------------------------------------------------------------------
VOO        0.9012    30,000.02    29,585.35     -414.66   -7.95%   -1.38%
```

In this example the fund lost about 8% in USD, but in TRY the loss is only
about 1.4%, because the lira weakened against the dollar during the same period.

## Features

- Fetches the latest price and USD/TRY rate from Yahoo Finance automatically
- Any price can also be entered by hand (works offline)
- Reads purchases from a simple CSV file
- Groups purchases by ticker and calculates average cost
- Shows profit/loss and returns in USD and TRY
- Uses `Decimal` instead of `float` for money, so there are no rounding surprises
- Clear error messages with line numbers for bad CSV rows
- Unit tests with `pytest`

## Getting started

Requires Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt

python -m pytest                # run the tests (no internet needed)
python -m portfolio_tracker data/transactions.example.csv
```

Prices you give by hand are used as they are; everything else is fetched:

```bash
python -m portfolio_tracker data/transactions.csv --price VOO=640    # fetch only USD/TRY
python -m portfolio_tracker data/transactions.csv --price VOO=640 --usdtry 51.2   # fully offline
```

Yahoo Finance data is free but unofficial and can be delayed by about 15 minutes
during market hours.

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
portfolio_tracker/
  transactions.py   # Transaction model + CSV loading and validation
  calculations.py   # cost, value and return calculations
  prices.py         # PriceSource interface + Yahoo Finance implementation
  __main__.py       # command-line interface
tests/              # pytest unit tests (internet replaced by fakes)
data/               # example transactions
```

## Roadmap

- [x] Fetch current prices and USD/TRY automatically
- [ ] Inflation-adjusted (real) return using Turkish CPI data
- [ ] Compare against simple alternatives (e.g. holding USD, TRY deposit)
- [ ] Include broker fees and FX spread
- [ ] Web dashboard with charts (Streamlit)

## Disclaimer

This is a personal learning project. It is not financial advice.
