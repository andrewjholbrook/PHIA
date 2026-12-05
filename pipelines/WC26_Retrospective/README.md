<h1 align="center">WC26_Retrospective</h1>
<p align="center"><b>Measles importation pressure on Southern California airports —<br>the 2026 World Cup as observed, the 2028 Games as projected</b></p>
<p align="center">
<i>PHIA · Public Health Intelligence for Action (called PHILA until October 2026) · UCLA Fielding School of Public Health, with the Georgetown / MedStar Health Security Operations Center</i><br>
<sub>Python 3.13 · pandas · scikit‑learn · networkx · LaTeX · fully regenerable with <code>bash run_all.sh</code></sub>
</p>

> **Part of one repository.** This pipeline sits in `pipelines/` of the PHIA repository, beside the other three.
> `bash run_all.sh` at the top of the repository runs the four in order; the pinned environment is `requirements.txt`
> there, and `README.md` there says how the pieces fit.

<p align="center"><img src="figures/main_figure.png" width="900" alt="Main figure: as-issued US-origin index with decision underlays and the LA wastewater strip, and the US map of origins"></p>

> **One sentence.** For every airport in the world with passengers into LAX, Burbank, Long Beach,
> Orange County, Ontario, San Diego or Palm Springs, this repository computes how much *measles*
> its population is forecast to have (the PHIA twenty‑four‑model scheme, version 3, run as issued and verified
> afterwards), how many *infectious arrivals* those passengers imply, and how far the airport is
> in the air‑travel network — month by month through 2026 as the index would have been issued,
> and for the LA28 Olympic Games with projected flows. On the domestic side the HSOC compilation
> of US measles **wastewater** surveillance spreads the national forecast over states as it stood
> at each issue date, and the Los Angeles County sewershed samples are the local signal the index
> is reconciled against. The figure above shows the US‑origin part of the index, January–August,
> against decision underlays with the LA wastewater strip beneath (left) and, on an Albers map of
> the United States shaded by wastewater detections, where those arrivals come from (right): one
> great‑circle ribbon per origin airport, blue side as wide as the 2026 expectation, gold side as
> wide as the LA28 expectation. The all‑origins index (ten times larger, carried by Guatemala and
> Mexico) and its Equal Earth world map are the same pair for all origins, the one the paper prints (its Fig. 3).

---

## Contents

