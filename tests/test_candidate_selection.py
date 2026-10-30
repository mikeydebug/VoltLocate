"""
Unit tests for candidate site selection, spatial dispersion, and before-and-after evaluation.
"""

import pytest
import geopandas as gpd
import pandas as pd
from shapely.geometry import box, Point

from src.candidate_selection import generate_candidate_locations
from src.evaluation import compare_before_after


def test_candidate_selection_spatial_dispersion():
    # Create 5 synthetic cells along a line
    pts = [Point(0, 0), Point(200, 0), Point(700, 0), Point(800, 0), Point(1500, 0)]
    scores = [90.0, 85.0, 80.0, 75.0, 70.0]

    grid_gdf = gpd.GeoDataFrame({
        "cell_id": [f"C_{i}" for i in range(5)],
        "suitability_score": scores,
        "dist_to_road_m": [20.0, 20.0, 30.0, 25.0, 10.0],
        "dist_to_existing_charger_m": [1000.0] * 5,
        "coverage_gap_score": [80.0] * 5,
        "road_score": [85.0] * 5,
        "poi_score": [70.0] * 5,
        "centroid": pts,
    }, geometry=[box(p.x - 10, p.y - 10, p.x + 10, p.y + 10) for p in pts], crs="EPSG:32643")

    config = {
        "analysis": {
            "candidate_generation": {
                "top_n_candidates": 3,
                "min_separation_meters": 500.0,
                "min_distance_from_existing_m": 200.0,
                "max_distance_to_road_m": 100.0,
                "min_suitability_score": 50.0,
            }
        }
    }

    cand_gdf, cand_table = generate_candidate_locations(grid_gdf, None, config)

    # With min_separation_meters = 500:
    # 1. Point at 0 chosen (score 90)
    # 2. Point at 200 is skipped because dist(200, 0) = 200 < 500
    # 3. Point at 700 chosen because dist(700, 0) = 700 >= 500 (score 80)
    # 4. Point at 800 skipped because dist(800, 700) = 100 < 500
    # 5. Point at 1500 chosen because dist(1500, 700) = 800 >= 500 (score 70)
    assert len(cand_table) == 3
    assert cand_table.iloc[0]["candidate_id"] == "CAND_01"
    assert cand_table.iloc[0]["suitability_score"] == 90.0
    assert cand_table.iloc[1]["suitability_score"] == 80.0
    assert cand_table.iloc[2]["suitability_score"] == 70.0


def test_compare_before_after():
    boundary_geom = box(0, 0, 3000, 3000)
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary_geom], crs="EPSG:32643")

    existing_chargers = gpd.GeoDataFrame(geometry=[], crs="EPSG:32643")
    candidate_chargers = gpd.GeoDataFrame(geometry=[Point(1500, 1500)], crs="EPSG:32643")

    thresholds = [1000.0]
    comparison_df, summary_dict = compare_before_after(
        existing_chargers, candidate_chargers, boundary_gdf, thresholds
    )

    assert len(comparison_df) == 1
    row = comparison_df.iloc[0]
    assert row["baseline_coverage_pct"] == 0.0
    assert row["proposed_coverage_pct"] > 0.0
    assert row["absolute_pct_gain"] == row["proposed_coverage_pct"]
    assert row["existing_stations"] == 0
    assert row["proposed_total_stations"] == 1
