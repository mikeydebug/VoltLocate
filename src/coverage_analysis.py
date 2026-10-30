"""
Coverage Analysis Module
Performs buffer and distance-based coverage evaluations for EV charging stations
in a projected metric CRS across multiple configurable thresholds (500m, 1km, 2km).
Computes geometric area coverage, uncovered/underserved areas, and coverage statistics.
"""

from typing import Dict, Any, List, Tuple
import json
import geopandas as gpd
import pandas as pd
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union
from src.utils import safe_to_crs, get_unified_geometry


def compute_buffer_coverage(
    chargers_proj: gpd.GeoDataFrame,
    boundary_proj: gpd.GeoDataFrame,
    distance_threshold_m: float
) -> Tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, Dict[str, float]]:
    """
    Compute service coverage buffers and uncovered/underserved regions for a given distance threshold (in metres).
    Strictly performed in a projected metric CRS (e.g. UTM).
    
    Returns:
    - covered_gdf: GeoDataFrame containing the covered polygon (intersected with boundary)
    - uncovered_gdf: GeoDataFrame containing the underserved polygon (boundary difference coverage)
    - metrics: Dictionary of coverage metrics (area in sq km, percentage)
    """
    boundary_geom = get_unified_geometry(boundary_proj)
    total_area_sqm = boundary_geom.area
    total_area_sqkm = total_area_sqm / 1e6

    # When 0 charging stations are mapped
    if chargers_proj is None or chargers_proj.empty:
        covered_gdf = gpd.GeoDataFrame(geometry=[], crs=boundary_proj.crs)
        uncovered_gdf = gpd.GeoDataFrame(
            [{"name": "Underserved Study Area", "geometry": boundary_geom}],
            crs=boundary_proj.crs
        )
        metrics = {
            "threshold_m": float(distance_threshold_m),
            "station_count": 0,
            "total_area_sqkm": round(total_area_sqkm, 3),
            "covered_area_sqkm": 0.0,
            "uncovered_area_sqkm": round(total_area_sqkm, 3),
            "coverage_percentage": 0.0,
            "coverage_notes": "No mapped charging stations in study area. Straight-line buffer coverage is 0.0%."
        }
        return covered_gdf, uncovered_gdf, metrics

    # Create buffers in metric projected CRS
    buffers = [pt.buffer(distance_threshold_m) for pt in chargers_proj.geometry]
    unified_buffers = unary_union(buffers)

    # Intersect with study boundary to clip strictly inside
    covered_geom = unified_buffers.intersection(boundary_geom)
    uncovered_geom = boundary_geom.difference(unified_buffers)

    covered_area_sqm = covered_geom.area if not covered_geom.is_empty else 0.0
    covered_area_sqkm = covered_area_sqm / 1e6
    uncovered_area_sqkm = max(0.0, total_area_sqkm - covered_area_sqkm)
    coverage_pct = (covered_area_sqkm / total_area_sqkm * 100.0) if total_area_sqkm > 0 else 0.0

    # Wrap into GeoDataFrames
    cov_geoms = [covered_geom] if (covered_geom and not covered_geom.is_empty) else []
    uncov_geoms = [uncovered_geom] if (uncovered_geom and not uncovered_geom.is_empty) else []

    covered_gdf = gpd.GeoDataFrame(
        [{"threshold_m": distance_threshold_m, "geometry": g} for g in cov_geoms],
        crs=boundary_proj.crs
    )
    uncovered_gdf = gpd.GeoDataFrame(
        [{"status": "underserved", "geometry": g} for g in uncov_geoms],
        crs=boundary_proj.crs
    )

    metrics = {
        "threshold_m": float(distance_threshold_m),
        "station_count": len(chargers_proj),
        "total_area_sqkm": round(total_area_sqkm, 3),
        "covered_area_sqkm": round(covered_area_sqkm, 3),
        "uncovered_area_sqkm": round(uncovered_area_sqkm, 3),
        "coverage_percentage": round(coverage_pct, 2),
        "coverage_notes": "Calculated via projected circular Euclidean buffer approximation."
    }

    return covered_gdf, uncovered_gdf, metrics


def analyze_all_coverage_scenarios(
    chargers_proj: gpd.GeoDataFrame,
    boundary_proj: gpd.GeoDataFrame,
    thresholds_m: List[float]
) -> Tuple[Dict[float, gpd.GeoDataFrame], Dict[float, gpd.GeoDataFrame], pd.DataFrame]:
    """
    Run coverage analysis across all configured distance scenarios (e.g. 500m, 1000m, 2000m).
    Returns dictionaries of covered and uncovered GeoDataFrames keyed by threshold,
    and a summary DataFrame.
    """
    covered_dict = {}
    uncovered_dict = {}
    metrics_list = []

    for t in thresholds_m:
        c_gdf, u_gdf, m = compute_buffer_coverage(chargers_proj, boundary_proj, t)
        covered_dict[t] = c_gdf
        uncovered_dict[t] = u_gdf
        metrics_list.append(m)

    summary_df = pd.DataFrame(metrics_list)
    return covered_dict, uncovered_dict, summary_df
