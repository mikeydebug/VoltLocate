"""
Multi-Criteria Suitability Analysis Module
Generates a spatial evaluation mesh, calculates criteria factor scores (0-100),
handles weight validation and transparent renormalization, and evaluates composite
suitability across the study area.
"""

from typing import Dict, Any, Tuple, Optional
import numpy as np
import geopandas as gpd
import pandas as pd
from shapely.geometry import box, Point, Polygon
from scipy.spatial import cKDTree

from src.utils import safe_to_crs, get_unified_geometry


def validate_and_renormalize_weights(
    weights: Dict[str, float],
    has_population_data: bool = False
) -> Dict[str, float]:
    """
    Validate suitability factor weights:
    - Must be non-negative.
    - If population data is absent, transparently renormalize remaining weights so they sum to 1.0.
    - Otherwise, ensure weights sum to 1.0 (within float tolerance).
    """
    for key, val in weights.items():
        if val < 0:
            raise ValueError(f"Suitability weight for '{key}' cannot be negative: {val}")

    w = weights.copy()
    if not has_population_data:
        # Zero out population factor
        w["population_demand"] = 0.0

    active_sum = sum(w.values())
    if active_sum <= 0:
        raise ValueError("Sum of active suitability weights must be greater than zero.")

    # Renormalize to strictly sum to 1.0
    renormalized = {k: v / active_sum for k, v in w.items()}
    return renormalized


def generate_spatial_grid(
    boundary_proj: gpd.GeoDataFrame,
    cell_size_m: float = 250.0
) -> gpd.GeoDataFrame:
    """
    Create a regular square evaluation grid across the study area in projected metric CRS.
    Only cells intersecting the study area polygon are retained.
    """
    boundary_geom = get_unified_geometry(boundary_proj)
    minx, miny, maxx, maxy = boundary_geom.bounds

    x_coords = np.arange(minx, maxx + cell_size_m, cell_size_m)
    y_coords = np.arange(miny, maxy + cell_size_m, cell_size_m)

    grid_cells = []
    cell_ids = []
    cid = 1

    for x in x_coords:
        for y in y_coords:
            cell = box(x, y, x + cell_size_m, y + cell_size_m)
            if cell.intersects(boundary_geom):
                inter = cell.intersection(boundary_geom)
                if not inter.is_empty and inter.area > (cell.area * 0.1):  # Keep cells with >= 10% overlap
                    grid_cells.append(cell)
                    cell_ids.append(f"GRID_{cid:05d}")
                    cid += 1

    grid_gdf = gpd.GeoDataFrame(
        {"cell_id": cell_ids, "geometry": grid_cells},
        crs=boundary_proj.crs
    )
    # Calculate cell centroids for point-based spatial indexing
    grid_gdf["centroid"] = grid_gdf.geometry.centroid
    return grid_gdf


