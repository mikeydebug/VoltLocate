# Project Limitations, Assumptions & Technical Caveats
**EV Charging Station Site Selection Using Geospatial Data Analytics**  
**Project ID: 49 | B.Tech CSE Coursework**

---

## 1. Overview
In academic and industrial Geospatial Data Science, an analysis is only as defensible as the transparency of its assumptions. 

While this project utilizes genuine geospatial methods and authentic OpenStreetMap datasets, the candidate sites identified are **preliminary planning hotspots**, not shovel-ready construction sites. This document details the technical, electrical, and socio-economic limitations inherent in the methodology.

---

## 2. Spatial & Data Limitations

### A. OpenStreetMap Crowdsourced Coverage & Freshness
- **Mechanism:** OpenStreetMap relies on voluntary public contributions. Coverage density varies widely between metropolitan centers (e.g. Bengaluru, Delhi) and emerging tier-2/3 cities (e.g. Raichur).
- **Impact:** Live queries to OpenStreetMap (`amenity=charging_station`, `amenity=charging_point`, `man_made=charging_station`) yielded **0** EV records across Raichur (excluding 1 non-EV `amenity=device_charging_station` phone charger), even though real stations (e.g., Ather Energy, YoCharge/Chatura Energies, Tata Power, Statiq, Zeon) operate in the region.
- **Handling:** The project does not fabricate coordinates. It merges live OSM results with a separate verified dataset (`data/external/verified_charging_stations.csv`, currently 3 stations with exact published coordinates) and deduplicates within 25 metres in `EPSG:32643`. Additional listings awaiting exact GPS pin verification are documented in `data/external/README.md`.

### B. Straight-Line Euclidean Distance vs Road Network Travel Distance
- **Mechanism:** The coverage buffers (500m, 1km, 2km) and MCDA proximity calculations rely on Euclidean (straight-line) distance in projected UTM Zone 43N coordinates.
- **Limitation:** In the physical world, vehicles travel along street centerlines and are constrained by:
  - Railway crossings (e.g., Raichur railway line dividing north and south wards).
  - One-way traffic restrictions and dual-carriageway medians.
  - Natural barriers (e.g., water bodies, drainage nullahs, and rocky terrain).
- **Distinction:** A location 800 metres away in Euclidean space may require a 2.5 km driving detour. Network service area analysis (isochrones / network service polygons) should be performed during detailed feasibility studies.

### C. Evaluation Mesh Resolution (250m Spatial Cells)
- Discretizing the urban landscape into 250m x 250m cells balances computational tractability with spatial nuance.
- However, micro-spatial urban details (e.g., pedestrian sidewalk widths, individual building setbacks, and driveways) occur at resolutions $< 10\text{ m}$.

---

## 3. Engineering & Grid Feasibility Limitations

### A. Electrical Grid Capacity & Substation Proximity
- **Critical Requirement:** A commercial DC Fast Charging station (e.g., Dual Gun 60 kW – 120 kW CCS2) imposes heavy inductive electrical loads on local distribution networks.
- **Current Limitation:** Geospatial layers depicting 11 kV / 33 kV distribution lines, substation locations, and available transformer headrooms (under **GESCOM** - Gulbarga Electricity Supply Company Limited in Raichur) are proprietary utility data and are not publicly published on OpenStreetMap.
- **Implication:** A candidate location with a 99% GIS suitability score may be located on a low-voltage feeder that cannot support a 100 kVA transformer upgrade without substantial capital investment.

### B. Land Ownership, Tenure & Zoning Bylaws
- **Limitation:** OpenStreetMap records land use types (e.g., commercial, residential) but does not record cadastral land parcel ownership (municipal land, state government, Waqf, railway land, or private title).
- **Implication:** A proposed candidate point could fall on privately owned property where leasing costs are prohibitive or where municipal development bylaws prohibit commercial vehicle parking.

### C. Physical Site Feasibility & Civil Constraints
Preliminary GIS points cannot evaluate:
- Minimum turning radiuses for 4-wheeler EVs.
- Vehicular ingress and egress visibility at blind intersections.
- Flood-risk during intense monsoon downpours.
- Available physical bay dimensions for simultaneous parking.

---

## 4. Multi-Criteria Model Sensitivity

### A. Subjective Weighting Assumptions
- The baseline weights:
  - Coverage Gap: 35% (Renormalized to ~41.2%)
  - Road Accessibility: 30% (Renormalized to ~35.3%)
  - Destination Proximity: 20% (Renormalized to ~23.5%)
  - Population Demand: 15% (Renormalized to 0%)
- These weights reflect an exploratory planning perspective prioritizing network coverage and connectivity. A commercial Charge Point Operator (CPO) might prioritize POI proximity (revenue generation) over coverage gaps (equity).
- **Mitigation:** The interactive Streamlit dashboard exposes dynamic sliders allowing stakeholders to perform interactive sensitivity analysis and observe how candidate rankings adjust under differing planning priorities.

### B. Demographic Demand Proxy
- Granular, ward-level EV adoption statistics (RTO registration logs for two-wheelers vs four-wheelers) and income demographics are not published via public APIs.
- POIs and road classifications serve as proxies for commercial activity and traffic density, but cannot perfectly substitute for real vehicle dwell patterns.

---

## 5. Candidate Recommendations vs Approved Construction Sites
> [!IMPORTANT]
> **Summary Statement for Evaluators & Municipal Planners:**  
> The candidates produced by this pipeline represent **GIS-identified high-potential macro-zones**. They significantly narrow the search space from an entire 96 km² municipality down to 10 actionable coordinates. However, field ground-truthing, GESCOM electrical grid load studies, structural parking inspections, and municipal zoning clearances are obligatory prerequisites before site commissioning.
