"""Calculations shared by the analysis notebooks."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

import pandas as pd

from compare_building_data import espm

ESPM_PERCENTILE_COLUMNS = ["FifthPercentile", "TwentyFifthPercentile", "Median", "SeventyFifthPercentile", "NinetyFifthPercentile"]


def climate_zone_code(climate_zone: str) -> str:
    """ "4A Mixed-Humid" -> "4A" """
    return str(climate_zone).split(" ", 1)[0]


def espm_rows_for_zone(espm_report: pd.DataFrame, climate_zone: str, subcategories: Iterable[str] | None = None) -> pd.DataFrame:
    """Rows of a report-format ESPM table for one climate zone, optionally limited to some property subcategories."""
    rows = espm_report[espm_report["ClimateZone"].map(climate_zone_code) == str(climate_zone)]
    if subcategories is not None:
        rows = rows[rows["PropertyTypeSubcategory"].isin(list(subcategories))]
    return rows


def espm_zone_percentiles(espm_report: pd.DataFrame, climate_zone: str, subcategories: Iterable[str] | None = None) -> pd.Series:
    """Average each percentile across the property subcategories in a climate zone.

    This is an unweighted average of the subcategory percentiles (each property type counts once, whatever its size),
    not the percentile of all properties in the zone. Suppressed values are skipped.
    """
    return espm_rows_for_zone(espm_report, climate_zone, subcategories)[ESPM_PERCENTILE_COLUMNS].mean()


def filter_cbecs_climate(cbecs: pd.DataFrame, pubclim: int) -> pd.DataFrame:
    """CBECS buildings in one public climate region (PUBCLIM: 1 cold or very cold ... 5 hot or very hot)."""
    return cbecs[cbecs["PUBCLIM"] == pubclim]


def percent_difference_matrix(labels: Sequence[str], values: Sequence[float]) -> pd.DataFrame:
    """Cell [row, column] is how much larger the row value is than the column value, in percent of the column value."""
    series = pd.Series(list(values), index=list(labels), dtype=float)
    return pd.DataFrame({col: (series - series[col]) / series[col] * 100 for col in series.index}, index=series.index)


def percent_difference_color(value: float) -> str:
    """CSS background for a percent difference: darker red the further from zero, blank within +/-20%."""
    magnitude = abs(value)
    if pd.isna(value) or magnitude <= 20:
        color = ""
    elif magnitude <= 40:
        color = "#F1959B"
    elif magnitude <= 60:
        color = "#F07470"
    elif magnitude <= 80:
        color = "#EA4C46"
    else:
        color = "#DC1C13"
    return f"background-color: {color}"


def load_espm_years(espm_path: Path, group_by: str, years: Iterable[int]) -> pd.DataFrame:
    """Unfiltered (year built, weekly hours, and floor area all "All") rows of several reporting years, stacked."""
    frames = [espm.load_espm_csv(espm.output_path(espm_path, group_by, year)) for year in years]
    return pd.concat(frames, ignore_index=True)


def year_change_table(
    data: pd.DataFrame,
    start_year: int,
    end_year: int,
    stat: str = "median",
    by: Sequence[str] = ("building_subtype", "climate_zone"),
) -> pd.DataFrame:
    """One row per group with the statistic for each year, and the change from start_year to end_year.

    Groups missing or suppressed in either year have blank changes.
    """
    wide = data.pivot_table(index=list(by), columns="year_reported", values=stat, aggfunc="first")
    wide.columns = [int(c) for c in wide.columns]
    wide["change"] = wide[end_year] - wide[start_year]
    wide["percent_change"] = wide["change"] / wide[start_year] * 100
    return wide.reset_index()


def row_count_lower_bound(row_count: str) -> int:
    """Smallest property count in a Data Explorer count range: "10,000-49,999" -> 10000, "100,000+" -> 100000, "≤5" -> 0"""
    text = str(row_count).strip()
    if text.startswith(("≤", "<")):
        return 0
    return int(text.replace("+", "").split("-")[0].replace(",", "").strip())
