"""
Unit tests for multi-criteria suitability analysis and weight normalization.
"""

import pytest
import numpy as np
import geopandas as gpd
from shapely.geometry import Point, box

from src.suitability_analysis import (
    validate_and_renormalize_weights,
    generate_spatial_grid,
    compute_suitability_scores,
)


def test_validate_and_renormalize_weights_negative():
    bad_weights = {"coverage_gap": -0.1, "road_accessibility": 0.5, "destination_proximity": 0.6}
    with pytest.raises(ValueError, match="cannot be negative"):
        validate_and_renormalize_weights(bad_weights, has_population_data=True)


def test_validate_and_renormalize_weights_without_population():
    weights = {
        "coverage_gap": 0.35,
        "road_accessibility": 0.30,
        "destination_proximity": 0.20,
        "population_demand": 0.15,
    }
    renorm = validate_and_renormalize_weights(weights, has_population_data=False)

    assert renorm["population_demand"] == 0.0
    assert pytest.approx(sum(renorm.values()), 0.0001) == 1.0

    # Check exact expected proportions: 0.35/0.85, 0.30/0.85, 0.20/0.85
    assert pytest.approx(renorm["coverage_gap"], 0.001) == 0.35 / 0.85
    assert pytest.approx(renorm["road_accessibility"], 0.001) == 0.30 / 0.85
    assert pytest.approx(renorm["destination_proximity"], 0.001) == 0.20 / 0.85


def test_generate_spatial_grid():
    # 1000m x 1000m synthetic boundary
    boundary_geom = box(0, 0, 1000, 1000)
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary_geom], crs="EPSG:32643")

    grid_gdf = generate_spatial_grid(boundary_gdf, cell_size_m=500.0)
    # A 1000x1000 box with 500m cells yields 4 cells
    assert len(grid_gdf) == 4
    assert "cell_id" in grid_gdf.columns
    assert "centroid" in grid_gdf.columns


def test_compute_suitability_scores_bounds():
    boundary_geom = box(0, 0, 500, 500)
    boundary_gdf = gpd.GeoDataFrame(geometry=[boundary_geom], crs="EPSG:32643")
    grid_gdf = generate_spatial_grid(boundary_gdf, cell_size_m=250.0)

    # Empty chargers and pois
    chargers_gdf = gpd.GeoDataFrame(geometry=[], crs="EPSG:32643")
    pois_gdf = gpd.GeoDataFrame(geometry=[], crs="EPSG:32643")
    roads_gdf = gpd.GeoDataFrame(geometry=[], crs="EPSG:32643")

    config = {
        "analysis": {
            "suitability_weights": {"coverage_gap": 0.35, "road_accessibility": 0.35, "destination_proximity": 0.30},
            "suitability_classes": {"low": [0, 40], "moderate": [40, 70], "high": [70, 100]}
        }
    }

    scored = compute_suitability_scores(grid_gdf, boundary_gdf, roads_gdf, chargers_gdf, pois_gdf, None, config)

    assert "suitability_score" in scored.columns
    assert "suitability_class" in scored.columns
    assert (scored["suitability_score"] >= 0.0).all()
    assert (scored["suitability_score"] <= 100.0).all()
