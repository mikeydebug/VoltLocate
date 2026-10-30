"""
Unit tests for buffer-based coverage and underserved area analysis.
"""

import pytest
import geopandas as gpd
from shapely.geometry import box, Point

from src.coverage_analysis import compute_buffer_coverage, analyze_all_coverage_scenarios


def test_compute_buffer_coverage_empty_chargers():
    # 2000m x 2000m study area = 4 sq km
    boundary_geom = box(0, 0, 2000, 2000)
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary_geom], crs="EPSG:32643")
    empty_chargers = gpd.GeoDataFrame(geometry=[], crs="EPSG:32643")

    covered, uncovered, metrics = compute_buffer_coverage(empty_chargers, boundary_gdf, distance_threshold_m=1000.0)

    assert metrics["station_count"] == 0
    assert metrics["covered_area_sqkm"] == 0.0
    assert metrics["coverage_percentage"] == 0.0
    assert metrics["total_area_sqkm"] == 4.0
    assert metrics["uncovered_area_sqkm"] == 4.0
    assert len(covered) == 0
    assert len(uncovered) == 1


def test_compute_buffer_coverage_with_station():
    boundary_geom = box(0, 0, 2000, 2000)
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary_geom], crs="EPSG:32643")
    station_pt = Point(1000, 1000)  # Dead center
    chargers_gdf = gpd.GeoDataFrame({"id": [1]}, geometry=[station_pt], crs="EPSG:32643")

    covered, uncovered, metrics = compute_buffer_coverage(chargers_gdf, boundary_gdf, distance_threshold_m=500.0)

    # 500m radius circle area = pi * 500^2 approx 785,398 sq m = 0.785 sq km
    assert metrics["station_count"] == 1
    assert pytest.approx(metrics["covered_area_sqkm"], 0.01) == 0.785
    assert metrics["coverage_percentage"] > 0.0
    assert metrics["coverage_percentage"] < 100.0
    assert len(covered) == 1


def test_analyze_all_coverage_scenarios():
    boundary_geom = box(0, 0, 3000, 3000)
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary_geom], crs="EPSG:32643")
    chargers_gdf = gpd.GeoDataFrame({"id": [1]}, geometry=[Point(1500, 1500)], crs="EPSG:32643")

    thresholds = [500.0, 1000.0, 2000.0]
    cov_dict, uncov_dict, summary_df = analyze_all_coverage_scenarios(chargers_gdf, boundary_gdf, thresholds)

    assert len(summary_df) == 3
    # Increasing threshold must monotonically increase covered area
    areas = summary_df["covered_area_sqkm"].tolist()
    assert areas[0] < areas[1] < areas[2]
