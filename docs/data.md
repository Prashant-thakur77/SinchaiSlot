# Data and labels

| Data | Source | Label |
|---|---|---|
| Hourly irradiance, temperature, humidity, wind, rain, Samastipur 2016-2025 | NASA POWER (`services/data/snapshots/nasa_power_hourly.parquet`) | REAL |
| Archived NWP forecasts (ECMWF IFS 0.25, GFS, ICON), 2022-2025 | Open-Meteo historical forecast API (`open_meteo_forecasts.parquet`) | REAL |
| Day-ahead forecasts of the same three services and the sunlight then seen by satellite, 2025 to November 2026 | Open-Meteo previous-runs and satellite APIs (`day_ahead_history.parquet`, `make sky`) | REAL |
| Today's forecast and the last 30 days on the home page | the same APIs, asked once an hour by `services/api/sinchai_api/sky.py`; water from our pump model | REAL sky, MODEL water |
| Crop coefficients, stage lengths, soil water | FAO-56 tables | PUBLISHED |
| Prices, emission factor, capex, subsidy rules, context statistics | constants.yaml with source URLs | PUBLISHED |
| Pump, PV derate, village loads, tariffs, budget depth | constants.yaml `kind: assumption` | ASSUMPTION |
| Seven shared solar pumps in Samastipur, 2017-18: land, buyers, hours sold | Field paper (constants.yaml, `field_pumps`) | PUBLISHED |
| Villages of the yearly comparison: one for each of those pumps, plot sizes and crops drawn | `services/sim/sinchai_sim/field.py` | SIMULATED on published logs |
| The demo village on the website (three pumps, about 50 households each, made-up names), bookings | `services/sim/sinchai_sim/village.py` | SIMULATED |
| Drive and pump telemetry | Altivar model on the verified register map | SIMULATED |
| Receipts before the demo day | the planner run on the demo village over the real weather of the year before 24 February 2024 | SIMULATED |
| Agent eval utterances | written for the eval (dev/test split) | SAMPLE |

One number of the yearly comparison is fitted: 33% of the waterings that the buyers' fields need are asked for at the solar pump
(`reports/field_check.json`). The crops need about three times the water that the seven pumps sold; the rest is skipped, rained off or bought from
another pump. The share is set so that the seven simulated pumps together sell the hours in the seven logs, and is the same for every way of selling.
Shown beside the cap, all waterings together come to more than twice what the ground can give (`every_watering_mm` in `reports/proof.json`).

Who rents land is drawn at random, without a link to the size of the field, the crop, the cash or the distance. So tenants and owners fare
alike in the simulation by design, and that is no finding about tenants.

Crops that are missing: winter maize, tobacco and mustard, all grown in Samastipur. A caller with another crop hears that
one watering costs the same for every crop, and the operator corrects the list.

Forecast training 2022-2023, held-out testing 2024-2025 (docs/decisions/0002). The day forecast on the home page is fitted on 2025 and tested
on January to November 2026 (`services/data/snapshots/day_water_model.json`). Field geometry in the
The map of the village is a schematic mosaic, not surveyed boundaries.

## Sentinel-2 crop-calendar map (REAL imagery, DERIVED classes)

`services/data/sinchai_data/sentinel.py` (run `env -u VIRTUAL_ENV uv run python -m sinchai_data.sentinel`;
`--offline` reclassifies the committed stack without network; `--lat/--lon` re-centres the AOI).

| Item | Detail |
|---|---|
| Imagery | Sentinel-2 L2A, Earth Search STAC v1, collection `sentinel-2-c1-l2a`, tile MGRS 45RUJ, public COGs read by HTTP range requests (no key) |
| AOI | 2.5 x 2.5 km centred on `map_lat`/`map_lon` (25.983 N, 85.712 E), UTM 45N, 10 m grid (250 x 250 px) |
| Period | 2024-06-01 to 2025-05-31: 64 candidate dates, 30 used (7 clear looks in the Aug-Oct kharif peak window, 8 in the Dec 15-Mar 15 rabi window) |
| Mask | SCL classes 4, 5, 6 kept; a scene is used when at least 60 % of the AOI is clear; outside the monsoon the clearest scene per 10 days |
| Classes | Phenology rules on per-pixel NDVI (kharif peak, rabi peak, inter-season trough, whole-year percentiles) plus median NDWI for water; rules and thresholds are written into the snapshot JSON |
| Validation | **Not validated against field labels.** No ground-truth crop labels are available offline, and no citable district crop-area table was found to compare against |

Files:

| File | Content | Label |
|---|---|---|
| `services/data/snapshots/s2_ndvi_stack.npz` | NDVI stack (int16, x1e4, -32768 = masked), dates, scene ids, UTM bounds, median NDWI | REAL (derived index) |
| `services/data/snapshots/s2_crop_shares.json` | class shares and hectares, scene list with tile cloud % and AOI clear %, method, crop-mix mapping | DERIVED |
| `apps/web/public/basemap/samastipur_s2_truecolor.png` + `.json` | true colour (B04/B03/B02) of 2025-01-26, warped to lon/lat; bounds in the JSON | REAL |
| `apps/web/public/basemap/samastipur_s2_crops.png` + `.json` | class overlay (transparent background) with legend and bounds | DERIVED |

Class shares of the square (2024-25): two crops a year 72.6 %, orchard and trees 14.3 %, fallow or built-up 1.4 %, one crop
only 0.5 %, other or mixed 11.2 %.

**Two points on the map.** The sun and the weather belong to `site_lat`/`site_lon`, Samastipur town: one cell of the weather grid
is 50 km wide or more. The made-up pumps and fields are drawn on farmland about 4 km east of Pusa. That is a picture of the kind of
place we mean. No pump stands there, and it is not our choice of site.

**Plugging into the village.** `crop_mix_from_s2()` returns `crop_mix_rabi` and `crop_mix_kharif`
with the same keys as constants.yaml. Cropland is kharif-only + rabi-only + double-cropped pixels; a
plot is fallow in a season when it carried no crop then. NDVI cannot split wheat from potato, so the
rabi crop share is divided in the existing 0.65 : 0.20 ratio. `village.py` is unchanged; to use it,
the generator would read `crop_mix_from_s2()["crop_mix_rabi"]` (and kharif) instead of
`C.get("crop_mix_rabi")`. There is no zaid mapping. See docs/decisions/0006.
