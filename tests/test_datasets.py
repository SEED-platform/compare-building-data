"""Checks on the committed Data Explorer CSVs, so a bad pull is caught before it reaches the figures."""

import itertools
from pathlib import Path

import pandas as pd
import pytest

from compare_building_data import espm

ESPM_PATH = Path(__file__).resolve().parent.parent / "datasets" / "espm"
YEARS = [2022, 2023, 2024]
FILES = [(group_by, year) for group_by in espm.GROUP_BYS for year in YEARS]


@pytest.fixture(scope="module", params=FILES, ids=[f"{espm.GROUP_BYS[g]}-{y}" for g, y in FILES])
def pulled(request):
    group_by, year = request.param
    path = espm.output_path(ESPM_PATH, group_by, year)
    return year, pd.read_csv(path, dtype={"climate_zone": str})


def test_columns(pulled):
    _, data = pulled
    assert list(data.columns) == espm.FILTER_COLUMNS + espm.STAT_COLUMNS + espm.TRAILING_COLUMNS


def test_single_reporting_year(pulled):
    year, data = pulled
    assert set(data["year_reported"]) == {year}


def test_one_row_per_group_and_filter_combination(pulled):
    _, data = pulled
    assert not data.duplicated(espm.FILTER_COLUMNS).any()


def test_every_filter_combination_was_pulled(pulled):
    _, data = pulled
    combos = data[["year_built", "weekly_hours", "gfa"]].drop_duplicates()
    assert len(combos) == len(espm.YEAR_BUILT_GROUPS) * len(espm.WEEKLY_HOURS_GROUPS) * len(espm.GFA_GROUPS)


def test_no_suppression_sentinels_and_percentiles_in_order(pulled):
    _, data = pulled
    stats = data[espm.STAT_COLUMNS]
    assert not (stats == -1).any().any()
    complete = data.dropna(subset=espm.STAT_COLUMNS)
    order = ["fifth_percentile", "twenty_fifth_percentile", "median", "seventy_fifth_percentile", "ninety_fifth_percentile"]
    for low, high in itertools.pairwise(order):
        assert (complete[low] <= complete[high] + 1e-9).all(), f"{low} > {high}"


def test_overall_row_is_national_and_large(pulled):
    _, data = pulled
    overall = data[
        (data["building_subtype"] == "All") & (data["year_built"] == "All") & (data["weekly_hours"] == "All") & (data["gfa"] == "All")
    ]
    assert len(overall) == 1
    row = overall.iloc[0]
    assert row["climate_zone"] == "All"
    assert row["row_count"] == "100,000+"
    assert 40 < row["median"] < 80
