# Geospatial Methodology & Analytical Framework
**EV Charging Station Site Selection Using Geospatial Data Analytics**  
**Project ID: 49 | B.Tech CSE University Coursework**

---

## 1. Executive Summary & Objective
The rapid transition toward Electric Vehicles (EVs) in India requires systematic, data-driven spatial planning to position public charging stations where they maximize utility, minimize range anxiety, and provide equitable geographical access. 

This project implements an end-to-end Geospatial Data Analytics (GDA) pipeline designed to identify underserved areas and recommend candidate sites for new EV charging infrastructure. The methodology integrates real-world OpenStreetMap vector data, metric spatial indexing, multi-criteria decision analysis (MCDA), spatial dispersion algorithms, and scenario-based before-and-after evaluation.

```mermaid
flowchart TD
    A["Raw Geospatial Data (OpenStreetMap)"] --> B["Data Validation & Sanitization"]
    B --> C["CRS Projection to Metric UTM (EPSG:32643)"]
    C --> D["Baseline Buffer Coverage Analysis (500m, 1km, 2km)"]
    C --> E["250m Regular Vector Spatial Mesh Generation"]
    E --> F["Multi-Criteria Suitability Scoring (MCDA)"]
    D --> F
    F --> G["Spatial Dispersion & Candidate Site Selection"]
    G --> H["Before-and-After Scenario Evaluation"]
    H --> I["Static Cartographic Maps & Interactive Streamlit Dashboard"]
```

---

## 2. Coordinate Reference Systems (CRS) and Metric Calculations
A fundamental rule in GIS and spatial data science is that **Euclidean distance and area calculations cannot be performed directly on unprojected angular coordinates (Latitude/Longitude in WGS84 - EPSG:4326)**. One degree of longitude varies significantly depending on latitude (from ~111 km at the equator to 0 km at the poles).

1. **Geographic Coordinate System:** `EPSG:4326` (WGS 84) is used exclusively for data interchange, storage in GeoJSON, and display on web tiles (Folium/Leaflet).
2. **Projected Metric Coordinate System:** For the study area in Raichur, Karnataka, India, the data is dynamically projected to **`EPSG:32643` (WGS 84 / UTM Zone 43N)**. In UTM Zone 43N:
   - Coordinates are expressed in **metres**.
   - Distances, buffer radii (500m, 1000m, 2000m), and polygon areas (square metres/kilometres) can be computed without geometric distortion.

---

## 3. Data Acquisition & Integrity Pipeline
Real geographical data is acquired via OpenStreetMap (OSM) APIs:
- **Study Area Boundary:** Scoped to the Raichur Municipal Urban Area (~95.9 km²). While the national administrative relation for Raichur represents the entire 8,500 km² district, this urban boundary focuses strictly on the built-up agglomeration, ring roads, and urban wards where intra-city EV charging demand concentrates.
- **Driveable Road Network:** Extracted directly from OSM with hierarchy attributes (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `residential`, `service`).
- **Existing Charging Infrastructure:** Combined live OpenStreetMap query (Overpass API across nodes, ways, and relations with OSM REST API v0.6 XML fallback, excluding non-EV `amenity=device_charging_station`) merged with a verified supplemental dataset (`data/external/verified_charging_stations.csv`) and deduplicated within 25 metres in `EPSG:32643`. For Raichur, live OSM returned **0** EV stations and the verified dataset contributed **3** stations with exact published coordinates (**3** unique baseline stations).
- **Points of Interest (POIs):** Commercial hubs, supermarkets, medical facilities, universities, banks, and transit hubs parsed directly from raw OpenStreetMap XML tags (141 POIs in Raichur, excluding charging stations).

---

## 4. Multi-Criteria Decision Analysis (MCDA) Formulation
The study area is discretized into a regular **250m vector mesh** (1,577 evaluation cells). Each cell centroid $i$ is evaluated across three primary spatial criteria, each normalized to a standard **0 to 100 continuous scale** (where higher values consistently indicate greater suitability).

### Criterion 1: Coverage Gap Factor ($F_{\text{gap}}$)
- **Concept:** New charging stations should address existing service deficits and avoid redundant clustering near established infrastructure.
- **Formulation:** For each cell, distance $d_{\text{charger}, i}$ to the nearest existing station is computed:
  $$S_{\text{gap}, i} = \min\left(\frac{d_{\text{charger}, i}}{d_{\text{max\_gap}}}, 1.0\right) \times 100$$
  *(where $d_{\text{max\_gap}} = 3000\text{ m}$. In an area with 0 existing mapped chargers, $S_{\text{gap}, i} = 100.0$ for all cells).*

