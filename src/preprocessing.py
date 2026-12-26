"""
Preprocessing Pipeline Module
Coordinates projection, geometric validation, cleaning, clipping,
and normalization across all spatial layers.
"""

import os
from typing import Dict, Any, Tuple
import pandas as pd
import geopandas as gpd

from src.utils import determine_projected_crs, safe_to_crs, record_metadata
from src.data_validation import (
    validate_and_repair_geometry,
    detect_and_remove_duplicate_chargers,
    clip_to_study_area,
    generate_data_quality_report,
)


def preprocess_all(
    boundary_gdf: gpd.GeoDataFrame,
    roads_gdf: gpd.GeoDataFrame,
    chargers_gdf: gpd.GeoDataFrame,
    pois_gdf: gpd.GeoDataFrame,
    config: Dict[str, Any]
) -> Tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, str, pd.DataFrame]:
    """
    Run the end-to-end preprocessing workflow:
    1. Determine projected UTM CRS.
    2. Clean, repair geometries, and clip to boundary.
    3. Remove duplicate charging stations.
    4. Categorize road hierarchy and POIs.
    5. Save processed layers to data/processed/.
    6. Return projected layers, projected CRS string, and data quality summary report.
    """
    processed_dir = config.get("data_sources", {}).get("processed_dir", "data/processed")
    os.makedirs(processed_dir, exist_ok=True)

    # 1. Determine projected metric CRS (Never do buffer/distance in lat/lon EPSG:4326!)
    projected_crs = determine_projected_crs(boundary_gdf, config)
    print(f"[Preprocessing] Selected Projected Metric CRS: {projected_crs}")

    quality_records = []

    # 2. Preprocess Boundary
    b_clean, b_stats = validate_and_repair_geometry(boundary_gdf)
    b_proj = safe_to_crs(b_clean, projected_crs)
    quality_records.append({
        "layer": "study_area_boundary",
        "initial_count": b_stats["initial_records"],
        "empty_dropped": b_stats["empty_geometries_dropped"],
        "repaired": b_stats["invalid_geometries_repaired"],
        "duplicates_removed": 0,
        "final_count": len(b_proj),
    })

    # 3. Preprocess Existing Charging Stations
    c_clean, c_stats = validate_and_repair_geometry(chargers_gdf)
    c_clipped = clip_to_study_area(c_clean, b_clean) if not c_clean.empty else c_clean
    c_dedup, dup_count = detect_and_remove_duplicate_chargers(c_clipped, distance_threshold_m=25.0, projected_crs=projected_crs)
    c_proj = safe_to_crs(c_dedup, projected_crs) if not c_dedup.empty else c_dedup
    quality_records.append({
        "layer": "existing_charging_stations",
        "initial_count": c_stats["initial_records"],
        "empty_dropped": c_stats["empty_geometries_dropped"],
        "repaired": c_stats["invalid_geometries_repaired"],
        "duplicates_removed": dup_count,
        "final_count": len(c_proj) if c_proj is not None else 0,
    })

    # 4. Preprocess Road Network
    r_clean, r_stats = validate_and_repair_geometry(roads_gdf)
    r_clipped = clip_to_study_area(r_clean, b_clean)
    r_proj = safe_to_crs(r_clipped, projected_crs)

    # Road hierarchy classification
    major_types = {"motorway", "trunk", "primary", "secondary", "tertiary"}
    if "highway" in r_proj.columns:
        r_proj["road_class"] = r_proj["highway"].apply(
            lambda h: "major" if any(mt in str(h).lower() for mt in major_types) else "local"
        )
    else:
        r_proj["road_class"] = "local"

    quality_records.append({
        "layer": "road_network",
        "initial_count": r_stats["initial_records"],
        "empty_dropped": r_stats["empty_geometries_dropped"],
        "repaired": r_stats["invalid_geometries_repaired"],
        "duplicates_removed": 0,
        "final_count": len(r_proj),
    })

    # 5. Preprocess POIs
    p_clean, p_stats = validate_and_repair_geometry(pois_gdf)
    p_clipped = clip_to_study_area(p_clean, b_clean) if not p_clean.empty else p_clean
    p_proj = safe_to_crs(p_clipped, projected_crs) if not p_clipped.empty else p_clipped
    quality_records.append({
        "layer": "points_of_interest",
        "initial_count": p_stats["initial_records"],
        "empty_dropped": p_stats["empty_geometries_dropped"],
        "repaired": p_stats["invalid_geometries_repaired"],
        "duplicates_removed": 0,
        "final_count": len(p_proj) if p_proj is not None else 0,
    })

    # 6. Save Processed Layers to GeoJSON in EPSG:4326 for GIS portability
    b_clean.to_file(os.path.join(processed_dir, "boundary_processed.geojson"), driver="GeoJSON")
    safe_to_crs(r_proj, "EPSG:4326").to_file(os.path.join(processed_dir, "roads_processed.geojson"), driver="GeoJSON")
    if c_proj is not None and not c_proj.empty:
        safe_to_crs(c_proj, "EPSG:4326").to_file(os.path.join(processed_dir, "chargers_processed.geojson"), driver="GeoJSON")
    else:
        gpd.GeoDataFrame(
            columns=["station_id", "name", "operator", "source", "verification_status", "data_provenance", "geometry"],
            geometry="geometry",
            crs="EPSG:4326",
        ).to_file(os.path.join(processed_dir, "chargers_processed.geojson"), driver="GeoJSON")
    if p_proj is not None and not p_proj.empty:
        safe_to_crs(p_proj, "EPSG:4326").to_file(os.path.join(processed_dir, "pois_processed.geojson"), driver="GeoJSON")

    quality_df = generate_data_quality_report(quality_records)
    tables_dir = config.get("outputs", {}).get("tables_dir", "outputs/tables")
    os.makedirs(tables_dir, exist_ok=True)
    quality_df.to_csv(os.path.join(tables_dir, "data_quality_summary.csv"), index=False)

    print("[Preprocessing] Layer preprocessing and geometric sanitization completed successfully.")
    return b_proj, r_proj, c_proj, p_proj, projected_crs, quality_df
