# VoltLocate: EV Charging Station Site Selection Using Geospatial Data Analytics
**Project ID: 49 | B.Tech Computer Science & Engineering (CSE) Coursework**  
**Course: Geospatial Data Analytics (GDA)**

[![Python 3.11](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![GeoPandas](https://img.shields.io/badge/GIS-GeoPandas-green.svg)](https://geopandas.org/)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-red.svg)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## 1. Project Overview & Real-World Motivation
Electric Vehicles (EVs) are essential for decarbonizing urban mobility across India. However, the lack of accessible, equitably distributed public charging infrastructure creates severe range anxiety and impedes EV adoption.

This project implements an academically defensible, production-grade **Geospatial Data Analytics (GDA)** decision support system. It acquires real geographic data from OpenStreetMap, performs geometric validation and metric coordinate projections (UTM), models charging coverage deficits, executes multi-criteria suitability scoring (MCDA), applies spatial dispersion algorithms to avoid clustering, and presents findings through both publication-quality static maps and an interactive Streamlit dashboard.

### Primary Study Area
- **Configured City:** Raichur, Karnataka, India
- **Study Extent:** Raichur Municipal Urban Agglomeration (~95.9 km²)
- **Projected Metric CRS:** UTM Zone 43N (`EPSG:32643`)
- **Geographic CRS:** WGS 84 (`EPSG:4326`)

*(The study area is fully configurable via `config/settings.yaml` without hardcoding).*

---

## 2. Key Features
1. **Authentic Data Acquisition:** Direct automated fetching of road networks, POIs, and charging stations from OpenStreetMap Foundation APIs with data integrity audits.
2. **Strict Coordinate Handling:** Enforces safe reprojection to metric UTM zones for accurate metre-based distance calculations (never computes distances in degrees).
3. **Multi-Scenario Coverage Buffering:** Evaluates straight-line service reach across 500m, 1km, and 2km thresholds.
4. **Multi-Criteria Decision Analysis (MCDA):** 250m vector evaluation mesh with standardized 0–100 scoring across coverage gaps, road access, and POI dwell proximity.
5. **Dynamic Weight Renormalization:** Automatically and transparently renormalizes factor weights when population data is absent.
6. **Greedy Spatial Dispersion:** Enforces a minimum 600m spatial separation between candidate recommendations to prevent downtown over-clustering.
7. **Scenario Comparison:** Quantitative before-and-after spatial coverage improvement metrics.
8. **Interactive Streamlit Dashboard:** Multi-layer Folium mapping, real-time MCDA slider recalculation, KPI cards, and CSV/GeoJSON export buttons.
9. **8 Publication-Quality Cartographic Maps:** Rendered with North arrows, scale annotations, legends, and full data attributions.
10. **QGIS Desktop Integration:** Ready-to-import GeoJSON/GeoPackage layers with detailed styling and print composer layout guidelines.

---

## 3. Project Structure
```
EV-Charging-Station-Site-Selection/
├── README.md                           # Main project documentation
├── requirements.txt                    # Python package dependencies
├── pytest.ini                          # Unit test runner configuration
├── .gitignore                          # Git ignore rules
├── main.py                             # Master pipeline entrypoint
├── config/
│   └── settings.yaml                   # Central configuration file
├── data/
│   ├── raw/                            # Original unedited OSM & API caches
│   ├── external/                       # Verified supplemental station records
│   ├── processed/                      # Validated, clipped, projected layers
│   └── metadata/                       # JSON data provenance audit trails
├── src/
│   ├── __init__.py
│   ├── utils.py                        # CRS helpers, projection, coordinate checks
│   ├── data_acquisition.py             # OSM API fetchers with caching
│   ├── data_validation.py              # Geometry repair, duplicate checks, clipping
│   ├── preprocessing.py                # Pipeline layer cleaner & road classification
│   ├── coverage_analysis.py            # Metric buffer analysis (500m, 1km, 2km)
│   ├── suitability_analysis.py         # MCDA spatial grid scoring & renormalization
│   ├── candidate_selection.py          # Greedy spatial dispersion algorithm
│   ├── evaluation.py                   # Before/after scenario comparison
│   ├── mapping.py                      # 8 publication-grade cartographic figures
│   └── pipeline.py                     # Master execution workflow
├── app/
│   └── dashboard.py                    # Interactive Streamlit GIS application
├── outputs/
│   ├── maps/                           # 8 exported publication PNG maps
│   ├── tables/                         # Candidate CSVs and GeoJSON outputs
│   ├── reports/                        # Analytical quality summaries
│   └── metrics/                        # JSON coverage metrics
├── qgis/
│   └── README.md                       # Comprehensive QGIS Desktop tutorial
├── tests/
│   ├── test_validation.py              # Unit tests for geometry & coords
│   ├── test_suitability.py             # Unit tests for MCDA & weights
│   ├── test_coverage.py                # Unit tests for buffer coverage
│   └── test_candidate_selection.py     # Unit tests for spatial dispersion
└── docs/
    ├── methodology.md                  # Complete mathematical workflow
    ├── data_dictionary.md              # Schema & attribute documentation
    ├── limitations.md                  # Physical, electrical & data caveats
    └── viva_questions.md               # 20+ university viva voce Q&As
```

---

## 4. Installation & Setup (macOS / Linux / Windows)

### Prerequisites
- Python 3.10 or 3.11 installed (Apple Silicon native supported)
- Git

### Step 1: Clone or Open Workspace
```bash
cd EV-Charging-Station-Site-Selection
```

### Step 2: Create and Activate Virtual Environment
```bash
# macOS / Linux
python3.11 -m venv .venv
source .venv/bin/activate

# Windows (Command Prompt)
python -m venv .venv
.venv\Scripts\activate
```

### Step 3: Install Required Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 5. Execution Guide

### Run Unit Tests
Verify that all spatial validation, MCDA, and dispersion algorithms pass:
```bash
pytest -v
```
*(17 comprehensive unit tests covering coordinate validation, duplicate detection, geometry repair, live OSM XML charging/POI parsing, metric-CRS deduplication, weight renormalization, and buffer coverage).*

### Run the Analytical Pipeline
Execute the full end-to-end data acquisition, modeling, and map generation:
```bash
python main.py
```
*(Processes 2,655 road segments, 141 real OSM POIs, 3 verified existing EV charging stations [0 in live OSM, 3 verified external], generates 1,577 evaluation cells, selects top 10 candidates, and outputs 8 static maps).*

### Launch the Interactive Dashboard
Launch the modern Streamlit GIS web application:
```bash
streamlit run app/dashboard.py
```
Open your browser to `http://localhost:8501`.

---

## 6. Analytical Results for Raichur, Karnataka

### Baseline Network Status
- **Live OpenStreetMap EV Chargers (`amenity=charging_station`):** **0** (verified via live Overpass API + OSM REST API v0.6; 1 non-EV `amenity=device_charging_station` phone charger excluded)
- **Verified External Stations (`data/external/verified_charging_stations.csv`):** **3**
  1. **Ather Space (Sri Vijayalaxmi TVS) – Gowshala Road** (`16.213775, 77.351452`) — Official Ather Energy website JSON-LD
  2. **Santoshi's Raichur Hub (YoCharge / Chatura Energies)** (`16.208390, 77.352540`) — PlugShare / Ecogears
  3. **Tata Bellad Showroom Raichur (Tata Power)** (`16.206700, 77.329900`) — PlugShare
- **Combined Baseline Stations (after 25m metric deduplication):** **3**
- **Baseline Area Coverage:** 500m: **2.23%** (2.14 km²) | 1km: **7.79%** (7.47 km²) | 2km: **24.57%** (23.57 km²)

*(Additional public listings awaiting exact GPS pins — e.g., Ather Grid Thimmapurpet, SPV Central Market, I-NOK Entertainment/Joulepoint, Mahaveer Auto Service, Zeon Chicksugur — are documented in [`data/external/README.md`](data/external/README.md) with zero guessed coordinates).*

### Proposed Deployment (Top 10 Candidate Locations)
The pipeline generated 10 spatially dispersed sites filling the unserved north, south-west, and south-east gaps away from the 3 existing central stations:

| Candidate ID | Latitude | Longitude | Suitability Score | Recommendation Priority | Nearest Existing Dist | Nearest Road Dist | Nearby POIs (500m) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CAND_01** | 16.185423 | 77.366667 | **96.15 / 100** | High Priority | 2957.7 m | 23.1 m | 4 |
| **CAND_02** | 16.181191 | 77.340909 | **95.60 / 100** | High Priority | 3059.6 m | 20.7 m | 2 |
| **CAND_03** | 16.189861 | 77.373732 | **93.99 / 100** | High Priority | 3057.2 m | 19.1 m | 2 |
| **CAND_04** | 16.187525 | 77.380715 | **90.03 / 100** | High Priority | 3797.3 m | 4.5 m | 0 |
| **CAND_05** | 16.180855 | 77.371287 | **89.57 / 100** | High Priority | 3648.8 m | 29.3 m | 1 |
| **CAND_06** | 16.185656 | 77.345636 | **88.43 / 100** | High Priority | 2622.8 m | 23.6 m | 1 |
| **CAND_07** | 16.232896 | 77.362559 | **87.97 / 100** | High Priority | 2427.3 m | 18.5 m | 6 |
| **CAND_08** | 16.176726 | 77.336182 | **87.14 / 100** | High Priority | 3385.5 m | 19.0 m | 0 |
| **CAND_09** | 16.239748 | 77.355628 | **87.04 / 100** | High Priority | 2909.8 m | 4.0 m | 0 |
| **CAND_10** | 16.194456 | 77.366775 | **86.62 / 100** | High Priority | 2167.5 m | 9.4 m | 10 |

### Before-and-After Spatial Coverage Gains

| Buffer Scenario | Baseline Stations | Baseline Coverage | Proposed Stations | Proposed Coverage | Absolute Net Area Gain | Relative Improvement |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **500 metres** | 3 | **2.23% (2.135 km²)** | 13 | **9.76% (9.364 km²)** | **+7.229 km² (+7.53%)** | **+337.7%** |
| **1 kilometre** | 3 | **7.79% (7.468 km²)** | 13 | **27.53% (26.402 km²)**| **+18.934 km² (+19.74%)** | **+253.4%** |
| **2 kilometres**| 3 | **24.57% (23.569 km²)** | 13 | **63.62% (61.026 km²)**| **+37.457 km² (+39.05%)** | **+158.9%** |

---

## 7. Generated Publication Cartographic Maps
The pipeline automatically outputs 8 publication-ready 300 DPI figures in `outputs/maps/`:
1. `01_existing_charging_stations.png`: Existing infrastructure baseline & road network
2. `02_coverage_500m.png`: 500m service buffer scenario
3. `03_coverage_1km.png`: 1km primary service buffer scenario
4. `04_coverage_2km.png`: 2km regional service buffer scenario
5. `05_underserved_areas.png`: Underserved deficit regions
6. `06_suitability_map.png`: Multi-criteria suitability classification surface
7. `07_recommended_candidates.png`: Top 10 spatially dispersed candidate recommendations
8. `08_before_after_comparison.png`: Dual-pane comparative coverage improvement map

---

## 8. QGIS Desktop Integration
All layers can be dragged directly into QGIS for interactive 2D/3D map styling, spatial overlay, and print composer layout exports. Refer to [`qgis/README.md`](qgis/README.md) for full instructions.

---

## 9. Academic Coursework Compliance & Viva Preparation
- Comprehensive methodology: [`docs/methodology.md`](docs/methodology.md)
- Complete attribute schema: [`docs/data_dictionary.md`](docs/data_dictionary.md)
- Engineering & grid caveats: [`docs/limitations.md`](docs/limitations.md)
- 20+ examination viva questions & answers: [`docs/viva_questions.md`](docs/viva_questions.md)

---

## 10. Authors & Course Information
- **Course:** Geospatial Data Analytics (GDA)
- **Program:** B.Tech in Computer Science & Engineering (CSE)
- **Project ID:** 49
- **Academic Year:** 2026
