# Comprehensive GDA Viva Voce Questions & Answers
**EV Charging Station Site Selection Using Geospatial Data Analytics**  
**Course: Geospatial Data Analytics (GDA) | B.Tech CSE | Project ID: 49**

---

### Q1. What is the core problem this project addresses?
**Answer:** The project addresses the spatial planning challenge of identifying optimal candidate locations for public Electric Vehicle (EV) charging stations. It seeks to resolve range anxiety and spatial inequality by deploying a data-driven GIS framework that targets underserved areas, ensures road connectivity, and clusters around high-dwell destinations.

---

### Q2. What is the difference between a Geographic Coordinate System (GCS) and a Projected Coordinate System (PCS)?
**Answer:**
- **GCS (e.g., EPSG:4326 / WGS 84):** Represents locations on a three-dimensional spherical/ellipsoidal Earth using angular units (degrees of latitude and longitude). Distance between degrees changes depending on latitude.
- **PCS (e.g., EPSG:32643 / UTM Zone 43N):** Projects the curved Earth surface onto a two-dimensional flat plane using linear units (metres). It allows accurate measurement of distances, buffer radii, and land areas.

---

### Q3. Why can we NOT compute metre-based buffers directly on EPSG:4326?
**Answer:** If you execute a buffer operation on EPSG:4326 with distance = 500, GIS software interprets the distance as **500 degrees**, not 500 metres. Even if you attempt degree-to-metre conversion ($1^\circ \approx 111\text{ km}$), one degree of longitude shrinks toward the poles ($\cos(\text{latitude})$), resulting in severely distorted, non-circular elliptical buffers. Metric operations must always be performed in a Projected CRS.

---

### Q4. Which Projected Coordinate System was chosen for Raichur, Karnataka, and why?
**Answer:** **`EPSG:32643` (WGS 84 / UTM Zone 43N)**. India spans UTM zones 42N through 46N. Raichur (longitude $\approx 77.35^\circ\text{ E}$) falls within UTM Zone 43N ($72^\circ\text{ E}$ to $78^\circ\text{ E}$). In this zone, conformal transverse Mercator projection minimizes scale distortion to less than 0.04% across the study area.

---

### Q5. What is Multi-Criteria Decision Analysis (MCDA) in GIS?
**Answer:** MCDA is a spatial decision-making technique where multiple spatial layers (criteria/factors) representing opportunities and constraints are standardized to a common numerical scale, multiplied by stakeholder weights, and summed to produce a composite suitability surface.

---

### Q6. Which criteria were selected for your suitability model and why?
**Answer:**
1. **Coverage Gap (35%):** Distance from existing chargers. Maximizes geographical equity and avoids redundant over-saturation.
2. **Road Accessibility (30%):** Proximity to the driveable road network. Ensures EV drivers can reach the chargers without traversing unpaved or inaccessible terrain.
3. **Destination Proximity (20%):** Proximity to commercial and public POIs (markets, hospitals, transit terminals). Aligns charging with vehicle dwell times.
4. **Population Demand Proxy (15%):** Residential customer density.

---

### Q7. How does your pipeline handle the absence of population data?
**Answer:** Through **transparent weight renormalization**. If ward-level population data is missing, rather than inventing synthetic numbers, its weight ($w_{\text{pop}} = 0.15$) is set to 0. The remaining active weights are divided by their active sum ($0.85$), renormalizing them to strictly sum to 1.0 (Coverage Gap $\approx 41.2\%$, Road Access $\approx 35.3\%$, POI Proximity $\approx 23.5\%$).

---

### Q8. Why must individual factor scores be normalized before computing suitability?
**Answer:** The criteria have completely different raw units and ranges: distance to roads ranges from 0 to 300 metres, distance to chargers ranges from 0 to 3,000 metres, and POI counts are discrete integers. Normalization transforms each factor into a dimensionless continuous scale of **0 to 100**, where 100 consistently represents maximum suitability.

---

### Q9. What is the direction of your normalization functions?
**Answer:**
- **Road Accessibility:** Inverted normalization: $\left(1 - \frac{d}{d_{\text{max}}}\right) \times 100$. Closer to roads yields a higher score.
- **POI Proximity:** Inverted normalization: $\left(1 - \frac{d}{d_{\text{max}}}\right) \times 100$. Closer to destinations yields a higher score.
- **Coverage Gap:** Direct normalization: $\frac{d}{d_{\text{max}}} \times 100$. Farther from existing stations represents a larger gap, thus yielding a higher score.

---

### Q10. What is buffer analysis and what are its limitations?
**Answer:** Buffer analysis generates a zone of specified radius around a point, line, or polygon geometry. In our project, circular buffers of 500m, 1km, and 2km represent station service reaches.  
**Limitation:** Circular buffers assume straight-line (Euclidean) access as the crow flies. In reality, drivers travel along streets, facing one-way rules, traffic signals, and railway barriers. Road-network service areas (isochrones) provide a more realistic but computationally intensive alternative.

---

