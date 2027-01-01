import pandas as pd
import pytest

from compare_building_data import comparison


@pytest.fixture
def report():
    return pd.DataFrame(
        {
            "PropertyTypeSubcategory": ["Office", "Retail Store", "Hotel", "Office", "All Selected Property Type Subcategories"],
            "ClimateZone": ["4A Mixed-Humid", "4A Mixed-Humid", "4A Mixed-Humid", "7 Very Cold", "All Selected Climate Zones"],
            "FifthPercentile": [10.0, 20.0, None, 5.0, 1.0],
            "TwentyFifthPercentile": [30.0, 50.0, None, 6.0, 2.0],
            "Median": [50.0, 70.0, None, 7.0, 3.0],
            "SeventyFifthPercentile": [70.0, 90.0, None, 8.0, 4.0],
            "NinetyFifthPercentile": [100.0, 140.0, None, 9.0, 5.0],
        }
    )


def test_climate_zone_code():
    assert comparison.climate_zone_code("4A Mixed-Humid") == "4A"
    assert comparison.climate_zone_code("7 Very Cold") == "7"


def test_espm_zone_percentiles_averages_and_skips_suppressed(report):
    result = comparison.espm_zone_percentiles(report, "4A")
    assert result["Median"] == pytest.approx(60.0)
    assert result["FifthPercentile"] == pytest.approx(15.0)


def test_espm_zone_percentiles_matches_whole_zone_code(report):
    # "7" must not match the "All Selected Climate Zones" row or zones that only contain a 7
    assert comparison.espm_zone_percentiles(report, "7")["Median"] == pytest.approx(7.0)


def test_espm_zone_percentiles_subcategories(report):
    assert comparison.espm_zone_percentiles(report, "4A", ["Office"])["Median"] == pytest.approx(50.0)


def test_filter_cbecs_climate_filters_rather_than_overwrites():
    cbecs = pd.DataFrame({"PUBCLIM": [1, 2, 1, 5], "MFBTU": [1, 2, 3, 4]})
    result = comparison.filter_cbecs_climate(cbecs, 1)
    assert list(result["MFBTU"]) == [1, 3]
    assert list(cbecs["PUBCLIM"]) == [1, 2, 1, 5]


def test_percent_difference_matrix():
    matrix = comparison.percent_difference_matrix(["a", "b"], [50.0, 100.0])
    assert matrix.loc["a", "b"] == pytest.approx(-50.0)
    assert matrix.loc["b", "a"] == pytest.approx(100.0)
    assert matrix.loc["a", "a"] == pytest.approx(0.0)


def test_percent_difference_matrix_matches_original_formula():
    values = [40.0, 55.0, 61.0, 80.0]
    labels = ["w", "x", "y", "z"]
    var = pd.Series(values).to_numpy()
    original = ((var - var[:, None]) / var) * -100
    matrix = comparison.percent_difference_matrix(labels, values)
    assert matrix.to_numpy() == pytest.approx(original)


@pytest.mark.parametrize(
    ("value", "color"),
    [(0, ""), (20, ""), (-20, ""), (25, "#F1959B"), (-45, "#F07470"), (79, "#EA4C46"), (-150, "#DC1C13"), (float("nan"), "")],
)
def test_percent_difference_color(value, color):
    assert comparison.percent_difference_color(value) == f"background-color: {color}"


def test_year_change_table():
    data = pd.DataFrame(
        {
            "building_subtype": ["Office", "Office", "Office", "Hotel", "Hotel"],
            "climate_zone": ["All"] * 5,
            "year_reported": [2022, 2023, 2024, 2022, 2024],
            "median": [80.0, 75.0, 72.0, 90.0, None],
        }
    )
    table = comparison.year_change_table(data, 2022, 2024).set_index("building_subtype")
    assert table.loc["Office", 2022] == pytest.approx(80.0)
    assert table.loc["Office", "change"] == pytest.approx(-8.0)
    assert table.loc["Office", "percent_change"] == pytest.approx(-10.0)
    assert pd.isna(table.loc["Hotel", "change"])


@pytest.mark.parametrize(
    ("row_count", "expected"), [("≤5", 0), ("6-29", 6), ("10,000-49,999", 10000), ("100,000+", 100000), ("2,500-9,999", 2500)]
)
def test_row_count_lower_bound(row_count, expected):
    assert comparison.row_count_lower_bound(row_count) == expected
