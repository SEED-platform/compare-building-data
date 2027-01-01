from pathlib import Path

import pandas as pd
import pytest
import requests

from compare_building_data import espm


def fake_results(group_by_label="Office"):
    """Rows shaped like a Data Explorer response grouped by property type, then by climate zone"""
    return [
        {
            "group": "All",
            "rowCount": "100,000+",
            "median": 57.1,
            "mean": 80.2,
            "fifthPercentile": 10.0,
            "twentyFifthPercentile": 35.0,
            "seventyFifthPercentile": 90.0,
            "ninetyFifthPercentile": 250.0,
            "__typename": "Result",
        },
        {
            "group": f"{group_by_label} + 4A Mixed-Humid",
            "rowCount": "1,000-2,499",
            "median": 60.5,
            "mean": 70.0,
            "fifthPercentile": 20.0,
            "twentyFifthPercentile": 40.0,
            "seventyFifthPercentile": 80.0,
            "ninetyFifthPercentile": 120.0,
            "__typename": "Result",
        },
        {
            "group": f"{group_by_label} + 7 Very Cold",
            "rowCount": "≤5",
            "median": -1,
            "mean": -1,
            "fifthPercentile": -1,
            "twentyFifthPercentile": -1,
            "seventyFifthPercentile": -1,
            "ninetyFifthPercentile": -1,
            "__typename": "Result",
        },
    ]


def test_camel_to_snake():
    assert espm.camel_to_snake("twentyFifthPercentile") == "twenty_fifth_percentile"
    assert espm.camel_to_snake("rowCount") == "row_count"
    assert espm.camel_to_snake("median") == "median"


def test_filter_values_all_means_no_filter():
    assert espm.filter_values("All") == []
    assert espm.filter_values("40-48") == ["40-48"]


def test_build_query_defaults_and_filters():
    query = espm.build_energystar_query(year_reported=2022, group_by="ptCategory", then_by="climateZone", gfa_groups=["1,000 - 4,999"])
    variables = query["variables"]
    assert query["operationName"] == "GetResults"
    assert variables["yearReported"] == 2022
    assert variables["groupBy"] == "ptCategory"
    assert variables["thenBy"] == "climateZone"
    assert variables["gfaGroups"] == ["1,000 - 4,999"]
    assert variables["yearBuiltGroups"] == []
    assert variables["weeklyHoursGroup"] == []
    assert "isEnergyStarCertified" not in variables
    assert all(variables[key] is True for key in ("withMean", "withMedian", "withFifthPercentile", "withNinetyFifthPercentile"))


def test_build_query_without_then_by():
    assert "thenBy" not in espm.build_energystar_query()["variables"]


def test_pull_sends_one_query_per_combination_and_records_filters():
    sent = []

    def fake_query(query):
        sent.append(query["variables"])
        return fake_results()

    data = espm.pull_energystar_data(
        2024,
        "ptSubcategory",
        year_built_groups=["All", "2000-2009"],
        weekly_hours_groups=["All"],
        gfa_groups=["All", "1,000 - 4,999", "1,000,000+"],
        query_fn=fake_query,
        verbose=False,
    )

    assert len(sent) == 6
    # "All" is sent as no filter, other groups as a one item list
    assert {tuple(v["yearBuiltGroups"]) for v in sent} == {(), ("2000-2009",)}
    assert {tuple(v["weeklyHoursGroup"]) for v in sent} == {()}
    assert {tuple(v["gfaGroups"]) for v in sent} == {(), ("1,000 - 4,999",), ("1,000,000+",)}
    assert all(v["thenBy"] == "climateZone" and v["yearReported"] == 2024 for v in sent)
    assert len(data) == 6 * 3
    assert set(data["year_reported"]) == {2024}
    assert set(data["gfa"]) == {"All", "1,000 - 4,999", "1,000,000+"}


def test_clean_splits_groups_and_masks_suppressed_values():
    raw = pd.json_normalize(fake_results()).assign(year_reported=2024, year_built="All", weekly_hours="All", gfa="All")
    data = espm.clean_energystar_data(raw)

    assert list(data.columns) == espm.FILTER_COLUMNS + espm.STAT_COLUMNS + espm.TRAILING_COLUMNS
    overall = data[data["building_subtype"] == "All"].iloc[0]
    assert overall["climate_zone"] == "All"
    assert overall["climate_zone_description"] == "All"

    office = data[(data["building_subtype"] == "Office") & (data["climate_zone"] == "4A")].iloc[0]
    assert office["climate_zone_description"] == "Mixed-Humid"
    assert office["median"] == pytest.approx(60.5)
    assert office["row_count"] == "1,000-2,499"

    suppressed = data[data["climate_zone"] == "7"].iloc[0]
    assert suppressed["climate_zone_description"] == "Very Cold"
    assert suppressed[espm.STAT_COLUMNS].isna().all()
    assert not (data[espm.STAT_COLUMNS] == -1).any().any()


def test_clean_handles_only_the_overall_row():
    raw = pd.json_normalize(fake_results()[:1]).assign(year_reported=2025, year_built="All", weekly_hours="All", gfa="All")
    data = espm.clean_energystar_data(raw)
    assert len(data) == 1
    assert data.loc[0, "climate_zone"] == "All"


def test_query_returns_results_and_retries(mocker):
    good = mocker.Mock()
    good.json.return_value = {"data": {"getResults": {"results": fake_results()}}}
    post = mocker.patch("compare_building_data.espm.requests.post", side_effect=[requests.ConnectionError("boom"), good])
    mocker.patch("compare_building_data.espm.time.sleep")

    assert espm.query_energystar_graphql(espm.build_energystar_query()) == fake_results()
    assert post.call_count == 2
    assert post.call_args.args[0] == espm.GRAPHQL_URL


def test_query_raises_on_graphql_errors(mocker):
    bad = mocker.Mock()
    bad.json.return_value = {"errors": [{"message": "argument withMean is required"}]}
    mocker.patch("compare_building_data.espm.requests.post", return_value=bad)
    mocker.patch("compare_building_data.espm.time.sleep")

    with pytest.raises(RuntimeError, match="failed after 2 attempts"):
        espm.query_energystar_graphql({}, retries=2)


def test_output_path():
    assert espm.output_path(Path("data"), "ptCategory", 2024) == Path("data/energystar_site_eui_by_category_2024.csv")
    assert espm.output_path(Path("data"), "ptSubcategory", 2022).name == "energystar_site_eui_by_subcategory_2022.csv"


def test_load_and_report_format(tmp_path):
    raw = pd.json_normalize(fake_results()).assign(year_reported=2024, year_built="All", weekly_hours="All", gfa="All")
    filtered = raw.assign(gfa="1,000 - 4,999")
    path = tmp_path / "espm.csv"
    espm.clean_energystar_data(pd.concat([raw, filtered])).to_csv(path, index=False)

    data = espm.load_espm_csv(path)
    assert len(data) == 3
    assert set(data["gfa"]) == {"All"}
    assert len(espm.load_espm_csv(path, all_filters=False)) == 6

    report = espm.to_report_format(data)
    assert set(report["ClimateZone"]) == {"All Selected Climate Zones", "4A Mixed-Humid", "7 Very Cold"}
    assert "All Selected Property Type Subcategories" in set(report["PropertyTypeSubcategory"])
    office = report[report["ClimateZone"] == "4A Mixed-Humid"].iloc[0]
    assert office["Median"] == pytest.approx(60.5)
    assert office["PropertyCount"] == "1,000-2,499"