### Q11. How does your candidate site selection algorithm prevent spatial clustering?
**Answer:** It implements a **Greedy Maximum Dispersion Algorithm**. Selecting solely by top suitability score would group all 10 candidates in the same high-density downtown blocks. Our algorithm sorts eligible candidates by score and iteratively selects candidate points while enforcing a **minimum spatial separation distance (600 metres)** between any two recommendations.

---

### Q12. Why did OpenStreetMap return 0 EV charging stations in Raichur, and how did you handle real stations like Ather or Tata Power?
**Answer:** OpenStreetMap relies on voluntary crowdsourcing. Even after querying the live Overpass API (`amenity=charging_station`, `amenity=charging_point`, `man_made=charging_station`) across the entire Raichur district, OSM currently contains **0** mapped EV stations (only 1 non-EV `amenity=device_charging_station` phone charger, which our pipeline explicitly excludes). To avoid undercounting real infrastructure without fabricating pins, VoltLocate merges live OSM data with a separate **verified supplemental dataset** (`data/external/verified_charging_stations.csv`) containing exact published coordinates (Ather Space Gowshala Road, Santoshi's Raichur Hub/YoCharge, and Tata Bellad Showroom/Tata Power) and deduplicates them within **25 metres** in projected UTM Zone 43N (`EPSG:32643`).

---

### Q13. What is the difference between a Spatial Join and a Spatial Clip?
**Answer:**
- **Spatial Join (`gpd.sjoin`):** Combines attributes from two layers based on their topological relationship (e.g., finding which ward polygon contains a charging station point).
- **Spatial Clip (`gpd.clip`):** Cuts a vector layer to the exact boundary of a polygonal mask, trimming line and polygon geometries that cross the border and discarding features outside.

---

### Q14. What data structures accelerate spatial proximity queries in your code?
**Answer:** We utilize **`scipy.spatial.cKDTree`**. A k-dimensional tree partitions metric coordinate space hierarchically, reducing the nearest-neighbor search complexity from $O(N \cdot M)$ brute-force down to $O(M \log N)$.

---

### Q15. How are "Underserved Areas" defined geometrically in your pipeline?
**Answer:** Geometrically, the underserved area is computed as the **set-theoretic difference** between the study area administrative polygon ($A_{\text{boundary}}$) and the union of all existing station service buffers ($B_{\text{chargers}}$):
$$\text{Underserved Area} = A_{\text{boundary}} \setminus \bigcup_{i} B_{\text{charger}, i}$$

---

### Q16. What coverage metrics are calculated in the before-and-after evaluation?
**Answer:**
1. **Total study area** ($\text{km}^2$).
2. **Covered area before vs after** ($\text{km}^2$ and $\%$).
3. **Absolute area improvement** ($\Delta\text{km}^2$).
4. **Absolute percentage point gain** ($\Delta\%$).
5. **Relative improvement percentage** ($\frac{\text{After} - \text{Before}}{\text{Before}} \times 100\%$).

---

### Q17. In your Raichur run, what were the quantitative coverage gains?
**Answer:**
At baseline, with **3 verified existing charging stations** (OSM: 0, Verified External: 3), coverage was **2.23%** (500m), **7.79%** (1km), and **24.57%** (2km). After adding the **10 recommended candidate locations** (13 total stations):
- **500m Service Radius:** **2.23%** ($2.135\text{ km}^2$) → **9.76%** ($9.364\text{ km}^2$) [`+7.53` percentage points / `+337.7%` relative].
- **1km Service Radius:** **7.79%** ($7.468\text{ km}^2$) → **27.53%** ($26.402\text{ km}^2$) [`+19.74` percentage points / `+253.4%` relative].
- **2km Service Radius:** **24.57%** ($23.569\text{ km}^2$) → **63.62%** ($61.026\text{ km}^2$) [`+39.05` percentage points / `+158.9%` relative].

---

### Q18. What is the difference between geometric area coverage and population coverage?
**Answer:** Geometric area coverage measures the percentage of physical land area within a service buffer. Population coverage measures the percentage of the resident population living within that buffer. In unevenly populated cities, 20% land coverage in the urban core could potentially serve 65% of the total population.

---

### Q19. What physical and electrical constraints cannot be resolved by GIS alone?
**Answer:**
1. **Electrical Grid Capacity:** Proximity to 11kV/33kV distribution lines and transformer headroom under DISCOMs (e.g. GESCOM).
2. **Land Tenure:** Ownership titles (public vs private land) and right-of-way permissions.
3. **Civil Feasibility:** Physical parking stall dimensions, vehicular turning radius, and flood risk.

---

### Q20. If you were to transition this prototype into production for a municipal authority, what would be the next engineering steps?
**Answer:**
1. Integrate utility distribution GIS data (substations and feeder lines from GESCOM).
2. Replace Euclidean circular buffers with network graph shortest-path routing (isochrones using `pandana` or `pgRouting`).
3. Incorporate real-time IoT charger occupancy telemetry and traffic sensor APIs (e.g. Google Roads or TomTom).
4. Integrate cadastral land parcel parcel-registry databases for automated land acquisition feasibility checks.