def compute_suitability_scores(
    grid_gdf: gpd.GeoDataFrame,
    boundary_proj: gpd.GeoDataFrame,
    roads_proj: gpd.GeoDataFrame,
    chargers_proj: Optional[gpd.GeoDataFrame],
    pois_proj: Optional[gpd.GeoDataFrame],
    population_proj: Optional[gpd.GeoDataFrame],
    config: Dict[str, Any]
) -> gpd.GeoDataFrame:
    """
    Perform Multi-Criteria Decision Analysis (MCDA) across the spatial grid.
    
    Factors (Normalized 0 - 100, higher = more suitable):
    1. Coverage Gap: distance from nearest existing charger (farther = higher score).
    2. Road Accessibility: distance to nearest road (closer = higher score).
    3. Destination Proximity: distance to nearest commercial/public POI (closer = higher score).
    4. Population Demand: population density proxy (if available).
    """
    raw_weights = config.get("analysis", {}).get("suitability_weights", {
        "coverage_gap": 0.35,
        "road_accessibility": 0.30,
        "destination_proximity": 0.20,
        "population_demand": 0.15,
    })

    has_pop = population_proj is not None and not population_proj.empty
    weights = validate_and_renormalize_weights(raw_weights, has_population_data=has_pop)
    print(f"[Suitability Analysis] Active normalized weights: {weights}")

    centroids = np.array([[pt.x, pt.y] for pt in grid_gdf["centroid"]])

    # 1. Coverage Gap Factor
    # Higher distance from existing charging stations = greater coverage gap = higher suitability
    max_gap_dist = 3000.0  # 3 km saturation distance
    if chargers_proj is not None and not chargers_proj.empty:
        charger_coords = np.array([[pt.x, pt.y] for pt in chargers_proj.geometry])
        charger_tree = cKDTree(charger_coords)
        dist_to_charger, _ = charger_tree.query(centroids)
        # Closer to existing charger -> lower coverage gap -> lower score
        gap_scores = np.clip(dist_to_charger / max_gap_dist, 0.0, 1.0) * 100.0
    else:
        # If 0 chargers exist, the entire study area represents an unserved gap
        dist_to_charger = np.full(len(grid_gdf), 9999.0)
        gap_scores = np.full(len(grid_gdf), 100.0)

    # 2. Road Accessibility Factor
    # Closer to road network = higher accessibility = higher score
    max_road_dist = 300.0  # Beyond 300m from a road, vehicle access is poor
    if roads_proj is not None and not roads_proj.empty:
        # Sample points along road geometries for fast spatial KD-tree distance
        road_pts = []
        for geom in roads_proj.geometry:
            if geom.geom_type == "LineString":
                # Sample every 50m along line
                length = geom.length
                if length > 0:
                    for d in np.arange(0, length, 50.0):
                        pt = geom.interpolate(d)
                        road_pts.append([pt.x, pt.y])
            elif geom.geom_type == "MultiLineString":
                for part in geom.geoms:
                    length = part.length
                    if length > 0:
                        for d in np.arange(0, length, 50.0):
                            pt = part.interpolate(d)
                            road_pts.append([pt.x, pt.y])
        
        if len(road_pts) > 0:
            road_tree = cKDTree(np.array(road_pts))
            dist_to_road, _ = road_tree.query(centroids)
            road_scores = (1.0 - np.clip(dist_to_road / max_road_dist, 0.0, 1.0)) * 100.0
        else:
            dist_to_road = np.zeros(len(grid_gdf))
            road_scores = np.full(len(grid_gdf), 50.0)
    else:
        dist_to_road = np.zeros(len(grid_gdf))
        road_scores = np.full(len(grid_gdf), 50.0)

    # 3. Destination Proximity Factor
    # Closer to commercial/public POIs = higher EV dwelling demand = higher score
    max_poi_dist = 1500.0  # 1.5 km destination influence
    if pois_proj is not None and not pois_proj.empty:
        poi_coords = np.array([[pt.x, pt.y] for pt in pois_proj.geometry])
        poi_tree = cKDTree(poi_coords)
        dist_to_poi, _ = poi_tree.query(centroids)
        poi_scores = (1.0 - np.clip(dist_to_poi / max_poi_dist, 0.0, 1.0)) * 100.0
    else:
        dist_to_poi = np.full(len(grid_gdf), 1500.0)
        poi_scores = np.full(len(grid_gdf), 50.0)

    # 4. Population Demand Factor
    if has_pop:
        # Placeholder for spatial population join if supplied
        pop_scores = np.full(len(grid_gdf), 50.0)
    else:
        pop_scores = np.zeros(len(grid_gdf))

    # Composite Weighted Suitability Score (0 to 100)
    composite_score = (
        weights["coverage_gap"] * gap_scores +
        weights["road_accessibility"] * road_scores +
        weights["destination_proximity"] * poi_scores +
        weights["population_demand"] * pop_scores
    )

    # Classification
    classes_conf = config.get("analysis", {}).get("suitability_classes", {
        "low": [0, 40],
        "moderate": [40, 70],
        "high": [70, 100]
    })
    low_max = classes_conf.get("low", [0, 40])[1]
    mod_max = classes_conf.get("moderate", [40, 70])[1]

    def _classify(s):
        if s < low_max:
            return "Low Suitability"
        elif s < mod_max:
            return "Moderate Suitability"
        return "High Suitability"

    result_gdf = grid_gdf.copy()
    result_gdf["dist_to_existing_charger_m"] = np.round(dist_to_charger, 1)
    result_gdf["dist_to_road_m"] = np.round(dist_to_road, 1)
    result_gdf["dist_to_poi_m"] = np.round(dist_to_poi, 1)
    result_gdf["coverage_gap_score"] = np.round(gap_scores, 2)
    result_gdf["road_score"] = np.round(road_scores, 2)
    result_gdf["poi_score"] = np.round(poi_scores, 2)
    result_gdf["suitability_score"] = np.round(composite_score, 2)
    result_gdf["suitability_class"] = result_gdf["suitability_score"].apply(_classify)

    return result_gdf
