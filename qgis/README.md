# QGIS Desktop GIS Integration Guide
**EV Charging Station Site Selection Using Geospatial Data Analytics**  
**Project ID: 49 | University Coursework**

---

## 1. Overview
This project produces standard open geospatial files (`GeoJSON` and `GeoPackage`) that seamlessly open in **QGIS** (Quantum GIS), the industry-standard open-source Geographic Information System.

All spatial layers can be directly dragged and dropped into QGIS for interactive 2D/3D inspection, spatial overlay, styling, and cartographic print layout creation.

---

## 2. Installing QGIS Desktop

### macOS (Apple Silicon / Intel)
- **Homebrew (Recommended):**
  ```bash
  brew install --cask qgis
  ```
- **Official Standalone Installer:**  
  Download the latest macOS installer from the [Official QGIS Download Portal](https://qgis.org/download/).

### Windows
- Download the standalone installer (`QGIS-OSGeo4W-Setup.exe`) from [qgis.org](https://qgis.org).

### Linux (Ubuntu/Debian)
```bash
sudo apt update
sudo apt install qgis qgis-plugin-grass
```

---

## 3. Project Spatial Layers & Paths

| Layer Description | Relative File Path | Geometry Type | CRS |
| :--- | :--- | :--- | :--- |
| **Study Area Boundary** | `data/processed/boundary_processed.geojson` | Polygon / MultiPolygon | EPSG:4326 (WGS84) |
| **Driveable Road Network** | `data/processed/roads_processed.geojson` | LineString / MultiLineString | EPSG:4326 (WGS84) |
| **Points of Interest (POIs)**| `data/processed/pois_processed.geojson` | Point | EPSG:4326 (WGS84) |
| **Existing EV Chargers** | `data/processed/chargers_processed.geojson` | Point | EPSG:4326 (WGS84) |
| **Suitability Evaluation Grid** | `data/processed/suitability_grid.geojson` | Polygon (250m mesh) | EPSG:4326 (WGS84) |
| **Recommended Candidate Sites** | `outputs/tables/candidate_locations.geojson` | Point | EPSG:4326 (WGS84) |

---

## 4. Step-by-Step QGIS Workflow

### Step 1: Launch QGIS & Set Project CRS
1. Open QGIS.
2. In the bottom-right corner, click on the **Current CRS** button (default is usually `EPSG:4326`).
3. Set the Project CRS to **`WGS 84 / UTM zone 43N` (EPSG: 32643)** for accurate on-the-fly metric projection and distortion-free distance measurement across Raichur, Karnataka.
4. Click **Apply** and **OK**.

### Step 2: Add Basemap Tiles
1. In the **Browser Panel** on the left, expand **XYZ Tiles**.
2. Double-click **OpenStreetMap** (or add Google Road / CartoDB Positron) to add a contextual basemap.

### Step 3: Load Vector Layers
1. Open the project root directory in Finder/File Explorer.
2. Drag and drop the following files into the QGIS **Layers Panel**:
   - `data/processed/boundary_processed.geojson`
   - `data/processed/roads_processed.geojson`
   - `data/processed/pois_processed.geojson`
   - `data/processed/suitability_grid.geojson`
   - `outputs/tables/candidate_locations.geojson`

### Step 4: Layer Styling Instructions

#### A. Study Area Boundary
- Right-click layer → **Properties** → **Symbology**.
- Change Symbol layer type to **Outline: Simple Line**.
- Stroke color: Dark Navy (`#1e3a8a`), Stroke width: `0.8 mm`.

#### B. Road Network
- Right-click layer → **Properties** → **Symbology**.
- Select **Categorized** renderer.
- Value column: `road_class`.
  - `major`: Dark grey (`#374151`), width `0.6 mm`.
  - `local`: Light grey (`#9ca3af`), width `0.3 mm`, opacity `70%`.

#### C. Multi-Criteria Suitability Grid
- Right-click `suitability_grid` → **Properties** → **Symbology**.
- Select **Categorized** renderer.
- Value column: `suitability_class`.
  - **High Suitability**: Fill color Dark Forest Green (`#15803d`), Stroke: No Pen, Opacity: `60%`.
  - **Moderate Suitability**: Fill color Amber/Orange (`#f59e0b`), Stroke: No Pen, Opacity: `60%`.
  - **Low Suitability**: Fill color Slate Grey (`#cbd5e1`), Stroke: No Pen, Opacity: `40%`.

#### D. Recommended Candidate Locations
- Right-click `candidate_locations` → **Properties** → **Symbology**.
- Select **Simple Marker**.
  - Shape: Star or Circle.
  - Fill color: Crimson Red (`#dc2626`), Stroke color: White (`#ffffff`), Stroke width: `0.4 mm`, Size: `4.5 mm`.
- Go to **Labels** tab:
  - Select **Single Labels**.
  - Value: `candidate_id`.
  - Font: Bold, size `9 pt`.
  - Text Buffer: Enable 1mm white buffer for high contrast against background roads.

---

## 5. Exporting Print Layouts (Maps for Reports)
1. Go to menu bar: **Project** → **New Print Layout...** (Name it `EV_Site_Selection_Raichur`).
2. Click **Add Map** button on the left toolbar and drag a rectangle over the canvas.
3. Click **Add Legend** to place the styled symbology legend in an empty corner.
4. Click **Add Scale Bar** and configure units to **Kilometers** (segments: 2 left, 2 right).
5. Click **Add North Arrow** to orient the cartographic view.
6. Click **Add Label** to insert title, student details, course name, and data attribution.
7. Click **Layout** → **Export as Image** (`PNG`, 300 DPI) or **Export as PDF**.
8. Save the project file via **Project** → **Save As...** (`qgis/ev_site_selection_raichur.qgz`).

---

## 6. Verifying Metric Distances in QGIS
To verify straight-line buffer distances computed by our Python pipeline:
1. Select the **Measure Line** tool (or press `Ctrl+Shift+M`).
2. Ensure units are set to **Meters**.
3. Measure distance between any candidate site (e.g., `CAND_01`) and the nearest road or POI.
4. The measured distance matches the `nearest_road_dist_m` and `nearest_existing_station_dist_m` columns recorded in `outputs/tables/ranked_candidate_sites.csv`.
