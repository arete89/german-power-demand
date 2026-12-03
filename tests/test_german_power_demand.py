import pandas as pd

import german_power_demand as gpd


def days(start, end, values=None):
    index = pd.date_range(start, end, freq="D")
    return pd.Series(values if values is not None else range(len(index)), index=index, dtype=float)


def test_align_drops_leap_day_and_maps_to_reference_year():
    series = days("2028-01-01", "2028-12-31")
    aligned = gpd.align_to_reference_year(series)

    assert len(aligned) == 365
    assert set(aligned.index.year) == {gpd.REF_YEAR}
    assert aligned.loc[f"{gpd.REF_YEAR}-02-28"] == series.loc["2028-02-28"]
    assert aligned.loc[f"{gpd.REF_YEAR}-03-01"] == series.loc["2028-03-01"]


def test_ytd_cutoff_on_leap_day_does_not_raise():
    # Regression: building a Timestamp from today's month and day crashed on 29 Feb.
    aligned = gpd.align_to_reference_year(days("2028-01-01", "2028-02-29", values=[1.0] * 60))

    assert gpd.ytd_cutoff(aligned) == pd.Timestamp(gpd.REF_YEAR, 2, 28)


def test_smooth_is_nan_where_window_is_incomplete():
    smoothed = gpd.smooth(days("2026-01-01", "2026-01-20"))

    assert smoothed.iloc[:3].isna().all()
    assert smoothed.iloc[-3:].isna().all()
    assert smoothed.iloc[3] == 3.0  # mean of 0..6


def test_smooth_has_no_edge_effect_at_year_boundary():
    smoothed = gpd.smooth(days("2026-01-01", "2027-12-31"))

    assert smoothed.loc["2027-01-01"] == smoothed.loc["2026-12-31"] + 1.0


def test_smooth_does_not_average_over_missing_days():
    series = days("2026-01-01", "2026-01-20").drop(pd.Timestamp("2026-01-10"))
    smoothed = gpd.smooth(series)

    assert smoothed.loc["2026-01-07":"2026-01-13"].isna().all()
    assert smoothed.loc["2026-01-14"] == 13.0


def test_range_band_is_min_and_max_across_years():
    index = pd.date_range(f"{gpd.REF_YEAR}-01-01", periods=3, freq="D")
    yearly = {
        2024: pd.Series([1.0, 5.0, 3.0], index=index),
        2025: pd.Series([2.0, 4.0, 6.0], index=index),
    }
    low, high = gpd.range_band(yearly, [2024, 2025])

    assert low.tolist() == [1.0, 4.0, 3.0]
    assert high.tolist() == [2.0, 5.0, 6.0]
