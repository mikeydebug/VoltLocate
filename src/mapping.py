"""
Static Map Export Module
Generates 8 publication-quality cartographic figures for reports and academic presentation:
01_existing_charging_stations.png
02_coverage_500m.png
03_coverage_1km.png
04_coverage_2km.png
05_underserved_areas.png
06_suitability_map.png
07_recommended_candidates.png
08_before_after_comparison.png
"""

import os
from typing import Dict, Any, Optional
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend for headless file generation
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
import geopandas as gpd
from shapely.ops import unary_union

from src.utils import safe_to_crs, get_unified_geometry
from src.suitability_analysis import validate_and_renormalize_weights


def _add_cartographic_elements(ax, title: str, subtitle: str, attribution: str, crs_name: str):
    """Add professional title, subtitle, CRS tag, north arrow, and data attribution."""
    ax.set_title(f"{title}\n", fontsize=13, fontweight="bold", pad=12, loc="center")
    ax.text(0.5, 1.01, subtitle, transform=ax.transAxes, fontsize=9, ha="center", va="bottom", color="#444444")
    
    # Bottom attribution box
    attr_text = f"Data: OpenStreetMap contributors | CRS: {crs_name} | {attribution}"
    ax.text(0.5, -0.06, attr_text, transform=ax.transAxes, fontsize=7.5, ha="center", va="top", color="#666666")

    # North arrow in upper-right
    x, y, arrow_length = 0.94, 0.92, 0.08
    ax.annotate(
        "N", xy=(x, y + arrow_length), xytext=(x, y),
        arrowprops=dict(facecolor="#222222", width=2, headwidth=7),
        ha="center", va="center", fontsize=9, fontweight="bold",
        xycoords="axes fraction"
    )

    ax.set_axis_off()