### Criterion 2: Road Accessibility Factor ($F_{\text{road}}$)
- **Concept:** Charging stations must be immediately accessible to vehicular traffic with minimal detour from existing road networks.
- **Formulation:** Distance $d_{\text{road}, i}$ to the nearest driveable road segment:
  $$S_{\text{road}, i} = \left(1.0 - \min\left(\frac{d_{\text{road}, i}}{d_{\text{max\_road}}}, 1.0\right)\right) \times 100$$
  *(where $d_{\text{max\_road}} = 300\text{ m}$. Locations immediately adjacent to roads score near 100).*

### Criterion 3: Destination Proximity Factor ($F_{\text{poi}}$)
- **Concept:** EV charging is most convenient during vehicle dwell times when drivers are shopping, working, or accessing public services.
- **Formulation:** Distance $d_{\text{poi}, i}$ to the nearest commercial or civic POI:
  $$S_{\text{poi}, i} = \left(1.0 - \min\left(\frac{d_{\text{poi}, i}}{d_{\text{max\_poi}}}, 1.0\right)\right) \times 100$$
  *(where $d_{\text{max\_poi}} = 1500\text{ m}$. Sites close to urban commercial/civic centers receive high scores).*

### Weight Renormalization
Initial configuration weights:
- $w_{\text{gap}} = 0.35$
- $w_{\text{road}} = 0.30$
- $w_{\text{poi}} = 0.20$
- $w_{\text{pop}} = 0.15$ (Population demand proxy)

When high-resolution ward-level population data is absent, the pipeline automatically re-normalizes the remaining weights so their sum strictly equals 1.0:
$$w'_k = \frac{w_k}{\sum_{j \in \text{active}} w_j}$$
- $w'_{\text{gap}} = \frac{0.35}{0.85} \approx 41.18\%$
- $w'_{\text{road}} = \frac{0.30}{0.85} \approx 35.29\%$
- $w'_{\text{poi}} = \frac{0.20}{0.85} \approx 23.53\%$

### Composite Suitability Score
$$S_i = w'_{\text{gap}} S_{\text{gap}, i} + w'_{\text{road}} S_{\text{road}, i} + w'_{\text{poi}} S_{\text{poi}, i}$$

The composite score is classified into:
- **Low Suitability:** $[0, 40)$
- **Moderate Suitability:** $[40, 70)$
- **High Suitability:** $[70, 100]$

---

## 5. Candidate Site Selection & Spatial Dispersion
A naive multi-criteria model would recommend adjacent high-scoring cells, leading to spatial clustering in a single city center block. To prevent this, our pipeline employs a **Greedy Maximum Dispersion Algorithm**:

1. **Eligibility Filtering:** Exclude cells with:
   - Suitability score $< 50.0$
   - Road distance $> 120\text{ m}$
   - Distance to existing chargers $< 400\text{ m}$
2. **Greedy Iterative Selection:**
   - Sort eligible cells descending by composite suitability score.
   - Select the highest-scoring candidate.
   - Enforce a **minimum spatial separation distance ($D_{\text{sep}} \ge 600\text{ m}$)**: suppress all remaining candidate points within 600m of any already-selected site.
   - Repeat until the target candidate count (e.g., top 10 sites) is satisfied.

---

## 6. Before-and-After Scenario Evaluation
To quantitatively measure the utility of the recommendations, the network is evaluated under two scenarios:
1. **Baseline Scenario:** Existing mapped stations only.
2. **Proposed Scenario:** Existing stations combined with the 10 recommended candidate sites.

Coverage is computed using circular Euclidean buffers at **500m**, **1km**, and **2km** service radii.
- **Absolute Coverage Gain ($\Delta A$):**
  $$\Delta A = A_{\text{proposed}} - A_{\text{baseline}}$$
- **Absolute Percentage Point Gain ($\Delta P$):**
  $$\Delta P = P_{\text{proposed}} - P_{\text{baseline}}$$
- **Relative Improvement Percentage ($\text{RelGain}$):**
  $$\text{RelGain} = \frac{P_{\text{proposed}} - P_{\text{baseline}}}{P_{\text{baseline}}} \times 100\% \quad (\text{or } 100\% \text{ if } P_{\text{baseline}} = 0\%)$$
