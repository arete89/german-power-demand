"""German power demand: year to date against prior years.

Plots the 7-day rolling average of German (DE-LU) grid load from the ENTSO-E
Transparency Platform: the current year to date, the same period in the two
previous years, and the min-max range of the last five complete years.

See README.md for setup and usage.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

try:
    from dotenv import load_dotenv
except ImportError:  # optional: the key can also come from the environment
    load_dotenv = None

COUNTRY_CODE = "DE_LU"
TIMEZONE = "Europe/Berlin"
BAND_YEARS = 5
SMOOTH_DAYS = 7
CHUNK_DAYS = 27
REF_YEAR = 2001  # non-leap year used to line up every series by month and day
DEFAULT_CACHE_DIR = Path(__file__).parent / ".cache"

COLORS = {"current": "#0072B2", "last": "#E69F00", "prior": "#009E73", "band": "#B0B0B0"}
SOURCE_NOTE = (
    "Source: ENTSO-E Transparency Platform, Actual Total Load, DE-LU bidding zone. "
    f"Daily averages, {SMOOTH_DAYS}-day centered rolling mean."
)


def fetch_load(client, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Return load in MW between two timezone-aware timestamps.

    ENTSO-E rejects load requests it counts as longer than one month, and
    calendar-month windows can trip that check around DST changes, so the
    range is requested in 27-day chunks.
    """
    from entsoe.exceptions import NoMatchingDataError

    frames = []
    cur = start
    while cur < end:
        nxt = min(cur + pd.Timedelta(days=CHUNK_DAYS), end)
        try:
            frame = client.query_load(COUNTRY_CODE, start=cur, end=nxt)
        except NoMatchingDataError:
            frame = None
        if frame is not None and len(frame):
            frames.append(frame)
        cur = nxt
    if not frames:
        raise RuntimeError(f"ENTSO-E returned no load data between {start} and {end}")
    load = pd.concat(frames)
    if isinstance(load, pd.DataFrame):
        load = load.iloc[:, 0]
    return load[~load.index.duplicated(keep="last")].sort_index()


def fetch_daily_gw(client, year: int, last_day: date) -> pd.Series:
    """Daily mean load in GW from 1 January of `year` through `last_day`."""
    start = pd.Timestamp(f"{year}-01-01").tz_localize(TIMEZONE)
    end = pd.Timestamp(last_day).tz_localize(TIMEZONE) + pd.Timedelta(days=1)
    daily = fetch_load(client, start, end).resample("D").mean() / 1000.0
    daily.index = daily.index.tz_localize(None)
    return daily


def load_year(client, year: int, last_day: date, cache_dir: Path, refresh: bool) -> pd.Series:
    """Daily GW for one year. Complete years never change, so they are cached."""
    complete = last_day >= date(year, 12, 31)
    path = cache_dir / f"entsoe_{COUNTRY_CODE}_{year}.csv"
    if complete and path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    print(f"Fetching {year} from ENTSO-E ...", flush=True)
    daily = fetch_daily_gw(client, year, last_day)
    if complete:
        cache_dir.mkdir(parents=True, exist_ok=True)
        daily.rename("load_gw").to_csv(path, index_label="date")
    return daily


def smooth(daily: pd.Series, days: int = SMOOTH_DAYS) -> pd.Series:
    """Centered rolling mean that is NaN wherever the full window is not available.

    Days missing from the input stay missing, so a gap is never averaged over.
    """
    full = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"))
    return full.rolling(days, center=True, min_periods=days).mean()


def align_to_reference_year(series: pd.Series) -> pd.Series:
    """Re-index by month and day so different years can share one x-axis.

    29 February is dropped so leap and non-leap years line up.
    """
    series = series[~((series.index.month == 2) & (series.index.day == 29))]
    index = pd.to_datetime({"year": REF_YEAR, "month": series.index.month, "day": series.index.day})
    return pd.Series(series.to_numpy(), index=pd.DatetimeIndex(index), name=series.name)


def split_by_year(smoothed: pd.Series) -> dict[int, pd.Series]:
    return {year: align_to_reference_year(grp) for year, grp in smoothed.groupby(smoothed.index.year)}


def range_band(yearly: dict[int, pd.Series], years: list[int]) -> tuple[pd.Series, pd.Series]:
    frame = pd.concat([yearly[y] for y in years], axis=1)
    return frame.min(axis=1), frame.max(axis=1)


def ytd_cutoff(current: pd.Series) -> pd.Timestamp:
    """Last day with a valid current-year value; prior-year lines stop here too."""
    return current.dropna().index.max()


def plot(yearly, band_min, band_max, current_year, history_years, cutoff, out) -> None:
    fig, ax = plt.subplots(figsize=(11, 6))

    ax.fill_between(
        band_min.index, band_min.to_numpy(), band_max.to_numpy(),
        color=COLORS["band"], alpha=0.25, linewidth=0,
        label=f"{history_years[0]}-{history_years[-1]} range",
    )
    lines = [
        (current_year - 2, COLORS["prior"], 1.5, str(current_year - 2)),
        (current_year - 1, COLORS["last"], 1.5, str(current_year - 1)),
        (current_year, COLORS["current"], 2.5, f"{current_year} YTD"),
    ]
    for year, color, width, label in lines:
        series = yearly[year].loc[:cutoff].dropna()
        ax.plot(series.index, series.to_numpy(), color=color, linewidth=width, label=label)

    ax.set_title("German Power Demand (DE-LU grid load), 7-Day Rolling Average",
                 fontsize=14, weight="bold", loc="left")
    ax.set_ylabel("Load (GW)")
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", color="#E0E0E0", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0)

    fig.text(0.01, 0.01, SOURCE_NOTE, fontsize=8, color="#6B6B6B")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out, dpi=150)
    plt.close(fig)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="german_power_demand.png", help="output image path")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR,
                        help="where completed years are cached (default: .cache/)")
    parser.add_argument("--refresh", action="store_true", help="ignore cached years and refetch")
    args = parser.parse_args(argv)

    if load_dotenv:
        load_dotenv()
    api_key = os.environ.get("ENTSOE_API_KEY")
    if not api_key:
        sys.exit("ENTSOE_API_KEY is not set. Put it in a .env file or export it (see README.md).")

    from entsoe import EntsoePandasClient

    client = EntsoePandasClient(api_key=api_key)

    # Stop at yesterday: today's data is still arriving, so its daily mean is biased.
    last_day = date.today() - timedelta(days=1)
    current_year = last_day.year
    history_years = list(range(current_year - BAND_YEARS, current_year))

    pieces = []
    for year in [*history_years, current_year]:
        end = last_day if year == current_year else date(year, 12, 31)
        pieces.append(load_year(client, year, end, args.cache_dir, args.refresh))

    # Smooth the continuous multi-year series so year boundaries have no edge effects.
    yearly = split_by_year(smooth(pd.concat(pieces)))
    band_min, band_max = range_band(yearly, history_years)
    cutoff = ytd_cutoff(yearly[current_year])

    plot(yearly, band_min, band_max, current_year, history_years, cutoff, args.out)
    print(f"Saved chart to {args.out}")


if __name__ == "__main__":
    main()
