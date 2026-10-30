"""
Utility functions for Coordinate Reference Systems (CRS), configuration loading,
file I/O, geometry projections, and metadata persistence.
"""

import os
import json
import yaml
from datetime import datetime
from typing import Dict, Any, Optional
import geopandas as gpd
from shapely.geometry import Point


def load_config(config_path: str = "config/settings.yaml") -> Dict[str, Any]:
    """Load and parse the YAML configuration file."""
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file not found at: {config_path}")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return config


def ensure_directories(config: Dict[str, Any]) -> None:
    """Ensure all required data, output, and metadata directories exist."""
    dirs_to_create = [
        config.get("data_sources", {}).get("cache_dir", "data/raw"),
        config.get("data_sources", {}).get("processed_dir", "data/processed"),
        config.get("data_sources", {}).get("metadata_dir", "data/metadata"),
        config.get("outputs", {}).get("maps_dir", "outputs/maps"),
        config.get("outputs", {}).get("tables_dir", "outputs/tables"),
        config.get("outputs", {}).get("reports_dir", "outputs/reports"),
        config.get("outputs", {}).get("metrics_dir", "outputs/metrics"),
    ]
    for d in dirs_to_create:
        os.makedirs(d, exist_ok=True)


def determine_projected_crs(gdf: gpd.GeoDataFrame, config: Dict[str, Any]) -> str:
    """
    Determine the appropriate metric Projected Coordinate Reference System (CRS).
    
    If auto_detect_utm is True, attempts to use GeoPandas estimate_utm_crs().
    Falls back to the configured fallback_projected_crs (e.g., EPSG:32643 for Raichur).
    
    Never calculate buffers, areas, or distances directly in unprojected EPSG:4326!
    """
    study_conf = config.get("study_area", {})
    auto_detect = study_conf.get("auto_detect_utm", True)
    fallback = study_conf.get("fallback_projected_crs", "EPSG:32643")

    if auto_detect and gdf is not None and not gdf.empty:
        try:
            # Ensure the input has a CRS (assume EPSG:4326 if not set)
            if gdf.crs is None:
                gdf_wgs84 = gdf.set_crs("EPSG:4326")
            else:
                gdf_wgs84 = gdf.to_crs("EPSG:4326")
            estimated_crs = gdf_wgs84.estimate_utm_crs()
            if estimated_crs is not None:
                return str(estimated_crs)
        except Exception as e:
            print(f"[CRS Warning] Could not auto-estimate UTM CRS: {e}. Using fallback {fallback}.")

    return str(fallback)


def safe_to_crs(gdf: gpd.GeoDataFrame, target_crs: str) -> gpd.GeoDataFrame:
    """
    Safely project GeoDataFrame to target CRS.
    If gdf has no CRS, it defaults to EPSG:4326 before projecting.
    """
    if gdf is None or gdf.empty:
        return gdf
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    if str(gdf.crs).upper() == str(target_crs).upper():
        return gdf
    return gdf.to_crs(target_crs)


def get_unified_geometry(gdf: gpd.GeoDataFrame):
    """Safely obtain the merged union geometry using union_all() or unary_union fallback."""
    if gdf is None or gdf.empty:
        return None
    if hasattr(gdf, "union_all"):
        return gdf.union_all()
    return gdf.unary_union


def is_valid_wgs84_coordinate(lat: float, lon: float) -> bool:
    """
    Validate that latitude is in [-90, 90] and longitude is in [-180, 180],
    and neither is null/NaN or (0,0) null-island.
    """
    if lat is None or lon is None:
        return False
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (ValueError, TypeError):
        return False

    import math
    if math.isnan(lat_f) or math.isnan(lon_f) or math.isinf(lat_f) or math.isinf(lon_f):
        return False

    if abs(lat_f) < 1e-6 and abs(lon_f) < 1e-6:
        # Null Island (0,0) is typically an invalid geocode indicator
        return False

    return (-90.0 <= lat_f <= 90.0) and (-180.0 <= lon_f <= 180.0)


def record_metadata(
    metadata_dir: str,
    dataset_name: str,
    source: str,
    crs: str,
    num_records: int,
    geographic_extent: Dict[str, float],
    attributes: list,
    known_limitations: str,
    is_real: bool = True,
    extra_info: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Record data integrity metadata in data/metadata/<dataset_name>.json.
    Every dataset consumed or generated in this project is strictly audited.
    """
    os.makedirs(metadata_dir, exist_ok=True)
    metadata = {
        "dataset_name": dataset_name,
        "source": source,
        "retrieval_date": datetime.now().isoformat(),
        "crs": str(crs),
        "num_records": int(num_records),
        "geographic_extent": geographic_extent,
        "attributes": attributes,
        "known_limitations": known_limitations,
        "data_provenance": "real" if is_real else "synthetic/mock",
        "extra_info": extra_info or {},
    }
    filepath = os.path.join(metadata_dir, f"{dataset_name}_metadata.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    return filepath