1. [What the pipeline does](#what-the-pipeline-does)
2. [Quick start](#quick-start)
3. [Repository layout](#repository-layout)
4. [Data](#data)
5. [Methods in brief](#methods-in-brief)
6. [Headline results](#headline-results)
7. [Configuration](#configuration)
8. [Reproducibility notes](#reproducibility-notes)
9. [Outputs](#outputs)
10. [Citing](#citing)

---

## What the pipeline does

```mermaid
flowchart LR
    subgraph raw["data/raw"]
        T100["BTS T‑100 segments<br/>Jan–Jun 2026"]
        WHO["WHO monthly measles<br/>193 countries"]
        OF["OpenFlights<br/>airports · routes"]
        OA["OurAirports<br/>regions"]
        WB["World Bank<br/>population · GDP"]
        WW["HSOC wastewater<br/>CDC + Verily, 33,913 samples"]
    end
    subgraph code["code/"]
        A01["01 airport table"]
        A02["02 segment flows<br/>(late‑reporter imputation)"]
        A03["03 measles series<br/>(completeness cut, zero‑fill)"]
        A03b["03b wastewater signal<br/>state allocation · LA County strip"]
        A05["05 forecasting scheme<br/>24 models · combinations · conformal · WIS"]
        A06["06 World Cup network<br/>effective distance · one‑stop attribution"]
        A07["07 LA28 scenario<br/>gravity model · uplift · routing"]
        A08["08 importation index<br/>pax × incidence × D<br/>+ as‑issued time series"]
        A09["09 figures<br/>(trends + wastewater strip)"]
        A10["10 sensitivity"]
        A11["11 LaTeX tables"]
        A12["12 Equal Earth world map<br/>(TikZ ribbons)"]
        A13["13 United States map<br/>(TikZ ribbons, wastewater shading)"]
    end
    subgraph out["figures/ · tex/"]
        F["figures: trends, maps, skill,<br/>flows, network, wastewater"]
        N["tex: numbers.tex, tab_*.tex<br/>(every number and table)"]
    end
    OF --> A01; OA --> A01; T100 --> A01
    T100 --> A02; A01 --> A02
    WHO --> A03; WB --> A03
    WW --> A03b
    A03 --> A05; A03b --> A08; A03b --> A09
    A02 --> A06; OF --> A06; A01 --> A06
    A06 --> A07; WB --> A07
    A05 --> A08; A06 --> A08; A07 --> A08
    A08 --> A09; A08 --> A10; A08 --> A11; A08 --> A12; OF --> A12; A08 --> A13; A03b --> A13
    A09 --> F; A12 --> F; A13 --> F; A08 --> N; A10 --> A11; A11 --> N
```

Each numbered script is documented at the top of the file (inputs, outputs, every rule it
applies) and writes one line per output file to `data/PROVENANCE.md`.

## Quick start

```bash
git clone https://github.com/andrewjholbrook/PHIA && cd PHIA
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd pipelines/WC26_Retrospective

# the raw inputs are committed, except the last of these three, which cannot be fetched by script (settings and
# provenance in data/README.md):
#   data/raw/bts_t100_segment_all_carrier.zip      BTS T-100 Segment, All Carriers (interactive query)
#   data/raw/who_measles_monthly_epi_curve.xlsx    WHO provisional monthly measles data (download)
#   data/raw/hsoc_measles_wastewater_2026.RDS      HSOC measles wastewater compilation: not in the repository,
#                                                  available on request. Without it, step 03b keeps the summaries
#                                                  it made from the file at the last full run, and step 09 does
#                                                  not redraw figures/wastewater_signal.*
# the first script verifies every input against data/raw/MANIFEST.json and fetches again any of the others that is missing.

bash run_all.sh               # under an hour on two cores: data -> forecasts -> network -> scenarios -> index -> figures -> tables -> stress test
bash run_all.sh --downstream  # reuse the forecast archive, the sensitivity table and the stress test; redo index, figures, tables, maps
bash run_all.sh --quick       # skips the re-run of the engine in the sensitivity step
bash run_all.sh --no-stress   # skips the stress test
```

Individual steps run from anywhere (`python3 code/08_importation.py`); they resolve paths through
`code/common.py` and read every setting from `code/config.yaml`.

## Repository layout

```
WC26_Retrospective/
├── README.md                 ← this file
├── run_all.sh                ← rebuilds everything
├── requirements.txt
├── code/
│   ├── config.yaml           ← every assumption, with its source, in one place
│   ├── common.py             ← paths, config loader, month index, provenance log
│   ├── 00_fetch_public_data.py   GitHub-hosted inputs + MANIFEST.json (hashes)
│   ├── 01_build_airport_table.py airports: codes, countries, states, coordinates
│   ├── 02_build_flows.py         T-100 loader, late-reporter imputation, SoCal inbound flows
│   ├── 03_build_measles_series.py WHO workbook → monthly & cumulative series; state shares
│   ├── 03b_wastewater_signal.py  HSOC wastewater → detections, state allocation by issue month, LA County strip
│   ├── forecast_engine.py        the PHIA scheme on a monthly axis (library)
│   ├── 05_run_forecasts.py       run engine on 189 countries; skill; scenario forecasts
│   ├── network_lib.py            weights, effective distance, one-stop attribution, routing
│   ├── 06_network_wc26.py        World Cup network and attributed flows
│   ├── 07_scenario_la28.py       gravity model, LA28 uplift, LA28 network
│   ├── 08_importation.py         expected infectious arrivals; headline numbers → tex/numbers.tex
│   ├── 09_figures.py             the trend panels and five further figures (UCLA palette)
│   ├── 10_sensitivity.py         one-at-a-time sensitivity of the index
│   ├── 11_tables.py              LaTeX tables from processed data
│   ├── 12_map_tikz.py            TikZ Equal Earth world map with great-circle ribbons
│   ├── 13_map_usa_tikz.py        TikZ Albers map of the United States, ribbons + wastewater shading
│   └── 14_stress_test.py         severe scenarios replayed as issued
├── data/
│   ├── README.md             ← origin, content and quirks of every file
│   ├── PROVENANCE.md         ← written by the pipeline
│   ├── raw/                  inputs + MANIFEST.json
│   ├── external/             hand-curated tables, one source per row
│   ├── interim/              reference tables
│   └── processed/            analysis outputs (CSV / JSON)
├── figures/                  PDF + PNG of every figure (main_figure.png is the README composite)
└── tex/                      numbers.tex, numbers_stress.tex, numbers_sensitivity.tex, tab_*.tex, map_*.tex   ← generated: every number as a LaTeX macro,
                              the tables, and the TikZ sources of the two maps. The paper reads these files; no number in it is typed by hand
```

## Data

| Input | Coverage | Role |
|---|---|---|
| **BTS T‑100 Segment, All Carriers** (public domain) | every non‑stop segment with a US endpoint, Jan–Jun 2026, by carrier and month | passenger flows into the seven airports; the US part of the network; upstream traffic into US gateways |
| **WHO provisional monthly measles data** (Sept 2026 vintage) | 193 countries, 2012‑01 → 2026‑07 usable | forecast targets |
| **OpenFlights** airports and routes (ODbL; routes are a 2014 snapshot) | 7,700 airports, 67,000 routes | names, coordinates; foreign–foreign network legs; upstream traffic into foreign gateways |
| **OurAirports** (public domain) | 9,000 IATA airports | ISO 3166‑2 region → US / Mexican state of each airport |
| **World Bank WDI** (CC‑BY) | population 2024, GDP 2023 | incidence denominators; gravity model |
| **Natural Earth** 1:110m land and admin‑1 states (public domain) | 127 land polygons; 50 states + DC | coastlines of the Equal Earth world map; state outlines of the US map |
| **HSOC measles wastewater compilation** (CDC *Wastewater Data for Measles* + Verily public plant pages; shared by HSOC; not in the repository, available on request: the repository has the summaries made from it) | 36,935 rows as received, 50 states, 1 Jan – 2 Aug 2026; 33,913 samples at 699 sites once the 3,022 CDC rows that repeat Verily samples are removed | domestic landscape: state allocation of the US forecast by current detections, re‑computed at every issue month; the Los Angeles County sewershed strip |
| **JHU CSSE FIPS lookup** (CC‑BY) | states, territories, counties | state populations for the allocation; county centroids for CDC plants (published by county only) |
| `data/external/subnational_measles_shares.csv` | US states (2 snapshots), Jalisco, Mexico City | Mexico's state split; the US case‑count split kept as a sensitivity |
| `data/external/la_measles_events_2026.csv` | 5 airport exposure notices, 2 wastewater detections | event markers on the 2026 trend, from the HSOC situation reports |

`data/README.md` gives the exact download settings, the licence of each file and the quirks the
code handles: foreign carriers that report to BTS with a lag (imputed, flagged), Spirit Airlines'
shutdown on 2 May 2026 (not imputed), WHO months that are still incomplete (dropped by a
completeness rule), the single‑vintage nature of the WHO workbook, the two detection
conventions in the wastewater file (CDC rows carry a limit of detection and a half‑LOD substitute
for non‑detects; Verily rows report zero for non‑detects), and the WastewaterSCAN samples that the
wastewater file holds twice (as Verily rows and again as CDC rows per gram of solids; the CDC copies
are removed).

## Methods in brief

**Forecasting** (`forecast_engine.py`, `05_run_forecasts.py`). Version 3 of the scheme used
throughout PHIA, ported to monthly steps: twenty‑four models in four families. *Baselines* (the
benchmarks of Hyndman & Athanasopoulos): persistence, seasonal naive (the increments of the same
months a year earlier), seasonal mean, mean rate (drift). *Transparent extrapolators*: last‑rate,
short/long linear, short/long exponential (Poisson), damped exponential, quadratic, theta blend,
ensemble median. *Classical statistical models*, fitted by maximum likelihood at every issue on the
log monthly rates with statsmodels: ETS simple, Holt and damped Holt (state‑space exponential
smoothing), ARIMA with the order chosen by AICc over p, q ∈ {0, 1}, d ∈ {0, 1} (re‑selected every
six issues), and the Theta method. *Pooled learners* trained on the resolved forecasts of all
countries: ridge, random forest, gradient boosting, k‑NN, LightGBM, extra‑trees. At every country,
horizon (1–3 months) and issue month the **champion** is the model with the lowest trailing mean
absolute log error over its last 20 resolved forecasts; mixtures (inverse‑squared‑error, softmax,
top‑3), the median and the mean of all twenty‑four and Comb (the mean of the three ETS models, the
M4 competition's benchmark) are formed from the same scores; 50 % and 80 % intervals are conformal
(own resolved errors) with an adaptive variant at 80 %; skill is the mean absolute log error of the
increment and the weighted interval score (Bracher et al. 2021) on the log increment, relative to
persistence. The forecast the index reads (**decision forecast**) is chosen out of sample among the
combinations and persistence by the lowest error at the two‑month horizon over the targets of 2025:
the median of all twenty‑four. Nothing at issue month *t* uses information after *t*. Errors are
scored on the horizon increment (the only change to the scheme), because the cumulative level
depends on an arbitrary start month. The fourteen models of version 2 reproduce their version‑2
forecasts exactly; the ten added models, the two added combinations and the new scores are additive.

**Effective distance** (`network_lib.py`, `06_network_wc26.py`). Brockmann & Helbing's
$D_{ij} = 1 - \ln P_{ij}$ on the transition probabilities of the passenger network, shortest path to
a super‑node merging the seven airports. US airports use T‑100 passengers for every segment;
foreign airports use OpenFlights routes with carrier counts converted to passengers by the
airport's own passengers‑per‑carrier ratio on its US routes.

**One‑stop attribution.** T‑100 counts a Dhaka–Doha–LAX passenger as a Doha origin. A share
$c_g$ of each gateway's SoCal passengers (assumed per gateway, 0.30 by default, Doha 0.85, Las
Vegas 0.10 …) is redistributed to the airports upstream of the gateway in proportion to their
traffic into it. Totals are conserved; 208 non‑stop origins become 1,857 attributed origins (script 06 writes these counts to
`data/processed/network_summary.json`, and script 08 turns them into macros).

**Scenarios** (`07_scenario_la28.py`). *World Cup:* June 2026 passengers scaled to the 39
tournament days; forecast issued with data through May 2026 for June–July. *LA28:* the June 2026
network grown 2 %/yr to 2028, scaled to a 31‑day travel window, plus 2 million Games visitors
(LAEDC) — 40 % international, split across countries by a gravity model
$\log V = a + b\log\mathrm{pop} + c\log\mathrm{GDPpc} + d\log\mathrm{dist}$ fitted to twelve historic
Los Angeles markets (population and GDP coefficients from the fit; distance elasticity −1, bracketed
by the LA fit ≈ −2 and a Paris‑2024 calibration ≈ −0.2), times an air share, allocated to origin
airports in proportion to their World Cup flows; 60 % domestic, 55 % by air, in proportion to
domestic flows. The uplift is routed along each origin's most probable path and effective
distances are recomputed. No model forecasts two years ahead, so the scenario applies the **2026
measles landscape** to the 2028 flows: the World Cup forecast (data through May 2026) in the
event‑window view, and the 2026 forecast of the same calendar month in the time‑series view, so
that the two summers differ only through the flows. A `la28_latest` variant (forecast with data
through July 2026) is kept as a sensitivity.

**Domestic landscape from wastewater** (`03b_wastewater_signal.py`). A sample is a detection
when its concentration reaches the reported limit of detection (CDC) or is positive (Verily). The
file holds 3,022 WastewaterSCAN samples twice: as Verily rows and as CDC rows in copies per gram of
solids, at 131 CDC plant identifiers, from 1 January to 1 March 2026. The step removes the CDC copies
(each has a Verily row of the same state, date and concentration) and lists them in
`data/processed/wastewater_repeated.csv`, which leaves 33,913 samples at 699 distinct sites: 582 CDC
identifiers and 148 Verily plants, 31 of them the same plants under both sources. The samples of the
Los Angeles County plants take no part in the allocation that follows (`allocation_excludes_local_county`
in `config.yaml`): those plants are the local signal with which the index is compared, and the two
then share no data. For
each issue month the US national forecast is spread over states by
$p_s = (d_s + \kappa p_0)/(n_s + \kappa)$ — detections $d_s$ among the $n_s$ samples of the 60 days
to the issue date, shrunk towards the national rate $p_0$ with $\kappa = 25$ — times state
population, normalised; an airport in state $s$ carries the incidence $\text{forecast}\times p_s /
\sum_{s'} p_{s'} P_{s'}$. Nothing at issue month *t* uses samples collected after *t*. The Los
Angeles County plants (291 samples, detections on 4 Jan, 8 Apr, 21–22 Jun) are the local signal
drawn under the index. The hand‑curated case‑count shares are the `state_shares` sensitivity.

**Importation index** (`08_importation.py`).
$E_i = N_i \times \lambda_i \times 8\ \text{days}$: attributed passengers in the window × forecast
cases per person per day at the origin (US forecast split across states by wastewater
detections, Mexico's by documented case shares) × infectious days. An index of pressure, not a prediction of introductions; its
use is comparative — across origins, across scenarios and against the realised outcome. Two views:
the *event‑window* view (two‑month forecast before each window) and the *as‑issued time series*
(for every month of 2026 the decision forecast one month ahead, issued with data through the
previous month, applied to that month's attributed passengers, per 30 days, with the realised WHO
count once known kept in the CSV; for LA28 a daily series with the baseline network outside the
travel window and baseline + uplift inside it, under the 2026 forecast of the same month).

**Figure** (`09_figures.py`, `13_map_usa_tikz.py`), 1 × 2. Left: the US‑origin part of the index
(`timeseries.main_panel: domestic`), January–August: the running 2026 forecast and the LA28
scenario on one axis, each with its 80 % band, over ROUTINE / VERIFY / ACT underlays (thresholds
in `config.yaml`, illustrative), with every Los Angeles County wastewater sample of the same months
beneath (ticks; dots where measles was detected). Right: a TikZ Albers equal‑area map of the United
States (Alaska and Hawaii insets); every US origin with ≥ 2,000 attributed passengers is joined to
LA along its great circle as a two‑sided ribbon, blue side ∝ √(2026 expectation), gold side ∝
√(LA28 expectation), per 30 days, states shaded by their wastewater detection rate at the end of
May, the largest origins labelled. The all‑origins panel (`trends_decision_all_origins.pdf`) and
the Equal Earth world map (`12_map_tikz.py`) are the same pair for all origins; each map comes with a table of its ten largest origins.

## Headline results

| | World Cup 2026 (39 days) | LA28 scenario (31 days) |
|---|---|---|
| attributed origin airports with passengers | 2,019 | 2,035 |
| passengers into the seven airports | 7.50 M (192 k/day) | 7.64 M (246 k/day) |
| median LA28 / World Cup flow per origin per day | — | international 1.73 × · domestic 1.18 × |
| expected infectious arrivals, all origins, 2026 measles landscape [80 %] | **5.2** [1.9, 15.6] | **5.5** [2.1, 16.5] |
| … international / domestic (US origins) | 4.1 / 1.1 | 4.5 / 1.0 |
| … with the realised June–July 2026 incidence | 3.5 | — |
| … LA28 flows with the latest forecast (data through July 2026) | — | 2.0 [0.7, 6.2] |
| largest contributors, all origins | Guatemala City, Guadalajara, Salt Lake City, Puerto Vallarta, San Francisco | Guatemala City, Guadalajara, Salt Lake City, Puerto Vallarta, Dhaka |
| largest US origins (the map) | Salt Lake City 0.42, San Francisco 0.09, Phoenix 0.07, Provo 0.06, Sacramento 0.05 | Salt Lake City 0.39, then the same four |

*As issued, per 30 days* (the left panel, US origins): 0.81 (January), 2.50 (February, the peak, as the
January surge of 847 US cases entered the forecast), 2.11, 2.31, then 0.93 in May and 0.79, 0.63 and
0.68 for June–August (the low in July) as US cases climbed again (164, 170, 263 in May–July); with the
realised WHO counts the same flows give 2.27, 1.41, 2.08, 0.77, 0.84, 0.88, 1.29 for January–July, so
the issued series over‑warned in February and April and under‑warned in January and July. LA28 under
the same landscape: 0.66 outside / 0.75 inside the travel window in July (+14 %), 0.71 / 0.80 in
August (+13 %). All origins: 1.7, 5.3, 6.6, 7.4, 5.1, 3.9, 2.5, 1.5 as issued (realised 5.9, 6.7,
6.4, 5.1, 4.1, 3.0, 2.3), carried by Guatemala and Mexico: in VERIFY or above from February through
July and at ACT in March and April.

*Wastewater allocation* (end of May, the World Cup issue): 14 % of Utah's samples carried measles
against 1.1 % nationally, so Utah took 24 % of the US forecast (the situation reports put 24 % of
cases there in mid‑June); California, with 1.3 % positive (Sacramento, Merced), took 26 %. Los
Angeles County: 291 samples, detections on 4 Jan, 8 Apr, 21–22 Jun.

*Forecast skill* (6,647 resolved forecasts per model and horizon at one month, 189 countries): the
decision forecast, the median of all twenty‑four, has a mean absolute log error of the increment of
0.47 / 0.59 / 0.69 at 1 / 2 / 3 months against 1.95 / 2.40 / 2.70 for persistence and 0.50 / 0.66 /
0.79 for the champion; its WIS is 0.29 of persistence's at two months; 80 % intervals cover 81 / 80 /
80 %, 50 % intervals 61 %. The best single model is still last‑rate linear (0.45 / 0.58 / 0.70); ETS
simple, ARIMA and Theta follow at 0.60–0.61 at two months, ahead of every learner (0.63–0.69), and the
seasonal baselines are far behind (1.31). The champion at two months was a baseline in 39 % of
country‑months (persistence alone 32 %, in the countries with no cases), an extrapolator in 33 %, a
learner in 18 % and a classical model in 11 %. The end‑of‑May forecast covered the June–July outcome
for 74 % of 133 countries, still overshooting for Guatemala and Mexico whose epidemics had just
peaked, though by much less than the champion of version 2 did: the all‑origins World Cup index is
5.2 against its realised counterpart of 3.5 (version 2: 10.7), and the ranking of origins held (8 of
the top 10 in common, Spearman ρ = 0.68).

## Severe scenarios (stress test, 3 November 2026)
`code/14_stress_test.py` replaces the monthly case series of the three origins that carry the 2026 index (Guatemala,
Mexico, the United States) by synthetic ones (S1, twice the 2026 epidemics from January 2026; S2, twice the epidemics
three months later, so that the Guatemalan and Mexican peaks fall in the Olympic month), reruns the scheme as issued on
every country series with the same configuration and decision forecast (the classical fits of the three series are
recomputed, the cache serves the rest), and rebuilds the as-issued and realized all-origins and domestic indices of
2026 with the landscape code of script 08. Reported: the first month in which the realized scenario index reaches
VERIFY and ACT, the first issue at which the as-issued forecast index does, the lead in months, and the months the
forecast stood in a band while the realized index was below it. Outputs: `data/processed/stress_scenarios.csv` (the
monthly indices by scenario, the 2026 record as the reference row), `stress_summary.json`, `tex/tab_stress.tex`,
`tex/numbers_stress.tex` (macros `\fcstress...`). Reported in the SI Appendix, section 9.

## Configuration

All of `code/config.yaml`, grouped:

| Block | What it sets |
|---|---|
| `destination_airports` | LAX, BUR, LGB, SNA, ONT, SAN, PSP |
| `t100` | year to keep (the file carries `YEAR`), months present, the World Cup month |
| `windows` | event windows: 2026‑06‑11 → 07‑19; 2028‑07‑07 → 08‑06 (Games ± 1 week) |
| `who` | workbook, sheet, case column, series start year, completeness fraction (0.6) |
| `forecast` | horizons, short/long windows (3/6 months), trailing window k = 20, default model, ML training threshold, exponential slope clip, conformal α = 0.2, ACI γ = 0.15, horizon used (2), the two issue months |
| `network` | World Cup months, connecting share default (0.30) and per‑gateway table, plot threshold |
| `timeseries` | months of the as‑issued series and of the main panel, `main_panel` (domestic / all), LA28 series span, decision bands for the US‑origin and the all‑origins index |
| `map`, `map_usa` | Equal Earth world map and Albers US map: projection, ribbon width scale, labels, shading issue month |
| `territory_parent` | territories without a WHO series → reporting state |
| `measles` | infectious days (8), ascertainment multiplier (1), `domestic_allocation` (`wastewater` or `state_shares`) |
| `wastewater` | the HSOC file, the JHU lookup, trailing window (60 days), shrinkage (25 samples), LA County / Southern California FIPS, first issue month |
| `la28` | total visitors (2 M, LAEDC), international share (0.40), air shares, baseline growth, distance elasticity (−1), historic LA markets (Discover Los Angeles), Paris 2024 check values |
| `palette` | the UCLA colours used by every figure |

Change a value, re‑run the affected scripts (or `run_all.sh`), and the figures, tables and every
number follow.

## Reproducibility notes

* **Determinism.** `run_all.sh` sets `PYTHONHASHSEED=0`; the random forest and gradient boosting
  learners use `random_state=0`; Dijkstra is deterministic. Two runs on the same inputs give
  byte‑identical CSVs except for timestamps in `PROVENANCE.md`.
* **Vintages.** `data/raw/MANIFEST.json` stores the SHA‑256 of every raw file; script 00 reports
  any file whose hash changed. A newer WHO workbook or T‑100 release will change the numbers —
  that is expected and the manifest makes it visible.
* **No hand‑typed numbers.** `tex/numbers.tex` and `tex/tab_*.tex` are written by scripts 08 and
  11 (14 for the stress test), and `tex/numbers_sensitivity.tex` by script 11; the paper's LaTeX sources only reference these macros.
* **Runtime.** ~12 min for the forecasting scheme (3 min of ETS / ARIMA / Theta fits on two cores,
  cached in `data/interim/classical_forecasts.csv.gz`; the six pooled learners refitted at each of 38
  issue months; the intervals), ~8 min for its re‑run in the sensitivity step (which reuses the cache),
  seconds for everything else.
* **Environment.** The outputs in this directory were produced with Python 3.13.18 and the versions pinned in `../../requirements.txt`. The two
  maps (steps 12 and 13) are compiled with `pdflatex` (TeX Live 2023: the `standalone` class and TikZ) and rasterised with `pdftoppm`.

## Outputs

| Path | What |
|---|---|
| `figures/trends_decision.pdf`, `figures/map_usa.pdf`, `figures/main_figure.png` | the US‑origin pair: trends with decision underlays and the LA wastewater strip, US map with ribbons and wastewater shading (`main_figure.png` sets them side by side) |
| `figures/trends_decision_all_origins.pdf`, `figures/map_equal_earth.pdf` | the same pair for all origins: the all‑origins panel and the Equal Earth world map |
| `figures/trends_decision_from_may.pdf` | the main panel over May–August only |
| `figures/wastewater_signal.pdf` | weekly detection rates; state allocation by issue month vs case shares; Southern California sewersheds |
| `figures/importation_landscape.pdf` / `.png` | two landscapes + ranking |
| `figures/forecast_verification.pdf` | skill by model (24 models, 7 combinations, oracle), champion shares by family, forecast vs realised |
| `figures/flows_scenarios.pdf` | LA28 vs World Cup flows and distances; gravity elasticities |
| `figures/network_attribution.pdf` | effective distance by hops; one‑stop attribution |
| `tex/numbers.tex`, `tex/numbers_stress.tex`, `tex/numbers_sensitivity.tex`, `tex/tab_*.tex`, `tex/map_*.tex` | every number as a LaTeX macro, the tables, and the TikZ sources of the two maps (what the paper reads) |
| `data/processed/wastewater_state_monthly.csv`, `wastewater_la_daily.csv`, `wastewater_summary.json` | the wastewater allocation, the LA strip (samples and detections by day), totals over all samples |
| `data/processed/importation_landscape.csv` | the numbers behind every ribbon and bubble |
| `data/processed/importation_timeseries_2026.csv`, `..._la28.csv` | the two trends |
| `data/processed/forecasts_all.csv.gz` | every as‑issued forecast of every model (410 k rows) |

## Citing

This chain is the measles demonstration of *Public Health Intelligence for Action: Lessons from the 2026 World Cup
and a roadmap for the 2028 Games* (in preparation); cite the paper. The wastewater compilation is HSOC's; CDC and
Verily are its sources. It is not in this repository and is available on request.

Methods draw on Brockmann & Helbing (2013) for effective distance, Gibbs & Candès (2021) for
adaptive conformal intervals, Morley et al. (2014) for tourism gravity models, and Šavrič, Patterson &
Jenny (2019) for the Equal Earth projection; the paper's SI Appendix gives the full references.