def export_all_maps(
    boundary_proj: gpd.GeoDataFrame,
    roads_proj: gpd.GeoDataFrame,
    chargers_proj: Optional[gpd.GeoDataFrame],
    pois_proj: Optional[gpd.GeoDataFrame],
    covered_dict: Dict[float, gpd.GeoDataFrame],
    uncovered_dict: Dict[float, gpd.GeoDataFrame],
    scored_grid_proj: gpd.GeoDataFrame,
    candidates_proj: gpd.GeoDataFrame,
    projected_crs: str,
    config: Dict[str, Any]
) -> None:
    """
    Generate and save all 8 required analytical map artifacts into outputs/maps/.
    """
    maps_dir = config.get("outputs", {}).get("maps_dir", "outputs/maps")
    os.makedirs(maps_dir, exist_ok=True)
    city = config.get("study_area", {}).get("city", "Study Area")

    has_chargers = chargers_proj is not None and not chargers_proj.empty
    primary_thresh = config.get("analysis", {}).get("primary_coverage_threshold_m", 1000)

    # -------------------------------------------------------------
    # MAP 01: Existing Charging Infrastructure & Network
    # -------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10, 8), dpi=300)
    boundary_proj.boundary.plot(ax=ax, color="#1f2937", linewidth=2.0, zorder=2)
    roads_proj.plot(ax=ax, color="#9ca3af", linewidth=0.6, alpha=0.7, zorder=3)

    legend_elements = [
        Line2D([0], [0], color="#1f2937", lw=2, label="Study Area Boundary"),
        Line2D([0], [0], color="#9ca3af", lw=1, label="Driveable Road Network"),
    ]

    if pois_proj is not None and not pois_proj.empty:
        pois_proj.plot(ax=ax, color="#3b82f6", markersize=14, alpha=0.6, zorder=4)
        legend_elements.append(Line2D([0], [0], marker="o", color="w", markerfacecolor="#3b82f6", markersize=6, label=f"POIs ({len(pois_proj)})"))

    if has_chargers:
        chargers_proj.plot(ax=ax, color="#ef4444", markersize=60, marker="^", edgecolor="black", linewidth=1.0, zorder=5)
        for _, crow in chargers_proj.iterrows():
            pt = crow.geometry
            label = str(crow.get("operator") or crow.get("name") or "EV Charger")
            ax.annotate(
                label,
                xy=(pt.x, pt.y),
                xytext=(5, 5),
                textcoords="offset points",
                fontsize=6.5,
                fontweight="bold",
                color="#7f1d1d",
                bbox=dict(boxstyle="round,pad=0.18", facecolor="white", alpha=0.85, edgecolor="#ef4444", lw=0.6),
                zorder=6,
            )
        prov_counts = (
            chargers_proj["data_provenance"].value_counts().to_dict()
            if "data_provenance" in chargers_proj.columns
            else {}
        )
        osm_n = prov_counts.get("openstreetmap", 0)
        ext_n = prov_counts.get("verified_external", 0)
        legend_elements.append(Line2D([0], [0], marker="^", color="w", markerfacecolor="#ef4444", markeredgecolor="black", markersize=8, label=f"Existing Chargers ({len(chargers_proj)}: OSM {osm_n}, Verified {ext_n})"))
        status_sub = f"{city} - Existing EV Chargers: {len(chargers_proj)} (OSM: {osm_n} | Verified External: {ext_n})"
    else:
        status_sub = f"{city} - Baseline: 0 Existing EV Charging Stations (OSM + Verified)"
        legend_elements.append(Line2D([0], [0], marker="x", color="#ef4444", markersize=8, label="0 Existing Stations Found"))

    ax.legend(handles=legend_elements, loc="lower right", frameon=True, fontsize=8)
    _add_cartographic_elements(ax, f"Existing Infrastructure Map: {city}", status_sub, "OSM + Verified Operator/Directory Sources | Project ID: 49", projected_crs)
    plt.tight_layout()
    fig.savefig(os.path.join(maps_dir, "01_existing_charging_stations.png"))
    plt.close(fig)

    # -------------------------------------------------------------
    # MAPS 02, 03, 04: Coverage Scenarios (500m, 1km, 2km)
    # -------------------------------------------------------------
    thresh_files = {500.0: "02_coverage_500m.png", 1000.0: "03_coverage_1km.png", 2000.0: "04_coverage_2km.png"}
    for thresh, filename in thresh_files.items():
        fig, ax = plt.subplots(figsize=(10, 8), dpi=300)
        boundary_proj.boundary.plot(ax=ax, color="#1f2937", linewidth=2.0, zorder=2)
        roads_proj.plot(ax=ax, color="#d1d5db", linewidth=0.5, alpha=0.5, zorder=3)

        cov_gdf = covered_dict.get(thresh)
        cov_pct = 0.0
        if cov_gdf is not None and not cov_gdf.empty:
            cov_gdf.plot(ax=ax, color="#10b981", alpha=0.45, edgecolor="#059669", linewidth=1.0, zorder=4)
            b_geom = get_unified_geometry(boundary_proj)
            cov_pct = round((get_unified_geometry(cov_gdf).area / b_geom.area) * 100.0, 1) if b_geom.area > 0 else 0.0

        if has_chargers:
            chargers_proj.plot(ax=ax, color="#ef4444", markersize=45, marker="^", edgecolor="black", zorder=5)

        thresh_label = f"{int(thresh)}m" if thresh < 1000 else f"{thresh/1000:g}km"
        legend_elements = [
            Line2D([0], [0], color="#1f2937", lw=2, label="Study Boundary"),
            Patch(facecolor="#10b981", edgecolor="#059669", alpha=0.45, label=f"Covered Area ({cov_pct}%)"),
            Patch(facecolor="#f3f4f6", edgecolor="#9ca3af", label="Uncovered Area"),
        ]
        if has_chargers:
            legend_elements.append(Line2D([0], [0], marker="^", color="w", markerfacecolor="#ef4444", markeredgecolor="black", markersize=7, label="Charger Location"))

        ax.legend(handles=legend_elements, loc="lower right", frameon=True, fontsize=8)
        _add_cartographic_elements(
            ax,
            f"EV Charging Service Coverage: {thresh_label} Scenario",
            f"Circular Buffer Approximation ({thresh_label} radius) | Area Covered: {cov_pct}%",
            "Euclidean distance approximation; road network routing not represented.",
            projected_crs
        )
        plt.tight_layout()
        fig.savefig(os.path.join(maps_dir, filename))
        plt.close(fig)

    # -------------------------------------------------------------
    # MAP 05: Underserved Areas Map
    # -------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10, 8), dpi=300)
    boundary_proj.boundary.plot(ax=ax, color="#1f2937", linewidth=2.0, zorder=2)
    roads_proj.plot(ax=ax, color="#e5e7eb", linewidth=0.5, alpha=0.5, zorder=3)

    uncov_gdf = uncovered_dict.get(float(primary_thresh))
    if uncov_gdf is not None and not uncov_gdf.empty:
        uncov_gdf.plot(ax=ax, color="#f87171", alpha=0.35, edgecolor="#dc2626", linewidth=1.0, zorder=4)

    cov_gdf = covered_dict.get(float(primary_thresh))
    if cov_gdf is not None and not cov_gdf.empty:
        cov_gdf.plot(ax=ax, color="#34d399", alpha=0.5, edgecolor="#059669", linewidth=1.0, zorder=5)

    if has_chargers:
        chargers_proj.plot(ax=ax, color="#1e3a8a", markersize=45, marker="^", edgecolor="black", zorder=6)

    legend_elements = [
        Line2D([0], [0], color="#1f2937", lw=2, label="Study Boundary"),
        Patch(facecolor="#f87171", edgecolor="#dc2626", alpha=0.35, label="Underserved Area (Deficit)"),
        Patch(facecolor="#34d399", edgecolor="#059669", alpha=0.5, label="Served Area (1km Buffer)"),
    ]
    ax.legend(handles=legend_elements, loc="lower right", frameon=True, fontsize=8)
    _add_cartographic_elements(
        ax,
        f"Underserved Area Identification: {city}",
        f"Gaps Beyond {primary_thresh}m Service Reach of Existing Infrastructure",
        "Demonstrates spatial inequality in EV charging accessibility.",
        projected_crs
    )
    plt.tight_layout()
    fig.savefig(os.path.join(maps_dir, "05_underserved_areas.png"))
    plt.close(fig)

    # -------------------------------------------------------------
    # MAP 06: Multi-Criteria Suitability Map
    # -------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10, 8), dpi=300)
    boundary_proj.boundary.plot(ax=ax, color="#1f2937", linewidth=2.0, zorder=4)
    roads_proj.plot(ax=ax, color="#4b5563", linewidth=0.4, alpha=0.4, zorder=3)

    # Plot suitability grid
    color_map = {
        "High Suitability": "#15803d",
        "Moderate Suitability": "#f59e0b",
        "Low Suitability": "#cbd5e1"
    }
    scored_grid_proj.plot(
        ax=ax,
        color=scored_grid_proj["suitability_class"].map(color_map),
        alpha=0.65,
        edgecolor="none",
        zorder=2
    )

    legend_elements = [
        Line2D([0], [0], color="#1f2937", lw=2, label="Study Boundary"),
        Patch(facecolor="#15803d", alpha=0.7, label="High Suitability (Score ≥ 70)"),
        Patch(facecolor="#f59e0b", alpha=0.7, label="Moderate Suitability (40 - 70)"),
        Patch(facecolor="#cbd5e1", alpha=0.7, label="Low Suitability (< 40)"),
        Line2D([0], [0], color="#4b5563", lw=1, label="Road Network"),
    ]
    ax.legend(handles=legend_elements, loc="lower right", frameon=True, fontsize=8)
    raw_weights = config.get("analysis", {}).get("suitability_weights", {
        "coverage_gap": 0.35, "road_accessibility": 0.30, "destination_proximity": 0.20, "population_demand": 0.15
    })
    active_w = validate_and_renormalize_weights(raw_weights, has_population_data=False)
    w_subtitle = (
        f"Active Weights: Coverage Gap ({active_w['coverage_gap']*100:.1f}%), "
        f"Road Access ({active_w['road_accessibility']*100:.1f}%), "
        f"POI Proximity ({active_w['destination_proximity']*100:.1f}%)"
    )
    _add_cartographic_elements(
        ax,
        f"Multi-Criteria Suitability Surface: {city}",
        w_subtitle,
        "Normalized 0-100 scale (renormalized without population). 250m mesh.",
        projected_crs
    )
    plt.tight_layout()
    fig.savefig(os.path.join(maps_dir, "06_suitability_map.png"))
    plt.close(fig)

    # -------------------------------------------------------------
    # MAP 07: Recommended Candidate Locations
    # -------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10, 8), dpi=300)
    boundary_proj.boundary.plot(ax=ax, color="#1f2937", linewidth=2.0, zorder=5)
    roads_proj.plot(ax=ax, color="#9ca3af", linewidth=0.6, alpha=0.5, zorder=2)

    # Subtle suitability underlay
    scored_grid_proj.plot(
        ax=ax,
        color=scored_grid_proj["suitability_class"].map(color_map),
        alpha=0.25,
        edgecolor="none",
        zorder=1
    )

    # Plot Candidate Locations with labels
    candidates_proj.plot(ax=ax, color="#dc2626", markersize=100, marker="o", edgecolor="white", linewidth=1.5, zorder=6)
    for _, row in candidates_proj.iterrows():
        pt = row.geometry
        cid = row["candidate_id"].replace("CAND_", "#")
        ax.annotate(
            cid,
            xy=(pt.x, pt.y),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=7.5,
            fontweight="bold",
            color="#111827",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="white", alpha=0.85, edgecolor="#dc2626", lw=0.8),
            zorder=7
        )

    if has_chargers:
        chargers_proj.plot(ax=ax, color="#1d4ed8", markersize=70, marker="^", edgecolor="white", linewidth=1.0, zorder=6)

    legend_elements = [
        Line2D([0], [0], color="#1f2937", lw=2, label="Study Boundary"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#dc2626", markeredgecolor="white", markersize=10, label=f"Proposed Candidates ({len(candidates_proj)})"),
        Patch(facecolor="#15803d", alpha=0.3, label="High Suitability Zones"),
    ]
    if has_chargers:
        legend_elements.append(Line2D([0], [0], marker="^", color="w", markerfacecolor="#1d4ed8", markeredgecolor="white", markersize=9, label=f"Existing Chargers ({len(chargers_proj)})"))
    ax.legend(handles=legend_elements, loc="lower right", frameon=True, fontsize=8)
    _add_cartographic_elements(
        ax,
        f"Recommended Candidate EV Charging Sites: {city}",
        f"Top {len(candidates_proj)} Spatially Dispersed Locations (Min 600m Separation)",
        "Preliminary GIS recommendations requiring field grid & property verification.",
        projected_crs
    )
    plt.tight_layout()
    fig.savefig(os.path.join(maps_dir, "07_recommended_candidates.png"))
    plt.close(fig)

    # -------------------------------------------------------------
    # MAP 08: Before-and-After Comparison Map (Dual Panes)
    # -------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7), dpi=300)

    # Baseline on ax1
    boundary_proj.boundary.plot(ax=ax1, color="#1f2937", linewidth=1.8)
    roads_proj.plot(ax=ax1, color="#e5e7eb", linewidth=0.4, alpha=0.5)
    cov_1km = covered_dict.get(1000.0)
    base_pct = 0.0
    if cov_1km is not None and not cov_1km.empty:
        cov_1km.plot(ax=ax1, color="#3b82f6", alpha=0.4, edgecolor="#1d4ed8")
        b_geom = get_unified_geometry(boundary_proj)
        base_pct = round((get_unified_geometry(cov_1km).area / b_geom.area) * 100.0, 1)
    if has_chargers:
        chargers_proj.plot(ax=ax1, color="#ef4444", markersize=45, marker="^", edgecolor="black")

    ax1.set_title(f"Baseline Network ({len(chargers_proj) if has_chargers else 0} stations | 1km Coverage: {base_pct}%)", fontsize=11, fontweight="bold")
    ax1.set_axis_off()

    # Proposed Scenario on ax2
    boundary_proj.boundary.plot(ax=ax2, color="#1f2937", linewidth=1.8)
    roads_proj.plot(ax=ax2, color="#e5e7eb", linewidth=0.4, alpha=0.5)

    # Union candidate buffers with existing buffers
    b_geom = get_unified_geometry(boundary_proj)
    all_stations = list(candidates_proj.geometry)
    if has_chargers:
        all_stations += list(chargers_proj.geometry)
    combined_buffers = unary_union([pt.buffer(1000.0) for pt in all_stations]).intersection(b_geom)
    prop_pct = round((combined_buffers.area / b_geom.area) * 100.0, 1)

    prop_gdf = gpd.GeoDataFrame(geometry=[combined_buffers], crs=boundary_proj.crs)
    prop_gdf.plot(ax=ax2, color="#10b981", alpha=0.4, edgecolor="#059669")
    candidates_proj.plot(ax=ax2, color="#dc2626", markersize=50, marker="o", edgecolor="white", linewidth=1.0)
    if has_chargers:
        chargers_proj.plot(ax=ax2, color="#1e3a8a", markersize=45, marker="^", edgecolor="black")

    total_prop = len(candidates_proj) + (len(chargers_proj) if has_chargers else 0)
    ax2.set_title(f"Proposed Network ({total_prop} stations | 1km Coverage: {prop_pct}%) [+{round(prop_pct - base_pct, 1)}% Gain]", fontsize=11, fontweight="bold")
    ax2.set_axis_off()

    fig.suptitle(f"Before-and-After Spatial Coverage Evaluation (1km Service Radius) - {city}", fontsize=14, fontweight="bold", y=0.98)
    plt.tight_layout()
    fig.savefig(os.path.join(maps_dir, "08_before_after_comparison.png"))
    plt.close(fig)

    print("[Mapping] All 8 publication-quality static maps exported to outputs/maps/.")
