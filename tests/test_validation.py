"""
Unit tests for data validation, coordinate checks, duplicate detection, and geometry repair.
"""

import pytest
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, Polygon, MultiPolygon
from shapely import wkt

from src.utils import is_valid_wgs84_coordinate
from src.data_validation import (
    validate_and_repair_geometry,
    validate_coordinates_df,
    detect_and_remove_duplicate_chargers,
    clip_to_study_area,
)


def test_is_valid_wgs84_coordinate():
    # Valid coordinates (Raichur, Karnataka, India)
    assert is_valid_wgs84_coordinate(16.2056, 77.3556) is True
    assert is_valid_wgs84_coordinate(0.5, 0.5) is True

    # Invalid coordinates
    assert is_valid_wgs84_coordinate(95.0, 77.0) is False   # Lat > 90
    assert is_valid_wgs84_coordinate(-91.0, 50.0) is False  # Lat < -90
    assert is_valid_wgs84_coordinate(16.0, 190.0) is False  # Lon > 180
    assert is_valid_wgs84_coordinate(16.0, -185.0) is False # Lon < -180
    assert is_valid_wgs84_coordinate(0.0, 0.0) is False     # Null island
    assert is_valid_wgs84_coordinate(None, 77.0) is False
    assert is_valid_wgs84_coordinate(float('nan'), 77.0) is False


def test_validate_and_repair_geometry():
    # Construct synthetic self-intersecting polygon (bowtie)
    bowtie = wkt.loads("POLYGON((0 0, 0 2, 2 0, 2 2, 0 0))")
    assert not bowtie.is_valid

    gdf = gpd.GeoDataFrame({"id": [1, 2], "geometry": [bowtie, None]}, crs="EPSG:4326")
    clean_gdf, stats = validate_and_repair_geometry(gdf)

    assert stats["empty_geometries_dropped"] == 1
    assert stats["invalid_geometries_repaired"] == 1
    assert stats["final_records"] == 1
    assert clean_gdf.iloc[0].geometry.is_valid


def test_detect_and_remove_duplicate_chargers():
    # Two stations within 10 meters of each other in UTM Zone 43N
    pt1 = Point(750000, 1790000)
    pt2 = Point(750005, 1790005)  # ~7 meters away
    pt3 = Point(751000, 1791000)  # ~1400 meters away

    gdf = gpd.GeoDataFrame({"station_id": ["S1", "S2", "S3"]}, geometry=[pt1, pt2, pt3], crs="EPSG:32643")
    cleaned, dup_count = detect_and_remove_duplicate_chargers(gdf, distance_threshold_m=20.0, projected_crs="EPSG:32643")

    assert dup_count == 1
    assert len(cleaned) == 2
    assert "S1" in cleaned["station_id"].values
    assert "S3" in cleaned["station_id"].values


def test_clip_to_study_area():
    boundary_poly = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    b_gdf = gpd.GeoDataFrame({"name": ["Study Area"]}, geometry=[boundary_poly], crs="EPSG:32643")

    # Point inside and point outside
    pts = [Point(5, 5), Point(15, 15)]
    p_gdf = gpd.GeoDataFrame({"id": ["in", "out"]}, geometry=pts, crs="EPSG:32643")

    clipped = clip_to_study_area(p_gdf, b_gdf)
    assert len(clipped) == 1
    assert clipped.iloc[0]["id"] == "in"
