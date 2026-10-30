"""
Master Execution Pipeline for EV Charging Station Site Selection
Coordinates data acquisition, validation, preprocessing, coverage analysis,
multi-criteria suitability evaluation, candidate selection, before-and-after
scenario evaluation, and publication map generation.
"""

import os
import sys
import argparse
from typing import Dict, Any

from src.utils import load_config, ensure_directories
from src.data_acquisition import (
    fetch_study_area_boundary,
    fetch_road_network,
    fetch_existing_charging_stations,
    fetch_points_of_interest,
    fetch_population_data,
)
from src.preprocessing import preprocess_all
from src.coverage_analysis import analyze_all_coverage_scenarios
from src.suitability_analysis import generate_spatial_grid, compute_suitability_scores
from src.candidate_selection import generate_candidate_locations
from src.evaluation import compare_before_after, save_evaluation_outputs
from src.mapping import export_all_maps


def run_pipeline(config_path: str = "config/settings.yaml") -> Dict[str, Any]:
    """Execute the full end-to-end Geospatial Data Analytics pipeline."""
    print("=" * 70)
    print("  EV CHARGING STATION SITE SELECTION USING GEOSPATIAL ANALYTICS")
    print("  University GDA Course Project | Project ID: 49")
    print("=" * 70)

    # 1. Load configuration and ensure directories
    config = load_config(config_path)
    ensure_directories(config)
    city = config["study_area"]["city"]
    state = config["study_area"]["state"]
    print(f"\n[Phase 1] Initializing pipeline for study area: {city}, {state}")

    # 2. Data Acquisition
    print("\n[Phase 2] Data Acquisition (OpenStreetMap & Public Sources)...")
    boundary_raw = fetch_study_area_boundary(config)
    roads_raw = fetch_road_network(boundary_raw, config)
    chargers_raw = fetch_existing_charging_stations(boundary_raw, config)
    pois_raw = fetch_points_of_interest(boundary_raw, config)
    pop_raw = fetch_population_data(boundary_raw, config)

    # 3. Preprocessing and CRS Projection
    print("\n[Phase 3] Preprocessing, Coordinate Normalization & Metric CRS Projection...")
    boundary_proj, roads_proj, chargers_proj, pois_proj, projected_crs, quality_df = preprocess_all(
        boundary_raw, roads_raw, chargers_raw, pois_raw, config
    )
    print(f"Data Quality Summary:\n{quality_df.to_string(index=False)}")

    # 4. Coverage Analysis across scenarios
    print("\n[Phase 4] Baseline Coverage Analysis (500m, 1km, 2km buffers)...")
    thresholds = config["analysis"]["coverage_thresholds_m"]
    covered_dict, uncovered_dict, coverage_summary_df = analyze_all_coverage_scenarios(
        chargers_proj, boundary_proj, thresholds
    )
    print(f"Coverage Summary across scenarios:\n{coverage_summary_df.to_string(index=False)}")

    tables_dir = config["outputs"]["tables_dir"]
    coverage_summary_df.to_csv(os.path.join(tables_dir, "baseline_coverage_summary.csv"), index=False)

    # 5. Multi-Criteria Suitability Analysis
    print("\n[Phase 5] Multi-Criteria Suitability Scoring (250m Spatial Mesh)...")
    grid_size = config["analysis"].get("grid_resolution_meters", 250.0)
    grid_proj = generate_spatial_grid(boundary_proj, cell_size_m=grid_size)
    print(f"Generated {len(grid_proj)} spatial evaluation cells intersecting study area.")

    scored_grid_proj = compute_suitability_scores(
        grid_proj, boundary_proj, roads_proj, chargers_proj, pois_proj, pop_raw, config
    )
    suit_counts = scored_grid_proj["suitability_class"].value_counts().to_dict()
    print(f"Suitability Distribution: {suit_counts}")

    # Export scored grid to GeoJSON in EPSG:4326 for GIS / Web Dashboard
    from src.utils import safe_to_crs
    grid_wgs84 = safe_to_crs(scored_grid_proj.drop(columns=["centroid"]), "EPSG:4326")
    grid_wgs84.to_file(os.path.join(config["data_sources"]["processed_dir"], "suitability_grid.geojson"), driver="GeoJSON")

    # 6. Candidate Site Generation & Ranking
    print("\n[Phase 6] Candidate Site Generation & Spatial Dispersion Filtering...")
    candidates_proj, candidate_table = generate_candidate_locations(scored_grid_proj, pois_proj, config)
    print(f"Selected {len(candidate_table)} spatially dispersed candidate locations.")
    print(candidate_table[["candidate_id", "latitude", "longitude", "suitability_score", "recommendation_priority"]].to_string(index=False))

    candidate_table.to_csv(os.path.join(tables_dir, "ranked_candidate_sites.csv"), index=False)
    cand_wgs84 = safe_to_crs(candidates_proj, "EPSG:4326")
    cand_wgs84.to_file(os.path.join(tables_dir, "candidate_locations.geojson"), driver="GeoJSON")

    # 7. Before-and-After Scenario Evaluation
    print("\n[Phase 7] Before-and-After Scenario Evaluation...")
    comparison_df, metrics_dict = compare_before_after(
        chargers_proj, candidates_proj, boundary_proj, thresholds
    )
    save_evaluation_outputs(comparison_df, metrics_dict, config)
    print(f"Scenario Improvement Summary:\n{comparison_df[['scenario_threshold', 'baseline_coverage_pct', 'proposed_coverage_pct', 'absolute_pct_gain']].to_string(index=False)}")

    # 8. Static Cartographic Map Exports
    print("\n[Phase 8] Generating 8 Publication-Quality Cartographic Maps...")
    export_all_maps(
        boundary_proj=boundary_proj,
        roads_proj=roads_proj,
        chargers_proj=chargers_proj,
        pois_proj=pois_proj,
        covered_dict=covered_dict,
        uncovered_dict=uncovered_dict,
        scored_grid_proj=scored_grid_proj,
        candidates_proj=candidates_proj,
        projected_crs=projected_crs,
        config=config,
    )

    print("\n" + "=" * 70)
    print("  PIPELINE EXECUTION COMPLETED SUCCESSFULLY!")
    print(f"  Artifacts stored in: {config['outputs']['maps_dir']} and {config['outputs']['tables_dir']}")
    print("=" * 70 + "\n")

    return {
        "status": "success",
        "city": city,
        "existing_chargers": len(chargers_proj) if chargers_proj is not None else 0,
        "recommended_candidates": len(candidate_table),
        "projected_crs": projected_crs,
        "grid_cells": len(scored_grid_proj),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EV Charging Station Site Selection Pipeline")
    parser.add_argument("--config", type=str, default="config/settings.yaml", help="Path to settings YAML")
    args = parser.parse_args()

    run_pipeline(args.config)
