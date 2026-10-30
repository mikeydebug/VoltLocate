"""
Evaluation and Scenario Comparison Module
Evaluates before-and-after spatial coverage gains resulting from proposed candidate sites.
Generates comparative metric tables and JSON summaries.
"""

from typing import Dict, Any, List, Tuple
import os
import json
import pandas as pd
import geopandas as gpd
from shapely.ops import unary_union

from src.coverage_analysis import compute_buffer_coverage
from src.utils import safe_to_crs


def compare_before_after(
    existing_chargers_proj: gpd.GeoDataFrame,
    candidate_chargers_proj: gpd.GeoDataFrame,
    boundary_proj: gpd.GeoDataFrame,
    thresholds_m: List[float]
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Perform rigorous before-and-after scenario comparison:
    - Baseline: Existing mapped charging stations only.
    - Proposed Scenario: Existing charging stations + Recommended Candidate sites.
    
    Computes absolute and relative coverage area improvements across all distance thresholds.
    """
    existing_count = len(existing_chargers_proj) if existing_chargers_proj is not None else 0
    candidate_count = len(candidate_chargers_proj) if candidate_chargers_proj is not None else 0
    total_count = existing_count + candidate_count

    # Combine existing and candidate stations
    if existing_count > 0 and candidate_count > 0:
        combined_geoms = list(existing_chargers_proj.geometry) + list(candidate_chargers_proj.geometry)
        combined_proj = gpd.GeoDataFrame(geometry=combined_geoms, crs=boundary_proj.crs)
    elif candidate_count > 0:
        combined_proj = candidate_chargers_proj.copy()
    else:
        combined_proj = existing_chargers_proj.copy() if existing_count > 0 else gpd.GeoDataFrame(geometry=[], crs=boundary_proj.crs)

    comparison_records = []
    summary_dict = {
        "existing_station_count": existing_count,
        "candidate_station_count": candidate_count,
        "combined_station_count": total_count,
        "scenarios": {}
    }

    for t in thresholds_m:
        # 1. Baseline coverage
        _, _, base_m = compute_buffer_coverage(existing_chargers_proj, boundary_proj, t)
        # 2. Combined proposed coverage
        _, _, prop_m = compute_buffer_coverage(combined_proj, boundary_proj, t)

        base_cov_sqkm = base_m["covered_area_sqkm"]
        base_cov_pct = base_m["coverage_percentage"]
        prop_cov_sqkm = prop_m["covered_area_sqkm"]
        prop_cov_pct = prop_m["coverage_percentage"]

        abs_gain_sqkm = round(prop_cov_sqkm - base_cov_sqkm, 3)
        abs_gain_pct_points = round(prop_cov_pct - base_cov_pct, 2)

        if base_cov_pct > 0:
            rel_gain_pct = round(((prop_cov_pct - base_cov_pct) / base_cov_pct) * 100.0, 1)
        else:
            rel_gain_pct = 100.0 if prop_cov_pct > 0 else 0.0

        scenario_label = f"{int(t)}m" if t < 1000 else f"{t/1000:g}km"

        record = {
            "scenario_threshold": scenario_label,
            "threshold_meters": float(t),
            "study_area_sqkm": base_m["total_area_sqkm"],
            "existing_stations": existing_count,
            "baseline_coverage_sqkm": base_cov_sqkm,
            "baseline_coverage_pct": base_cov_pct,
            "proposed_total_stations": total_count,
            "proposed_coverage_sqkm": prop_cov_sqkm,
            "proposed_coverage_pct": prop_cov_pct,
            "absolute_area_gain_sqkm": abs_gain_sqkm,
            "absolute_pct_gain": abs_gain_pct_points,
            "relative_improvement_pct": rel_gain_pct,
        }
        comparison_records.append(record)
        summary_dict["scenarios"][scenario_label] = record

    comparison_df = pd.DataFrame(comparison_records)
    return comparison_df, summary_dict


def save_evaluation_outputs(
    comparison_df: pd.DataFrame,
    summary_dict: Dict[str, Any],
    config: Dict[str, Any]
) -> None:
    """Save comparison table to CSV and metrics to JSON."""
    tables_dir = config.get("outputs", {}).get("tables_dir", "outputs/tables")
    metrics_dir = config.get("outputs", {}).get("metrics_dir", "outputs/metrics")
    os.makedirs(tables_dir, exist_ok=True)
    os.makedirs(metrics_dir, exist_ok=True)

    csv_path = os.path.join(tables_dir, "before_after_coverage_comparison.csv")
    json_path = os.path.join(metrics_dir, "coverage_metrics.json")

    comparison_df.to_csv(csv_path, index=False)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary_dict, f, indent=2)

    print(f"[Evaluation] Saved comparison table to: {csv_path}")
    print(f"[Evaluation] Saved coverage metrics to: {json_path}")
