"""
Data Validation Module
Performs coordinate validation, duplicate detection, geometry validation/repair,
study area clipping, and generates data quality summary tables.
"""

from typing import Tuple, Dict, Any
import pandas as pd
import geopandas as gpd
from shapely.validation import make_valid
from shapely.geometry import Point, Polygon, MultiPolygon
from src.utils import is_valid_wgs84_coordinate, safe_to_crs


def validate_and_repair_geometry(gdf: gpd.GeoDataFrame) -> Tuple[gpd.GeoDataFrame, Dict[str, Any]]:
    """
    Validate geometries using shapely make_valid and drop invalid/empty geometries.
    Returns cleaned GeoDataFrame and a validation statistics dictionary.
    """
    stats = {
        "initial_records": len(gdf) if gdf is not None else 0,
        "empty_geometries_dropped": 0,
        "invalid_geometries_repaired": 0,
        "final_records": 0,
    }

    if gdf is None or gdf.empty:
        return gdf, stats

    # Drop null or empty geometries
    valid_mask = ~gdf.geometry.isna() & ~gdf.geometry.is_empty
    stats["empty_geometries_dropped"] = int((~valid_mask).sum())
    gdf_clean = gdf[valid_mask].copy()

    # Repair invalid geometries
    def _repair(geom):
        if geom is None or geom.is_empty:
            return geom
        if not geom.is_valid:
            stats["invalid_geometries_repaired"] += 1
            return make_valid(geom)
        return geom

    gdf_clean["geometry"] = gdf_clean["geometry"].apply(_repair)
    # Filter again in case repair left empty geometry
    gdf_clean = gdf_clean[~gdf_clean.geometry.is_empty & ~gdf_clean.geometry.isna()].copy()
    stats["final_records"] = len(gdf_clean)

    return gdf_clean, stats


def validate_coordinates_df(df: pd.DataFrame, lat_col: str = "latitude", lon_col: str = "longitude") -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Check latitude/longitude ranges, null island, and NaNs.
    """
    stats = {
        "initial_records": len(df),
        "invalid_coords_dropped": 0,
        "final_records": 0,
    }
    if df.empty or lat_col not in df.columns or lon_col not in df.columns:
        stats["final_records"] = len(df)
        return df, stats

    valid_mask = df.apply(lambda row: is_valid_wgs84_coordinate(row[lat_col], row[lon_col]), axis=1)
    stats["invalid_coords_dropped"] = int((~valid_mask).sum())
    clean_df = df[valid_mask].copy()
    stats["final_records"] = len(clean_df)

    return clean_df, stats


def detect_and_remove_duplicate_chargers(
    gdf_chargers: gpd.GeoDataFrame,
    distance_threshold_m: float = 20.0,
    projected_crs: str = "EPSG:32643"
) -> Tuple[gpd.GeoDataFrame, int]:
    """
    Identify duplicate charging stations located within a small distance threshold (default 20m).
    Distance calculation is strictly performed in a projected metric CRS.
    """
    if gdf_chargers is None or len(gdf_chargers) <= 1:
        return gdf_chargers, 0

    # Project to metric CRS for accurate distance evaluation
    projected = safe_to_crs(gdf_chargers, projected_crs)
    initial_count = len(projected)

    # Spatial deduplication
    indices_to_drop = set()
    geoms = projected.geometry.tolist()
    n = len(geoms)

    for i in range(n):
        if i in indices_to_drop:
            continue
        for j in range(i + 1, n):
            if j in indices_to_drop:
                continue
            if geoms[i].distance(geoms[j]) <= distance_threshold_m:
                indices_to_drop.add(j)

    cleaned_projected = projected.drop(index=list(indices_to_drop))
    # Return in original CRS
    cleaned_gdf = safe_to_crs(cleaned_projected, gdf_chargers.crs)
    duplicates_removed = initial_count - len(cleaned_gdf)

    return cleaned_gdf, duplicates_removed


def clip_to_study_area(
    gdf: gpd.GeoDataFrame,
    boundary_gdf: gpd.GeoDataFrame
) -> gpd.GeoDataFrame:
    """
    Clip features strictly to the study area boundary polygon.
    Ensures identical CRS before clipping.
    """
    if gdf is None or gdf.empty or boundary_gdf is None or boundary_gdf.empty:
        return gdf

    # Match CRS
    target_crs = boundary_gdf.crs
    gdf_projected = safe_to_crs(gdf, target_crs)

    # Perform geometric clip
    clipped = gpd.clip(gdf_projected, boundary_gdf)
    return safe_to_crs(clipped, gdf.crs)


def generate_data_quality_report(validation_records: list) -> pd.DataFrame:
    """
    Assemble a tabular data quality summary for inclusion in documentation and reports.
    """
    return pd.DataFrame(validation_records)
