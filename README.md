# German power demand: year to date against prior years

![German power demand chart](german_power_demand.png)

A Python script that pulls German electricity load from the ENTSO-E Transparency Platform and plots the current year to date next to the same period in the two previous years, with the range of the last five complete years shaded behind them.

## What the chart shows

- **Series.** Daily average of ENTSO-E "Actual Total Load" for the DE-LU bidding zone, smoothed with a centered 7-day rolling mean.
- **Lines.** The current year to date, plus the same date range for each of the two previous years.
- **Shaded band.** The lowest and highest smoothed value on each calendar day across the last five complete years. The current year is not part of the band.
- **Alignment.** Years are lined up by month and day. 29 February is dropped so leap and non-leap years match.
- **Where the lines stop.** A centered 7-day window needs three days of data on each side, so the current-year line ends three days before the latest available day. The prior-year lines are cut at the same date. Today is never included, because its data is still arriving and its daily mean would be biased.

## Data notes

- DE-LU is the joint Germany and Luxembourg bidding zone, so the figures include Luxembourg.
- This is grid load, not total consumption. It does not include electricity used behind the meter, such as rooftop solar consumed on site.
- Source: [ENTSO-E Transparency Platform](https://transparency.entsoe.eu). See its terms of use for reuse conditions.

## Setup

Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

You need a free ENTSO-E API token: register at https://transparency.entsoe.eu, then open My Account Settings and generate a Web API Security Token. Put it in a `.env` file next to the script:

```bash
cp .env.example .env
# then edit .env and replace your-token-here
```

You can also export `ENTSOE_API_KEY` in your shell instead of using `.env`.

## Usage

```bash
python german_power_demand.py
```

| Option | Default | Meaning |
|---|---|---|
| `--out` | `german_power_demand.png` | Output image path |
| `--cache-dir` | `.cache/` | Where completed years are stored |
| `--refresh` | off | Ignore the cache and refetch every year |

ENTSO-E limits load queries to one month per request, so the first run makes about 80 requests and takes around ten minutes. Completed years never change, so they are cached as CSV files in `.cache/`. Later runs only refetch the current year and take two to three minutes.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use synthetic data and cover the calendar alignment (including 29 February), the rolling window at year boundaries and around missing days, and the range band. They do not call the ENTSO-E API.

## Files

| Path | Purpose |
|---|---|
| `german_power_demand.py` | Fetching, caching, smoothing and plotting |
| `tests/` | Unit tests |
| `requirements.txt` | Runtime dependencies |
| `requirements-dev.txt` | Adds pytest |
| `.env.example` | Template for the API token file |
