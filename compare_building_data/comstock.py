"""ComStock metadata columns used by the analysis, and collapsing the 2025 county rows to one row per building.

The 2025 ComStock releases publish metadata per state and county. A simulated building is split across every county it
represents, one row per county, each with part of the building's ``weight``. All of a building's rows share the same
results and as-simulated climate zone; only the state, county, county climate zone, and weight differ. Counting every row
would count a building once for each county it represents, so the comparison uses ``one_row_per_building``.
"""

from __future__ import annotations

import pandas as pd

BUILDING_ID = "bldg_id"
WEIGHT = "weight"
BUILDING_TYPE = "in.comstock_building_type"
STATE = "in.state"
COUNTY = "in.county_name"
# Climate zone of the county a row is allocated to
COUNTY_CLIMATE_ZONE = "in.ashrae_iecc_climate_zone_2006"
# Climate zone the building was simulated in; the same on all of a building's rows
CLIMATE_ZONE = "in.as_simulated_ashrae_iecc_climate_zone_2006"
SITE_EUI_KWH_FT2 = "out.site_energy.total.energy_consumption_intensity..kwh_per_ft2"

# Columns to pass to ComStockProcessor.process_metadata(columns=...)
COLUMNS = [BUILDING_ID, WEIGHT, BUILDING_TYPE, STATE, COUNTY, COUNTY_CLIMATE_ZONE, CLIMATE_ZONE, SITE_EUI_KWH_FT2]

# Columns that are the same on every row of a building
BUILDING_COLUMNS = [BUILDING_TYPE, CLIMATE_ZONE, SITE_EUI_KWH_FT2]

KWH_TO_KBTU = 3.412


def add_eui_kbtu(meta_df: pd.DataFrame) -> pd.DataFrame:
    """Add ``EUI_kBTUft2``, site EUI in kBtu/ft2."""
    meta_df["EUI_kBTUft2"] = meta_df[SITE_EUI_KWH_FT2] * KWH_TO_KBTU
    return meta_df


def one_row_per_building(meta_df: pd.DataFrame) -> pd.DataFrame:
    """Collapse the county rows to one row per simulated building.

    Keeps the columns that do not vary between a building's rows, sums ``weight``, and adds ``EUI_kBTUft2``. State and county
    are dropped because a building can represent several.
    """
    buildings = meta_df.groupby(BUILDING_ID, as_index=False, sort=True).agg(
        {column: "first" for column in BUILDING_COLUMNS} | {WEIGHT: "sum"}
    )
    buildings[CLIMATE_ZONE] = buildings[CLIMATE_ZONE].astype(str)
    return add_eui_kbtu(buildings)
