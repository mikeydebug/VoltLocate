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
│   ├── raw/                            # Original unedited data caches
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
*(13 comprehensive unit tests covering coordinate validation, duplicate detection, geometry repair, weight renormalization, and buffer coverage).*

### Run the Analytical Pipeline
Execute the full end-to-end data acquisition, modeling, and map generation:
```bash
python main.py
```
*(Processes 2,655 road segments, 98 POIs, generates 1,577 evaluation cells, selects top 10 candidates, and outputs 8 static maps).*

### Launch the Interactive Dashboard
Launch the modern Streamlit GIS web application:
```bash
streamlit run app/dashboard.py
```
Open your browser to `http://localhost:8501`.

---

## 6. Analytical Results for Raichur, Karnataka

### Baseline Network Status
- **Existing Mapped Stations:** 0 stations in OpenStreetMap
- **Baseline Area Coverage (1km buffer):** 0.0% (Complete infrastructure vacuum)

### Proposed Deployment (Top 10 Candidate Locations)
The pipeline generated 10 spatially dispersed sites with high road accessibility and destination proximity:

| Candidate ID | Latitude | Longitude | Suitability Score | Recommendation Priority | Nearest Road Dist | Nearby POIs (500m) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CAND_01** | 16.1970 | 77.3411 | **99.13 / 100** | High Priority | 0.4 m | 34 |
| **CAND_02** | 16.2081 | 77.3576 | **97.37 / 100** | High Priority | 10.2 m | 2 |
| **CAND_03** | 16.2015 | 77.3458 | **97.24 / 100** | High Priority | 6.9 m | 11 |
| **CAND_04** | 16.1989 | 77.3692 | **97.19 / 100** | High Priority | 14.9 m | 5 |
| **CAND_05** | 16.2262 | 77.3555 | **96.38 / 100** | High Priority | 19.3 m | 1 |
| **CAND_06** | 16.1880 | 77.3387 | **96.37 / 100** | High Priority | 24.0 m | 31 |
| **CAND_07** | 16.2014 | 77.3552 | **95.84 / 100** | High Priority | 21.9 m | 3 |
| **CAND_08** | 16.2084 | 77.3319 | **94.48 / 100** | High Priority | 22.4 m | 1 |
| **CAND_09** | 16.1723 | 77.3315 | **94.01 / 100** | High Priority | 24.1 m | 1 |
| **CAND_10** | 16.2240 | 77.3484 | **92.95 / 100** | High Priority | 49.7 m | 9 |

### Before-and-After Spatial Coverage Gains

| Buffer Scenario | Baseline Stations | Baseline Coverage | Proposed Stations | Proposed Coverage | Absolute Net Area Gain |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **500 metres** | 0 | 0.0% (0.0 km²) | 10 | **7.85% (7.53 km²)** | **+7.53 km² (+7.85%)** |
| **1 kilometre** | 0 | 0.0% (0.0 km²) | 10 | **23.96% (22.98 km²)**| **+22.98 km² (+23.96%)**|
| **2 kilometres**| 0 | 0.0% (0.0 km²) | 10 | **54.21% (52.00 km²)**| **+52.00 km² (+54.21%)**|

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
