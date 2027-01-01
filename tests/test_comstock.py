import pandas as pd
import pytest

from compare_building_data import comstock


def county_rows():
    return pd.DataFrame(
        {
            "bldg_id": [1, 1, 2],
            "weight": [0.5, 1.5, 2.0],
            "in.comstock_building_type": ["SmallOffice", "SmallOffice", "Warehouse"],
            "in.state": ["CO", "CO", "DE"],
            "in.county_name": ["CO, Pitkin County", "CO, Eagle County", "DE, Kent County"],
            "in.ashrae_iecc_climate_zone_2006": ["7", "6B", "4A"],
            "in.as_simulated_ashrae_iecc_climate_zone_2006": ["7", "7", "4A"],
            "out.site_energy.total.energy_consumption_intensity..kwh_per_ft2": [20.0, 20.0, 10.0],
        }
    )


def test_one_row_per_building():
    buildings = comstock.one_row_per_building(county_rows())
    assert buildings["bldg_id"].tolist() == [1, 2]
    assert buildings["weight"].tolist() == [2.0, 2.0]
    # the as-simulated zone, not the county zone of the first row
    assert buildings["in.as_simulated_ashrae_iecc_climate_zone_2006"].tolist() == ["7", "4A"]
    assert buildings["EUI_kBTUft2"].tolist() == pytest.approx([68.24, 34.12])
    assert "in.county_name" not in buildings.columns


def test_add_eui_kbtu():
    rows = comstock.add_eui_kbtu(county_rows())
    assert rows["EUI_kBTUft2"].tolist() == pytest.approx([68.24, 68.24, 34.12])
