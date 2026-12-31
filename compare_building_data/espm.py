"""Pull and clean ENERGY STAR Portfolio Manager (ESPM) Data Explorer results.

Data Explorer publishes aggregated site EUI statistics for properties that benchmark in Portfolio Manager:
https://portfoliomanager.energystar.gov/dataExplorer/
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import requests

GRAPHQL_URL = "https://portfoliomanager.energystar.gov/dataExplorer/graphql"

# "All" is listed first. It means "do not filter on this field".
YEAR_BUILT_GROUPS = ["All", "2000-2009", "1946-1959", "1960-1979", "1980-1999", "2010 and after", "Before 1946"]
WEEKLY_HOURS_GROUPS = ["All", "Fewer than 40", "48.01 - 60", "60.01 - 84", "84.01-167", "40-48", "Open Continuously"]
GFA_GROUPS = [
    "All",
    "1,000 - 4,999",
    "5,000 - 9,999",
    "10,000 - 24,999",
    "25,000 - 49,999",
    "50,000 - 99,999",
    "100,000 - 199,999",
    "200,000 - 499,999",
    "500,000 - 999,999",
    "1,000,000+",
]

# Data Explorer grouping -> name used in the output file
GROUP_BYS = {"ptCategory": "category", "ptSubcategory": "subcategory"}

STAT_COLUMNS = ["fifth_percentile", "twenty_fifth_percentile", "median", "mean", "seventy_fifth_percentile", "ninety_fifth_percentile"]
FILTER_COLUMNS = ["building_subtype", "climate_zone", "year_built", "weekly_hours", "gfa"]
TRAILING_COLUMNS = ["climate_zone_description", "year_reported", "row_count"]

GRAPHQL_QUERY = """query GetResults($metric: Metric!, $yearReported: Int!, $groupBy: Grouping!, $thenBy: Grouping, $stateProvinceNames: [String], $counties: [String], $yearBuiltGroups: [String], $gfaGroups: [String], $gfaGroup2s: [String], $csa_city: [String], $csa_area: [String], $climateZone: [String], $isEnergyStarCertified: Boolean, $workerDensityGroups: [String], $weeklyHoursGroup: [String], $ptCategories: [String], $ptSubcategories: [String], $withMean: Boolean!, $withMedian: Boolean!, $withFifthPercentile: Boolean!, $withTwentyFifthPercentile: Boolean!, $withSeventyFifthPercentile: Boolean!, $withNinetyFifthPercentile: Boolean!) {
  getResults(
    metric: $metric
    yearReported: $yearReported
    groupBy: $groupBy
    thenBy: $thenBy
    stateProvinceNames: $stateProvinceNames
    counties: $counties
    yearBuiltGroups: $yearBuiltGroups
    gfaGroups: $gfaGroups
    gfaGroup2s: $gfaGroup2s
    csa_city: $csa_city
    csa_area: $csa_area
    climateZone: $climateZone
    isEnergyStarCertified: $isEnergyStarCertified
    workerDensityGroups: $workerDensityGroups
    weeklyHoursGroup: $weeklyHoursGroup
    ptCategories: $ptCategories
    ptSubcategories: $ptSubcategories
    withMean: $withMean
    withMedian: $withMedian
    withFifthPercentile: $withFifthPercentile
    withTwentyFifthPercentile: $withTwentyFifthPercentile
    withSeventyFifthPercentile: $withSeventyFifthPercentile
    withNinetyFifthPercentile: $withNinetyFifthPercentile
  ) {
    results {
      group
      rowCount
      median @include(if: $withMedian)
      mean @include(if: $withMean)
      fifthPercentile @include(if: $withFifthPercentile)
      twentyFifthPercentile @include(if: $withTwentyFifthPercentile)
      seventyFifthPercentile @include(if: $withSeventyFifthPercentile)
      ninetyFifthPercentile @include(if: $withNinetyFifthPercentile)
      __typename
    }
    count
    __typename
  }
}"""


def camel_to_snake(name: str) -> str:
    """Convert lowerCamelCase to snake_case, e.g. twentyFifthPercentile -> twenty_fifth_percentile"""
    s1 = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", name)
    s2 = re.sub("([a-z0-9])([A-Z])", r"\1_\2", s1)
    return s2.lower()


def filter_values(group: str) -> list[str]:
    """Return the Data Explorer filter list for one group. "All" means no filter (an empty list).

    Listing every range instead of sending an empty list is not the same: properties without a value
    (e.g. no weekly hours, or smaller than 1,000 sq. ft.) would be dropped.
    """
    return [] if group == "All" else [group]


def build_energystar_query(
    metric: str = "siteEui",
    year_reported: int = 2024,
    group_by: str = "ptSubcategory",
    *,
    then_by: str | None = None,
    state_province_names: list[str] | None = None,
    counties: list[str] | None = None,
    year_built_groups: list[str] | None = None,
    gfa_groups: list[str] | None = None,
    gfa_group2s: list[str] | None = None,
    worker_density_groups: list[str] | None = None,
    weekly_hours_group: list[str] | None = None,
    climate_zone: list[str] | None = None,
    csa_city: list[str] | None = None,
    csa_area: list[str] | None = None,
    pt_categories: list[str] | None = None,
    pt_subcategories: list[str] | None = None,
    is_energy_star_certified: bool | None = None,
    with_mean: bool = True,
    with_median: bool = True,
    with_fifth_percentile: bool = True,
    with_twenty_fifth_percentile: bool = True,
    with_seventy_fifth_percentile: bool = True,
    with_ninety_fifth_percentile: bool = True,
) -> dict[str, Any]:
    """Build a Data Explorer GraphQL request. An empty or missing filter list means no filter.

    Args:
        metric: The metric to query (siteEui, sourceEui, energyStarScore, etc.)
        year_reported: The year of energy use to query
        group_by: How to group the results (ptCategory, ptSubcategory, climateZone, gfaGroup, etc.)
        then_by: Optional secondary grouping
        year_built_groups: Year built ranges like ["2000-2009", "1946-1959"]
        weekly_hours_group: Operating hours ranges like ["48.01 - 60", "40-48"]
        climate_zone: Climate zones to filter by
        pt_subcategories: Property subcategories to filter by
        with_*: Which statistics to include in the results

    Returns:
        dict: The request body (operationName, variables, query)
    """
    variables: dict[str, Any] = {
        "metric": metric,
        "yearReported": year_reported,
        "groupBy": group_by,
        "stateProvinceNames": state_province_names or [],
        "counties": counties or [],
        "yearBuiltGroups": year_built_groups or [],
        "gfaGroups": gfa_groups or [],
        "gfaGroup2s": gfa_group2s or [],
        "workerDensityGroups": worker_density_groups or [],
        "weeklyHoursGroup": weekly_hours_group or [],
        "climateZone": climate_zone or [],
        "csa_city": csa_city or [],
        "csa_area": csa_area or [],
        "ptSubcategories": pt_subcategories or [],
        "ptCategories": pt_categories or [],
        "withMean": with_mean,
        "withMedian": with_median,
        "withFifthPercentile": with_fifth_percentile,
        "withTwentyFifthPercentile": with_twenty_fifth_percentile,
        "withSeventyFifthPercentile": with_seventy_fifth_percentile,
        "withNinetyFifthPercentile": with_ninety_fifth_percentile,
    }
    if then_by is not None:
        variables["thenBy"] = then_by
    if is_energy_star_certified is not None:
        variables["isEnergyStarCertified"] = is_energy_star_certified

    return {"operationName": "GetResults", "variables": variables, "query": GRAPHQL_QUERY}


def query_energystar_graphql(graphql_query: dict[str, Any], retries: int = 5, timeout: int = 60) -> list[dict[str, Any]]:
    """Send a request to Data Explorer and return the result rows.

    Retries with a growing wait (5, 10, 20, 40 seconds) so a brief network outage does not stop a long pull. Raises if every attempt fails.
    """
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.post(GRAPHQL_URL, headers=headers, json=graphql_query, timeout=timeout)
            response.raise_for_status()
            body = response.json()
            if body.get("errors"):
                msg = f"Data Explorer returned errors: {body['errors']}"
                raise RuntimeError(msg)
            return body["data"]["getResults"]["results"]
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as e:
            last_error = e
            if attempt < retries - 1:
                time.sleep(5 * 2**attempt)
    msg = f"Data Explorer query failed after {retries} attempts"
    raise RuntimeError(msg) from last_error


def pull_energystar_data(
    year_reported: int,
    group_by: str,
    metric: str = "siteEui",
    *,
    year_built_groups: list[str] = YEAR_BUILT_GROUPS,
    weekly_hours_groups: list[str] = WEEKLY_HOURS_GROUPS,
    gfa_groups: list[str] = GFA_GROUPS,
    query_fn: Callable[[dict[str, Any]], list[dict[str, Any]]] = query_energystar_graphql,
    verbose: bool = True,
) -> pd.DataFrame:
    """Pull every year built / weekly hours / floor area combination for one reporting year, by climate zone."""
    frames = []
    for year_built in year_built_groups:
        for weekly_hours in weekly_hours_groups:
            for gfa in gfa_groups:
                if verbose:
                    print(f"Querying {year_reported} {group_by}: year_built={year_built}, weekly_hours={weekly_hours}, gfa={gfa}")
                query = build_energystar_query(
                    metric=metric,
                    year_reported=year_reported,
                    group_by=group_by,
                    then_by="climateZone",
                    year_built_groups=filter_values(year_built),
                    weekly_hours_group=filter_values(weekly_hours),
                    gfa_groups=filter_values(gfa),
                )
                data = pd.json_normalize(query_fn(query))
                data["year_reported"] = year_reported
                data["year_built"] = year_built
                data["weekly_hours"] = weekly_hours
                data["gfa"] = gfa
                frames.append(data)
    return pd.concat(frames, ignore_index=True)


def clean_energystar_data(raw: pd.DataFrame) -> pd.DataFrame:
    """Split the "<property type> + <climate zone>" group, use snake_case names, and order and sort the columns.

    Data Explorer returns -1 for statistics it suppresses (5 or fewer properties); those become missing values.
    """
    data = raw.drop(columns=["__typename"], errors="ignore").copy()

    # "Office + 4A Mixed-Humid" -> building_subtype "Office", climate_zone "4A", climate_zone_description "Mixed-Humid"
    parts = data["group"].str.split(r"\s*\+\s*", n=1, expand=True).reindex(columns=[0, 1])
    zone = parts[1].astype("string").str.split(" ", n=1, expand=True).reindex(columns=[0, 1])
    data["building_subtype"] = parts[0]
    data["climate_zone"] = zone[0].fillna("All")
    data["climate_zone_description"] = zone[1].fillna("All")
    # the overall "All" row has no climate zone breakdown
    data.loc[data["building_subtype"] == "All", ["climate_zone", "climate_zone_description"]] = "All"
    data = data.drop(columns=["group"])
    data.columns = [camel_to_snake(col) for col in data.columns]

    stats = [col for col in STAT_COLUMNS if col in data.columns]
    data[stats] = data[stats].astype(float).mask(data[stats] == -1)

    data = data[FILTER_COLUMNS + stats + TRAILING_COLUMNS]
    return data.sort_values(by=FILTER_COLUMNS).reset_index(drop=True)


def output_path(espm_path: Path, group_by: str, year_reported: int) -> Path:
    """Location of the CSV for one grouping and reporting year"""
    return Path(espm_path) / f"energystar_site_eui_by_{GROUP_BYS[group_by]}_{year_reported}.csv"


def load_espm_csv(path: Path, *, all_filters: bool = True) -> pd.DataFrame:
    """Read a pulled CSV. With all_filters, keep only the rows not filtered by year built, weekly hours, or floor area."""
    data = pd.read_csv(path, dtype={"climate_zone": str})
    if all_filters:
        data = data[(data["year_built"] == "All") & (data["weekly_hours"] == "All") & (data["gfa"] == "All")].reset_index(drop=True)
    return data


def to_report_format(data: pd.DataFrame) -> pd.DataFrame:
    """Rename the columns to match the Data Explorer "Report" spreadsheet export used by the analysis notebook.

    ClimateZone becomes e.g. "4A Mixed-Humid", or "All Selected Climate Zones" for property type totals.
    """
    out = pd.DataFrame(
        {
            "PropertyTypeSubcategory": data["building_subtype"].replace({"All": "All Selected Property Type Subcategories"}),
            "ClimateZone": (data["climate_zone"] + " " + data["climate_zone_description"]).where(
                data["climate_zone"] != "All", "All Selected Climate Zones"
            ),
            "FifthPercentile": data["fifth_percentile"],
            "TwentyFifthPercentile": data["twenty_fifth_percentile"],
            "Median": data["median"],
            "Mean": data["mean"],
            "SeventyFifthPercentile": data["seventy_fifth_percentile"],
            "NinetyFifthPercentile": data["ninety_fifth_percentile"],
            "PropertyCount": data["row_count"],
        }
    )
    return out.reset_index(drop=True)
