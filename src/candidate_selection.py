"""
Candidate Site Generation and Spatial Ranking Module
Applies multi-criteria spatial constraints and a greedy spatial dispersion algorithm
to recommend spatially separated, high-scoring candidate EV charging locations.
"""

from typing import Dict, Any, Tuple, List, Optional
import os
import numpy as np
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from scipy.spatial import cKDTree

from src.utils import safe_to_crs


def generate_candidate_locations(
    scored_grid_gdf: gpd.GeoDataFrame,
    pois_proj: Optional[gpd.GeoDataFrame],
    config: Dict[str, Any]
) -> Tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """
    Select top candidate EV charging sites using spatial filtering and dispersion:
    1. Filter cells by minimum suitability score and road proximity constraints.
    2. Filter cells too close to existing charging stations.
    3. Greedily select top-scoring sites while enforcing minimum separation distance.
    4. Compute proximity metrics, priority classifications, and human-readable rationales.
    5. Return GeoDataFrame (projected) and tabular DataFrame with WGS84 lat/lons.
    """
    cand_conf = config.get("analysis", {}).get("candidate_generation", {})
    top_n = cand_conf.get("top_n_candidates", 10)
    min_separation_m = cand_conf.get("min_separation_meters", 600.0)
    min_dist_existing_m = cand_conf.get("min_distance_from_existing_m", 400.0)
    max_dist_road_m = cand_conf.get("max_distance_to_road_m", 120.0)
    min_score = cand_conf.get("min_suitability_score", 50.0)

    # 1. Filter eligible cells
    eligible = scored_grid_gdf[
        (scored_grid_gdf["suitability_score"] >= min_score) &
        (scored_grid_gdf["dist_to_road_m"] <= max_dist_road_m) &
        (scored_grid_gdf["dist_to_existing_charger_m"] >= min_dist_existing_m)
    ].copy()

    # Fallback if filters are too restrictive in low-data / sparse environments
    if len(eligible) < top_n:
        print("[Candidate Selection] Relaxing road distance and score constraints to ensure sufficient candidate coverage.")
        eligible = scored_grid_gdf[
            (scored_grid_gdf["dist_to_existing_charger_m"] >= min_dist_existing_m)
        ].copy()

    # Sort descending by suitability score
    eligible = eligible.sort_values(by="suitability_score", ascending=False).reset_index(drop=True)

    # 2. Greedy Spatial Dispersion
    selected_indices = []
    selected_coords = []

    for idx, row in eligible.iterrows():
        pt = row["centroid"]
        pt_coord = np.array([pt.x, pt.y])

        if len(selected_coords) == 0:
            selected_indices.append(idx)
            selected_coords.append(pt_coord)
        else:
            # Check distance to all already selected candidates
            dists = [np.linalg.norm(pt_coord - sc) for sc in selected_coords]
            if min(dists) >= min_separation_m:
                selected_indices.append(idx)
                selected_coords.append(pt_coord)

        if len(selected_indices) >= top_n:
            break

    candidates_proj = eligible.loc[selected_indices].copy().reset_index(drop=True)

    # 3. Enhance with coordinates and local POI counts
    # Project centroids to WGS84 for lat/long reporting
    centroid_gdf = gpd.GeoDataFrame(
        candidates_proj[["cell_id"]],
        geometry=candidates_proj["centroid"],
        crs=candidates_proj.crs
    ).to_crs("EPSG:4326")

    lats = [pt.y for pt in centroid_gdf.geometry]
    lons = [pt.x for pt in centroid_gdf.geometry]

    # Calculate POI density within 500m
    nearby_poi_counts = []
    if pois_proj is not None and not pois_proj.empty:
        poi_coords = np.array([[p.x, p.y] for p in pois_proj.geometry])
        poi_tree = cKDTree(poi_coords)
        for pt_coord in selected_coords:
            count = len(poi_tree.query_ball_point(pt_coord, r=500.0))
            nearby_poi_counts.append(count)
    else:
        nearby_poi_counts = [0] * len(candidates_proj)

    # 4. Construct Candidate Records
    records = []
    cand_geometries = []

    for i in range(len(candidates_proj)):
        row = candidates_proj.iloc[i]
        cid = f"CAND_{i+1:02d}"
        score = float(row["suitability_score"])
        lat = round(lats[i], 6)
        lon = round(lons[i], 6)
        poi_count = nearby_poi_counts[i]
        road_dist = float(row["dist_to_road_m"])
        charger_dist = float(row["dist_to_existing_charger_m"])

        priority = "High Priority" if score >= 70.0 else "Moderate Priority"

        # Rationale string
        rationale_parts = []
        if charger_dist >= 2000.0:
            rationale_parts.append(f"Fills significant service gap ({round(charger_dist, 0):.0f}m from nearest existing charger)")
        else:
            rationale_parts.append(f"Provides infill coverage ({round(charger_dist, 0):.0f}m from existing charger)")

        rationale_parts.append(f"High road proximity ({round(road_dist, 0):.0f}m to road)")

        if poi_count > 0:
            rationale_parts.append(f"{poi_count} commercial/public destinations within 500m")

        rationale = "; ".join(rationale_parts) + "."

        records.append({
            "candidate_id": cid,
            "latitude": lat,
            "longitude": lon,
            "suitability_score": score,
            "recommendation_priority": priority,
            "nearest_existing_station_dist_m": round(charger_dist, 1),
            "nearest_road_dist_m": round(road_dist, 1),
            "nearby_poi_count_500m": poi_count,
            "coverage_gap_score": float(row["coverage_gap_score"]),
            "road_accessibility_score": float(row["road_score"]),
            "poi_proximity_score": float(row["poi_score"]),
            "selection_rationale": rationale,
        })
        cand_geometries.append(row["centroid"])

    cand_table = pd.DataFrame(records)
    cand_gdf = gpd.GeoDataFrame(cand_table, geometry=cand_geometries, crs=candidates_proj.crs)

    return cand_gdf, cand_table
