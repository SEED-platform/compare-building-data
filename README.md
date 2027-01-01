# Compare Building Data

How much energy does a typical commercial building use? The answer depends on where you look. This project puts four
well-known sources side by side, by climate zone and building type, so you can see where they agree and where they differ.

The common measure is **site energy use intensity (EUI)**: the energy a building uses in a year divided by its floor area, in
kBtu per square foot. Lower is more efficient.

| Source | What it is | Year used |
| --- | --- | --- |
| [ComStock](https://comstock.nlr.gov/) | NLR's computer models of the U.S. commercial building stock | 2025 release 3 (2018 weather) |
| [CBECS](https://www.eia.gov/consumption/commercial/) | EIA survey of a sample of U.S. commercial buildings | 2018 |
| [ENERGY STAR Portfolio Manager (ESPM)](https://portfoliomanager.energystar.gov/dataExplorer/) | Reported energy use from buildings that benchmark, via Data Explorer | 2024 (2022 and 2023 also pulled) |
| [ASHRAE Standard 100](https://www.ashrae.org/technical-resources/bookstore/standard-100) | Energy efficiency standard for existing buildings, with EUI targets | 2024 |

## Results

- `figures/all_buildings_cz*.png` and `figures/office_and_retail_buildings_cz*.png`: one chart per climate zone comparing the four
  sources for all buildings, and for offices and retail.
- `figures/espm_trends/`: how ENERGY STAR site EUI changed from 2022 to 2024, overall, by property type, and by climate zone.

A few things to keep in mind when reading them:

- The sources measure different things. ComStock is modeled, CBECS is a survey sample, and ESPM covers only buildings whose owners
  chose (or were required) to benchmark. A different set of buildings reports to ESPM each year.
- CBECS groups climate zones into five broad regions, so its values cover several ASHRAE climate zones at once.
- The ESPM value for a climate zone is the average of each property type's percentile, so every property type counts the same
  regardless of how many buildings it has.
- CBECS and ComStock percentiles are calculated from the individual buildings without their sample weights.
- ComStock publishes each simulated building once for every county it represents. The comparison counts each building once,
  in the climate zone it was simulated in (`in.as_simulated_ashrae_iecc_climate_zone_2006`).

## What is in this repository

| Path | Purpose |
| --- | --- |
| `1_pull_data.ipynb` | Downloads ESPM Data Explorer statistics into `datasets/espm/`, one CSV per year and grouping |
| `2_analysis.ipynb` | Loads all four sources and draws the climate zone comparison charts |
| `3_espm_year_comparison.ipynb` | Compares the 2022, 2023, and 2024 ESPM data |
| `compare_building_data/` | Python code shared by the notebooks |
| `datasets/` | Input data (ComStock is downloaded on first run and is not committed) |
| `figures/` | Charts written by the notebooks |
| `tests/` | Automated checks of the code and of the ESPM CSVs |

## Running it

You need Python 3.12 and [Poetry](https://python-poetry.org/). ComStock data is downloaded with
[building-energy-profiles](https://github.com/NatLabRockies/building-energy-profiles), which is not on PyPI. Poetry installs it
from GitHub at the commit pinned in `pyproject.toml`:

```bash
pip install poetry
poetry install
```

Then open the notebooks in Jupyter (`poetry run jupyter lab`) and run them in order:

1. `1_pull_data.ipynb` only when you want fresh ESPM data. A full pull takes about an hour. The committed CSVs are enough otherwise.
2. `2_analysis.ipynb` writes the comparison charts. The first run downloads the ComStock metadata columns it needs for every
   state and county, about 100 MB in roughly 3 minutes, to `datasets/comstock/raw_metadata/`. It also writes a combined 0.7 GB
   CSV to `datasets/comstock/`. Later runs reuse those files. Set `comstock_release` in the first cell to use another ComStock release (`release_1`, `release_2`, or `release_3`), and
   `espm_year` to compare against a different ESPM year.
3. `3_espm_year_comparison.ipynb` writes the year over year charts. It only needs the ESPM CSVs and runs in seconds.

## Development

```bash
poetry run pytest                   # tests
poetry run pre-commit run --all-files   # formatting, linting, and stripping notebook outputs
```

Run `pre-commit` before committing so notebooks are committed without outputs and diff cleanly.

## Releasing

Run `2_analysis.ipynb` to completion, then build the PDF and attach `compare_building_data.pdf` to the GitHub release:

```bash
poetry run jupyter nbconvert --to pdf --execute 2_analysis.ipynb --output compare_building_data.pdf
```
