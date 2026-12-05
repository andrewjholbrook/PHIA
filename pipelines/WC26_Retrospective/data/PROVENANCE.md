# Provenance log

One line per file written by the pipeline (script, timestamp, shape, note). Regenerated in full by `run_all.sh`.

| file | script | written | rows x cols | note |
|---|---|---|---|---|
| `data/interim/airports.csv` | `01_build_airport_table.py` | 2026-11-10 12:35 | 4087 x 16 | airport reference: OurAirports primary, OpenFlights fill, ISO3 via country_codes |
| `data/interim/t100_segments_monthly.csv` | `02_build_flows.py` | 2026-11-10 12:36 | 82004 x 7 | BTS T-100 segment passengers by origin x dest x month, year=2026 |
| `data/processed/socal_direct_inbound.csv` | `02_build_flows.py` | 2026-11-10 12:36 | 2629 x 16 | non-stop passengers into the seven SoCal airports by origin airport and month |
| `data/processed/socal_inbound_summary.csv` | `02_build_flows.py` | 2026-11-10 12:36 | 53 x 3 | summary totals |
| `data/processed/measles_monthly.csv` | `03_build_measles_series.py` | 2026-11-10 12:36 | 7782 x 6 | WHO monthly measles cases, zero-filled within span |
| `data/processed/measles_cumulative.csv` | `03_build_measles_series.py` | 2026-11-10 12:36 | 7782 x 4 | cumulative since 2023-01; engine input |
| `data/processed/measles_series_meta.csv` | `03_build_measles_series.py` | 2026-11-10 12:36 | 190 x 11 | per-country span and totals |
| `data/interim/country_covariates.csv` | `03_build_measles_series.py` | 2026-11-10 12:36 | 193 x 11 | World Bank population / GDP, latest year |
| `data/processed/subnational_shares.csv` | `03_build_measles_series.py` | 2026-11-10 12:36 | 17 x 19 | state shares of national cases with denominators |
| `data/processed/wastewater_samples.csv.gz` | `03b_wastewater_signal.py` | 2026-11-10 12:36 | 36935 x 20 | HSOC measles wastewater samples with detection flag |
| `data/processed/wastewater_state_monthly.csv` | `03b_wastewater_signal.py` | 2026-11-10 12:36 | 392 x 17 | state x issue month detection rates and allocation |
| `data/processed/wastewater_state_shares.csv` | `03b_wastewater_signal.py` | 2026-11-10 12:36 | 392 x 12 | wastewater allocation in the subnational_shares schema |
| `data/processed/wastewater_la_county.csv` | `03b_wastewater_signal.py` | 2026-11-10 12:36 | 291 x 20 | Los Angeles County sewershed samples |
| `data/processed/wastewater_weekly.csv` | `03b_wastewater_signal.py` | 2026-11-10 12:36 | 124 x 6 | weekly detection rates |
| `data/processed/forecast_skill.csv` | `05_run_forecasts.py` | 2026-11-10 12:50 | 96 x 14 | model x horizon skill over resolved forecasts |
| `data/processed/champion_shares.csv` | `05_run_forecasts.py` | 2026-11-10 12:50 | 72 x 3 | share of issues at which each model was champion |
| `data/processed/forecast_scenarios.csv` | `05_run_forecasts.py` | 2026-11-10 12:50 | 378 x 23 | decision forecasts (Median of all 24) at the two scenario issue months |
| `data/processed/network_edges_wc26.csv` | `06_network_wc26.py` | 2026-11-10 12:50 | 44662 x 4 | segment weights, T-100 months [6] |
| `data/processed/effective_distance_wc26.csv` | `06_network_wc26.py` | 2026-11-10 12:50 | 3663 x 4 | effective distance to the SoCal super-node, World Cup network |
| `data/processed/flows_wc26.csv` | `06_network_wc26.py` | 2026-11-10 12:50 | 2019 x 10 | attributed passengers into SoCal, World Cup month scaled to window |
| `data/processed/flows_monthly_attributed.csv` | `06_network_wc26.py` | 2026-11-10 12:50 | 11768 x 7 | one-stop attribution of passengers into SoCal for every T-100 month |
| `data/processed/gravity_fit.csv` | `07_scenario_la28.py` | 2026-11-10 12:50 | 13 x 4 | gravity coefficients (se, p), r2, n, Games-calibrated distance elasticity; paris rows: coef = Games-model share, se = observed share, p = LA-model share |
| `data/processed/la28_country_uplift.csv` | `07_scenario_la28.py` | 2026-11-10 12:50 | 207 x 12 | gravity-model allocation of LA28 international visitors |
| `data/processed/network_edges_la28.csv` | `07_scenario_la28.py` | 2026-11-10 12:50 | 44662 x 4 | baseline x growth x window + routed uplift |
| `data/processed/effective_distance_la28.csv` | `07_scenario_la28.py` | 2026-11-10 12:50 | 3663 x 4 | effective distance, LA28 network |
| `data/processed/flows_la28.csv` | `07_scenario_la28.py` | 2026-11-10 12:50 | 2035 x 10 | LA28 window passengers by attributed origin: baseline + uplift |
| `data/processed/importation_landscape.csv` | `08_importation.py` | 2026-11-10 12:51 | 6089 x 28 | expected infectious arrivals by scenario and origin airport |
| `data/processed/importation_by_country.csv` | `08_importation.py` | 2026-11-10 12:51 | 656 x 12 | expected infectious arrivals by scenario and country |
| `data/processed/importation_timeseries_2026.csv` | `08_importation.py` | 2026-11-10 12:51 | 8 x 16 | as-issued monthly index, next 30 days |
| `data/processed/importation_timeseries_la28.csv` | `08_importation.py` | 2026-11-10 12:51 | 244 x 13 | LA28 daily series, next 30 days |
| `data/processed/sensitivity.csv` | `10_sensitivity.py` | 2026-11-10 13:01 | 16 x 8 | one-at-a-time sensitivity of the importation index |
| `data/processed/importation_landscape.csv` | `08_importation.py` | 2026-11-10 20:44 | 6089 x 28 | expected infectious arrivals by scenario and origin airport |
| `data/processed/importation_by_country.csv` | `08_importation.py` | 2026-11-10 20:44 | 656 x 12 | expected infectious arrivals by scenario and country |
| `data/processed/importation_timeseries_2026.csv` | `08_importation.py` | 2026-11-10 20:45 | 8 x 16 | as-issued monthly index, next 30 days |
| `data/processed/importation_timeseries_la28.csv` | `08_importation.py` | 2026-11-10 20:45 | 244 x 13 | LA28 daily series, next 30 days |
| `data/processed/wastewater_samples.csv.gz` | `03b_wastewater_signal.py` | 2026-11-28 20:06 | 33913 x 20 | HSOC measles wastewater samples with detection flag |
| `data/processed/wastewater_repeated.csv` | `03b_wastewater_signal.py` | 2026-11-28 20:06 | 131 x 8 | CDC plants whose per-gram rows repeated Verily rows (removed) |
| `data/processed/wastewater_state_monthly.csv` | `03b_wastewater_signal.py` | 2026-11-28 20:06 | 392 x 17 | state x issue month detection rates and allocation |
| `data/processed/wastewater_state_shares.csv` | `03b_wastewater_signal.py` | 2026-11-28 20:06 | 392 x 12 | wastewater allocation in the subnational_shares schema |
| `data/processed/wastewater_la_county.csv` | `03b_wastewater_signal.py` | 2026-11-28 20:06 | 291 x 20 | Los Angeles County sewershed samples |
| `data/processed/wastewater_weekly.csv` | `03b_wastewater_signal.py` | 2026-11-28 20:06 | 124 x 6 | weekly detection rates |
| `data/processed/importation_landscape.csv` | `08_importation.py` | 2026-11-28 20:06 | 6089 x 28 | expected infectious arrivals by scenario and origin airport |
| `data/processed/importation_by_country.csv` | `08_importation.py` | 2026-11-28 20:06 | 656 x 12 | expected infectious arrivals by scenario and country |
| `data/processed/importation_timeseries_2026.csv` | `08_importation.py` | 2026-11-28 20:06 | 8 x 16 | as-issued monthly index, next 30 days |
| `data/processed/importation_timeseries_la28.csv` | `08_importation.py` | 2026-11-28 20:06 | 244 x 13 | LA28 daily series, next 30 days |
| `data/processed/sensitivity.csv` | `10_sensitivity.py` | 2026-11-28 20:13 | 16 x 8 | one-at-a-time sensitivity of the importation index |
| `data/processed/wastewater_samples.csv.gz` | `03b_wastewater_signal.py` | 2026-11-28 21:40 | 33913 x 20 | HSOC measles wastewater samples with detection flag |
| `data/processed/wastewater_repeated.csv` | `03b_wastewater_signal.py` | 2026-11-28 21:40 | 131 x 8 | CDC plants whose per-gram rows repeated Verily rows (removed) |
| `data/processed/wastewater_state_monthly.csv` | `03b_wastewater_signal.py` | 2026-11-28 21:40 | 392 x 17 | state x issue month detection rates and allocation |
| `data/processed/wastewater_state_shares.csv` | `03b_wastewater_signal.py` | 2026-11-28 21:40 | 392 x 12 | wastewater allocation in the subnational_shares schema |
| `data/processed/wastewater_la_county.csv` | `03b_wastewater_signal.py` | 2026-11-28 21:40 | 291 x 20 | Los Angeles County sewershed samples |
| `data/processed/wastewater_weekly.csv` | `03b_wastewater_signal.py` | 2026-11-28 21:40 | 124 x 6 | weekly detection rates |
| `data/processed/network_edges_wc26.csv` | `06_network_wc26.py` | 2026-11-28 21:40 | 44662 x 4 | segment weights, T-100 months [6] |
| `data/processed/effective_distance_wc26.csv` | `06_network_wc26.py` | 2026-11-28 21:40 | 3663 x 4 | effective distance to the SoCal super-node, World Cup network |
| `data/processed/flows_wc26.csv` | `06_network_wc26.py` | 2026-11-28 21:40 | 2019 x 10 | attributed passengers into SoCal, World Cup month scaled to window |
| `data/processed/flows_monthly_attributed.csv` | `06_network_wc26.py` | 2026-11-28 21:41 | 11768 x 7 | one-stop attribution of passengers into SoCal for every T-100 month |
| `data/processed/importation_landscape.csv` | `08_importation.py` | 2026-11-28 21:41 | 6089 x 28 | expected infectious arrivals by scenario and origin airport |
| `data/processed/importation_by_country.csv` | `08_importation.py` | 2026-11-28 21:41 | 656 x 12 | expected infectious arrivals by scenario and country |
| `data/processed/importation_timeseries_2026.csv` | `08_importation.py` | 2026-11-28 21:41 | 8 x 16 | as-issued monthly index, next 30 days |
| `data/processed/importation_timeseries_la28.csv` | `08_importation.py` | 2026-11-28 21:41 | 244 x 13 | LA28 daily series, next 30 days |
| `data/processed/sensitivity.csv` | `10_sensitivity.py` | 2026-11-28 21:47 | 16 x 8 | one-at-a-time sensitivity of the importation index |
| `data/processed/wastewater_samples.csv.gz` | `03b_wastewater_signal.py` | 2026-12-05 14:53 | 33913 x 20 | HSOC measles wastewater samples with detection flag (local only) |
| `data/processed/wastewater_repeated.csv` | `03b_wastewater_signal.py` | 2026-12-05 14:53 | 131 x 8 | CDC plants whose per-gram rows repeated Verily rows (removed) |
| `data/processed/wastewater_state_monthly.csv` | `03b_wastewater_signal.py` | 2026-12-05 14:53 | 392 x 17 | state x issue month detection rates and allocation |
| `data/processed/wastewater_state_shares.csv` | `03b_wastewater_signal.py` | 2026-12-05 14:53 | 392 x 12 | wastewater allocation in the subnational_shares schema |
| `data/processed/wastewater_la_daily.csv` | `03b_wastewater_signal.py` | 2026-12-05 14:53 | 156 x 3 | Los Angeles County sewersheds: samples and detections by day |
| `data/processed/wastewater_weekly.csv` | `03b_wastewater_signal.py` | 2026-12-05 14:53 | 124 x 6 | weekly detection rates |
| `data/processed/importation_landscape.csv` | `08_importation.py` | 2026-12-05 14:53 | 6089 x 28 | expected infectious arrivals by scenario and origin airport |
| `data/processed/importation_by_country.csv` | `08_importation.py` | 2026-12-05 14:53 | 656 x 12 | expected infectious arrivals by scenario and country |
| `data/processed/importation_timeseries_2026.csv` | `08_importation.py` | 2026-12-05 14:53 | 8 x 16 | as-issued monthly index, next 30 days |
| `data/processed/importation_timeseries_la28.csv` | `08_importation.py` | 2026-12-05 14:54 | 244 x 13 | LA28 daily series, next 30 days |
