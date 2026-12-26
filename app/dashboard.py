"""
Interactive Streamlit Dashboard for EV Charging Station Site Selection
University Geospatial Data Analytics (GDA) Course Project | Project ID: 49
"""

import os
import sys

# Ensure project root directory is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import json
import streamlit as st
import pandas as pd
import geopandas as gpd
import folium
from folium import plugins
from streamlit_folium import folium_static

from src.utils import load_config, safe_to_crs, get_unified_geometry
from src.suitability_analysis import validate_and_renormalize_weights, compute_suitability_scores
from src.candidate_selection import generate_candidate_locations
from src.evaluation import compare_before_after


# Page configuration
st.set_page_config(
    page_title="EV Station Site Selection | GDA Project 49",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling for modern academic GIS interface
st.markdown("""
<style>
    .main-title { font-size: 2.2rem; font-weight: 700; color: #1e3a8a; margin-bottom: 0.2rem; }
    .sub-title { font-size: 1.05rem; color: #4b5563; margin-bottom: 1.5rem; }
    .metric-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 14px;
        text-align: center;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .metric-value { font-size: 1.7rem; font-weight: 700; color: #0284c7; }
    .metric-label { font-size: 0.85rem; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; }
    .stTabs [data-baseweb="tab-list"] { gap: 10px; }
    .stTabs [data-baseweb="tab"] { font-size: 0.95rem; font-weight: 500; }
</style>
""", unsafe_allow_html=True)


@st.cache_data
def get_config():
    config_file = os.path.join(PROJECT_ROOT, "config", "settings.yaml")
    return load_config(config_file)


def resolve_path(relative_path: str) -> str:
    """Ensure path is resolved against PROJECT_ROOT."""
    if os.path.isabs(relative_path):
        return relative_path
    return os.path.join(PROJECT_ROOT, relative_path)


def load_dataset(filepath: str, is_spatial: bool = True):
    if not os.path.exists(filepath):
        return None
    try:
        if is_spatial:
            return gpd.read_file(filepath)
        return pd.read_csv(filepath)
    except Exception as e:
        st.error(f"Error loading {filepath}: {e}")
        return None


def main():
    config = get_config()
    city = config["study_area"]["city"]
    state = config["study_area"]["state"]
    country = config["study_area"]["country"]

    st.markdown('<div class="main-title">⚡ EV Charging Station Site Selection</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="sub-title">Geospatial Data Analytics (GDA) Decision Support System | '
        f'Study Area: <b>{city}, {state}, {country}</b> | Project ID: 49</div>',
        unsafe_allow_html=True
    )

    # Sidebar: Controls & Parameter Customization
    st.sidebar.image("https://images.unsplash.com/photo-1593941707882-a5bba14938c7?w=400&auto=format&fit=crop&q=60", use_container_width=True)
    st.sidebar.header("🛠️ Analysis Controls")

    # Data check
    boundary_path = resolve_path(os.path.join(config["data_sources"]["processed_dir"], "boundary_processed.geojson"))
    roads_path = resolve_path(os.path.join(config["data_sources"]["processed_dir"], "roads_processed.geojson"))
    chargers_path = resolve_path(os.path.join(config["data_sources"]["processed_dir"], "chargers_processed.geojson"))
    pois_path = resolve_path(os.path.join(config["data_sources"]["processed_dir"], "pois_processed.geojson"))
    candidates_csv_path = resolve_path(os.path.join(config["outputs"]["tables_dir"], "ranked_candidate_sites.csv"))
    candidates_geojson_path = resolve_path(os.path.join(config["outputs"]["tables_dir"], "candidate_locations.geojson"))
    comparison_csv_path = resolve_path(os.path.join(config["outputs"]["tables_dir"], "before_after_coverage_comparison.csv"))

    pipeline_ready = os.path.exists(candidates_csv_path) and os.path.exists(boundary_path)

    if not pipeline_ready:
        st.warning("⚠️ Analysis pipeline has not yet been executed for this study area.")
        if st.sidebar.button("🚀 Run Full Analytical Pipeline"):
            with st.spinner("Executing pipeline (Acquiring data, computing coverage & suitability)..."):
                from src.pipeline import run_pipeline
                run_pipeline("config/settings.yaml")
                st.success("Pipeline execution complete! Reloading dashboard...")
                st.rerun()
        st.info("Click 'Run Full Analytical Pipeline' in the sidebar or run `python main.py` in your terminal.")
        return

    # Load precomputed datasets
    boundary_gdf = load_dataset(boundary_path, is_spatial=True)
    roads_gdf = load_dataset(roads_path, is_spatial=True)
    chargers_gdf = load_dataset(chargers_path, is_spatial=True)
    pois_gdf = load_dataset(pois_path, is_spatial=True)
    candidate_df = load_dataset(candidates_csv_path, is_spatial=False)
    candidate_gdf = load_dataset(candidates_geojson_path, is_spatial=True)
    comparison_df = load_dataset(comparison_csv_path, is_spatial=False)

    # Coverage Threshold Selector
    selected_threshold = st.sidebar.selectbox(
        "Service Buffer Radius (Scenario)",
        options=[500, 1000, 2000],
        index=1,
        format_func=lambda x: f"{x}m ({x/1000:g} km)",
        help="Straight-line circular Euclidean distance approximation from stations."
    )

    st.sidebar.markdown("---")
    st.sidebar.subheader("⚖️ MCDA Factor Weights")
    st.sidebar.caption("Adjust factor weights to model alternative planning priorities. Weights are automatically normalized.")

    raw_w_gap = st.sidebar.slider("Coverage Gap Weight", min_value=0.0, max_value=1.0, value=0.35, step=0.05)
    raw_w_road = st.sidebar.slider("Road Accessibility Weight", min_value=0.0, max_value=1.0, value=0.30, step=0.05)
    raw_w_poi = st.sidebar.slider("Destination Proximity Weight", min_value=0.0, max_value=1.0, value=0.20, step=0.05)
    raw_w_pop = st.sidebar.slider("Population Demand Weight", min_value=0.0, max_value=1.0, value=0.15, step=0.05)

    norm_weights = validate_and_renormalize_weights(
        {"coverage_gap": raw_w_gap, "road_accessibility": raw_w_road, "destination_proximity": raw_w_poi, "population_demand": raw_w_pop},
        has_population_data=False
    )
    st.sidebar.caption(f"**Effective Normalized Weights:**\n"
                       f"- Gap: `{norm_weights['coverage_gap']*100:.1f}%`\n"
                       f"- Road: `{norm_weights['road_accessibility']*100:.1f}%`\n"
                       f"- POI: `{norm_weights['destination_proximity']*100:.1f}%`\n"
                       f"- Pop: `{norm_weights['population_demand']*100:.1f}%` *(Renormalized)*")

    # High-level Key Metric Cards
    total_area_sqkm = round(get_unified_geometry(boundary_gdf.to_crs(config["study_area"]["fallback_projected_crs"])).area / 1e6, 2)
    n_existing = len(chargers_gdf) if chargers_gdf is not None else 0
    n_candidates = len(candidate_df) if candidate_df is not None else 0

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.markdown(f'<div class="metric-card"><div class="metric-value">{total_area_sqkm} km²</div><div class="metric-label">Study Area</div></div>', unsafe_allow_html=True)
    with col2:
        st.markdown(f'<div class="metric-card"><div class="metric-value">{n_existing}</div><div class="metric-label">Existing Mapped Chargers</div></div>', unsafe_allow_html=True)
    with col3:
        st.markdown(f'<div class="metric-card"><div class="metric-value">{n_candidates}</div><div class="metric-label">Recommended Sites</div></div>', unsafe_allow_html=True)
    with col4:
        row_scen = comparison_df[comparison_df["threshold_meters"] == selected_threshold]
        base_cov = row_scen["baseline_coverage_pct"].values[0] if not row_scen.empty else 0.0
        st.markdown(f'<div class="metric-card"><div class="metric-value">{base_cov}%</div><div class="metric-label">Baseline Coverage ({selected_threshold}m)</div></div>', unsafe_allow_html=True)
    with col5:
        prop_cov = row_scen["proposed_coverage_pct"].values[0] if not row_scen.empty else 0.0
        gain = round(prop_cov - base_cov, 1)
        st.markdown(f'<div class="metric-card"><div class="metric-value" style="color: #16a34a;">+{gain}%</div><div class="metric-label">Proposed Coverage Gain</div></div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Tabs for Structured Navigation
    tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs([
        "🗺️ Interactive GIS Map",
        "📍 Existing Infrastructure",
        "⭕ Coverage Analysis",
        "🚨 Underserved Areas",
        "📊 Suitability Surface",
        "🏆 Ranked Candidates",
        "📈 Before vs After Evaluation",
        "📖 Data Sources & Limitations"
    ])

    # -------------------------------------------------------------
    # TAB 1: INTERACTIVE GIS MAP
    # -------------------------------------------------------------
    with tab1:
        st.subheader("Interactive Multi-Layer Geospatial Explorer")
        st.caption("Toggle layers in the layer control (top right). Click candidate markers for site-specific suitability profiles.")

        # Map center
        b_bounds = boundary_gdf.total_bounds
        center_lat = (b_bounds[1] + b_bounds[3]) / 2.0
        center_lon = (b_bounds[0] + b_bounds[2]) / 2.0

        m = folium.Map(location=[center_lat, center_lon], zoom_start=13, tiles="OpenStreetMap")

        # Layer 1: Study Area Boundary
        folium.GeoJson(
            boundary_gdf,
            name="Study Area Boundary",
            style_function=lambda x: {"color": "#1e3a8a", "weight": 2.5, "fillOpacity": 0.05, "fillColor": "#3b82f6"}
        ).add_to(m)

        # Layer 2: Road Network (sample simplified if dense)
        if roads_gdf is not None and not roads_gdf.empty:
            roads_layer = folium.FeatureGroup(name="Road Network", show=True)
            for _, r in roads_gdf.iloc[::2].iterrows():  # subsample for snappy rendering
                geom = r.geometry
                coords = [(pt[1], pt[0]) for pt in geom.coords] if geom.geom_type == "LineString" else []
                if coords:
                    folium.PolyLine(coords, color="#6b7280", weight=1.2, opacity=0.6).add_to(roads_layer)
            roads_layer.add_to(m)

        # Layer 3: POIs
        if pois_gdf is not None and not pois_gdf.empty:
            poi_cluster = plugins.MarkerCluster(name="Points of Interest (POIs)", show=False)
            for _, p in pois_gdf.iterrows():
                pt = p.geometry
                folium.CircleMarker(
                    location=[pt.y, pt.x],
                    radius=4,
                    color="#0284c7",
                    fill=True,
                    fill_color="#38bdf8",
                    fill_opacity=0.7,
                    popup=f"<b>POI:</b> {p.get('name', 'N/A')}<br><b>Category:</b> {p.get('category', 'N/A')}"
                ).add_to(poi_cluster)
            poi_cluster.add_to(m)

        # Layer 4: Existing Charging Stations + Service Buffers
        if chargers_gdf is not None and not chargers_gdf.empty:
            chargers_group = folium.FeatureGroup(name=f"Existing Chargers ({len(chargers_gdf)})", show=True)
            buffers_group = folium.FeatureGroup(name=f"Existing Coverage ({selected_threshold}m Buffer)", show=True)
            for _, c in chargers_gdf.iterrows():
                pt = c.geometry
                prov = str(c.get("data_provenance", "unknown"))
                badge_color = "#1d4ed8" if prov == "openstreetmap" else "#7c3aed"
                source_label = c.get("source", prov)
                address_val = c.get("address") or "Not specified"
                charger_type = c.get("charger_type") or "Unspecified"
                vehicle_type = c.get("vehicle_type") or "Unspecified"
                power_kw = c.get("power_kw")
                power_line = f"<p style='margin: 3px 0;'><b>Power:</b> {power_kw} kW</p>" if pd.notna(power_kw) and str(power_kw).strip() else ""
                url_val = c.get("source_url")
                link_line = f"<p style='margin: 3px 0;'><a href='{url_val}' target='_blank'>View Source</a></p>" if pd.notna(url_val) and str(url_val).strip() else ""

                popup_html = f"""
                <div style="font-family: sans-serif; min-width: 220px;">
                    <h4 style="margin: 0; color: {badge_color};">⚡ {c.get('name', 'Charging Station')}</h4>
                    <p style="margin: 3px 0;"><b>Operator:</b> {c.get('operator', 'Unknown')}</p>
                    <p style="margin: 3px 0;"><b>Type:</b> {charger_type} ({vehicle_type})</p>
                    {power_line}
                    <p style="margin: 3px 0;"><b>Address:</b> {address_val}</p>
                    <hr style="margin: 5px 0;">
                    <p style="margin: 2px 0; font-size: 0.85em;"><b>Source:</b> {source_label}</p>
                    <p style="margin: 2px 0; font-size: 0.85em;"><b>Status:</b> {c.get('verification_status', 'unknown')}</p>
                    {link_line}
                </div>
                """
                folium.Marker(
                    location=[pt.y, pt.x],
                    icon=folium.Icon(color="blue" if prov == "openstreetmap" else "purple", icon="bolt", prefix="fa"),
                    popup=folium.Popup(popup_html, max_width=300),
                    tooltip=f"{c.get('name', 'EV Charger')} ({c.get('operator', 'Unknown')})"
                ).add_to(chargers_group)
                folium.Circle(
                    location=[pt.y, pt.x],
                    radius=float(selected_threshold),
                    color="#2563eb",
                    fill=True,
                    fill_color="#3b82f6",
                    fill_opacity=0.14,
                    weight=1.5,
                    tooltip=f"{c.get('name', 'EV Charger')} - {selected_threshold}m buffer"
                ).add_to(buffers_group)
            buffers_group.add_to(m)
            chargers_group.add_to(m)

        # Layer 5: Recommended Candidate Locations
        if candidate_gdf is not None and not candidate_gdf.empty:
            cand_group = folium.FeatureGroup(name=f"Recommended Candidate Sites ({len(candidate_gdf)})", show=True)
            for _, c in candidate_gdf.iterrows():
                pt = c.geometry
                cid = c["candidate_id"]
                score = c["suitability_score"]
                priority = c["recommendation_priority"]
                color = "green" if score >= 70.0 else "orange"

                popup_html = f"""
                <div style="font-family: sans-serif; min-width: 200px;">
                    <h4 style="margin: 0; color: #1e3a8a;">{cid}</h4>
                    <p style="margin: 4px 0;"><b>Suitability Score:</b> {score:.1f}/100 ({priority})</p>
                    <p style="margin: 4px 0;"><b>Nearest Road:</b> {c['nearest_road_dist_m']:.0f} m</p>
                    <p style="margin: 4px 0;"><b>Nearby POIs:</b> {c['nearby_poi_count_500m']}</p>
                    <hr style="margin: 6px 0;">
                    <p style="margin: 0; font-size: 0.85em; color: #4b5563;">{c['selection_rationale']}</p>
                </div>
                """
                folium.Marker(
                    location=[pt.y, pt.x],
                    icon=folium.Icon(color=color, icon="star", prefix="fa"),
                    popup=folium.Popup(popup_html, max_width=280),
                    tooltip=f"{cid} (Score: {score:.1f})"
                ).add_to(cand_group)
            cand_group.add_to(m)

        folium.LayerControl(position="topright", collapsed=False).add_to(m)
        folium_static(m, width=1050, height=580)

    # -------------------------------------------------------------
    # TAB 2: EXISTING INFRASTRUCTURE
    # -------------------------------------------------------------
    with tab2:
        st.subheader(f"Current Charging Infrastructure Status: {city}")
        meta_path = resolve_path(os.path.join(config["data_sources"]["metadata_dir"], "existing_charging_stations_metadata.json"))
        charger_meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as mf:
                charger_meta = json.load(mf)
        extra_meta = charger_meta.get("extra_info", {})
        osm_count = extra_meta.get("osm_ev_station_count", 0)
        ext_count = extra_meta.get("verified_external_station_count", 0)
        dup_merged = extra_meta.get("duplicates_merged_25m", 0)
        dev_excl = extra_meta.get("osm_device_chargers_excluded", 0)

        if chargers_gdf is None or chargers_gdf.empty:
            st.warning(
                f"ℹ️ **No EV Charging Stations Loaded:** Live OpenStreetMap query returned **{osm_count}** EV stations "
                f"and verified supplemental dataset returned **{ext_count}** stations inside **{city}**."
            )
        else:
            st.success(
                f"Loaded **{len(chargers_gdf)}** unique existing EV charging stations in **{city}** "
                f"(Live OpenStreetMap: **{osm_count}**, Verified External Sources: **{ext_count}**, "
                f"Duplicates Merged within 25m: **{dup_merged}**)."
            )
            if osm_count == 0 and ext_count > 0:
                st.info(
                    f"ℹ️ **OSM Completeness Note:** OpenStreetMap currently maps **0** EV `amenity=charging_station` nodes in {city} "
                    f"({dev_excl} non-EV `device_charging_station` phone charger excluded). "
                    f"The {ext_count} verified stations shown below come from official operator/public directory listings "
                    f"(`data/external/verified_charging_stations.csv`). Additional un-pinned listings are documented in `data/external/README.md`."
                )
            st.dataframe(chargers_gdf.drop(columns=["geometry"], errors="ignore"), use_container_width=True)

        st.markdown("#### High-Resolution Infrastructure Cartographic Map")
        map_img_path = resolve_path(os.path.join(config["outputs"]["maps_dir"], "01_existing_charging_stations.png"))
        if os.path.exists(map_img_path):
            st.image(map_img_path, caption=f"Figure 1: Existing Infrastructure Map - {city}", use_container_width=True)

    # -------------------------------------------------------------
    # TAB 3: COVERAGE ANALYSIS
    # -------------------------------------------------------------
    with tab3:
        st.subheader("Service Buffer Coverage Analysis")
        st.markdown(
            "Service reach is evaluated using Euclidean circular buffers at **500m**, **1km**, and **2km** thresholds "
            "projected in UTM Zone metric coordinates."
        )

        st.dataframe(comparison_df[[
            "scenario_threshold", "existing_stations", "baseline_coverage_sqkm", "baseline_coverage_pct"
        ]], use_container_width=True)

        col_a, col_b, col_c = st.columns(3)
        with col_a:
            p500 = resolve_path(os.path.join(config["outputs"]["maps_dir"], "02_coverage_500m.png"))
            if os.path.exists(p500):
                st.image(p500, caption="500m Service Buffer", use_container_width=True)
        with col_b:
            p1k = resolve_path(os.path.join(config["outputs"]["maps_dir"], "03_coverage_1km.png"))
            if os.path.exists(p1k):
                st.image(p1k, caption="1km Service Buffer", use_container_width=True)
        with col_c:
            p2k = resolve_path(os.path.join(config["outputs"]["maps_dir"], "04_coverage_2km.png"))
            if os.path.exists(p2k):
                st.image(p2k, caption="2km Service Buffer", use_container_width=True)

    # -------------------------------------------------------------
    # TAB 4: UNDERSERVED AREAS
    # -------------------------------------------------------------
    with tab4:
        st.subheader("Spatial Identification of Underserved Deficit Areas")
        st.markdown(
            "Underserved regions represent the geometric difference between the study area administrative boundary "
            "and the combined service buffers of existing charging stations."
        )
        map_img_path = resolve_path(os.path.join(config["outputs"]["maps_dir"], "05_underserved_areas.png"))
        if os.path.exists(map_img_path):
            st.image(map_img_path, caption=f"Figure 5: Underserved Areas Map - {city}", use_container_width=True)

    # -------------------------------------------------------------
    # TAB 5: SUITABILITY ANALYSIS
    # -------------------------------------------------------------
    with tab5:
        st.subheader("Multi-Criteria Decision Analysis (MCDA) Suitability Surface")
        st.markdown(
            "The study area is partitioned into a regular 250m vector evaluation mesh. "
            "Each cell is evaluated across three core spatial criteria (Coverage Gap, Road Proximity, and POI Proximity)."
        )

        map_img_path = resolve_path(os.path.join(config["outputs"]["maps_dir"], "06_suitability_map.png"))
        if os.path.exists(map_img_path):
            st.image(map_img_path, caption=f"Figure 6: Multi-Criteria Suitability Map - {city}", use_container_width=True)

    # -------------------------------------------------------------
    # TAB 6: RANKED CANDIDATES
    # -------------------------------------------------------------
    with tab6:
        st.subheader("Top Ranked Spatially Dispersed Candidate Sites")
        st.markdown(
            "Candidate sites are generated using a **Greedy Maximum Dispersion Algorithm** enforcing a **minimum 600m spatial separation**, "
            "direct proximity to driveable roads, and exclusion of existing station locations."
        )

        st.dataframe(candidate_df, use_container_width=True)

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            csv_data = candidate_df.to_csv(index=False).encode('utf-8')
            st.download_button(
                "📥 Download Candidates CSV",
                csv_data,
                "ranked_candidate_sites.csv",
                "text/csv",
                key="download-csv"
            )
        with col_d2:
            if os.path.exists(candidates_geojson_path):
                with open(candidates_geojson_path, "rb") as f:
                    st.download_button(
                        "📥 Download Candidates GeoJSON",
                        f.read(),
                        "candidate_locations.geojson",
                        "application/geo+json",
                        key="download-geojson"
                    )

        map_img_path = resolve_path(os.path.join(config["outputs"]["maps_dir"], "07_recommended_candidates.png"))
        if os.path.exists(map_img_path):
            st.image(map_img_path, caption=f"Figure 7: Recommended Candidate Locations - {city}", use_container_width=True)

    # -------------------------------------------------------------
    # TAB 7: BEFORE VS AFTER EVALUATION
    # -------------------------------------------------------------
    with tab7:
        st.subheader("Before-and-After Scenario Comparison")
        st.markdown(
            "Comparing baseline network coverage against the proposed deployment of the recommended candidate sites."
        )

        st.dataframe(comparison_df[[
            "scenario_threshold", "baseline_coverage_pct", "proposed_coverage_pct",
            "absolute_pct_gain", "relative_improvement_pct"
        ]], use_container_width=True)

        # Bar chart comparison
        chart_data = pd.melt(
            comparison_df,
            id_vars=["scenario_threshold"],
            value_vars=["baseline_coverage_pct", "proposed_coverage_pct"],
            var_name="Scenario",
            value_name="Coverage Percentage (%)"
        )
        chart_data["Scenario"] = chart_data["Scenario"].replace({
            "baseline_coverage_pct": "Baseline Network",
            "proposed_coverage_pct": "Proposed Network (+Candidates)"
        })
        st.bar_chart(chart_data, x="scenario_threshold", y="Coverage Percentage (%)", color="Scenario", stack=False)

        map_img_path = resolve_path(os.path.join(config["outputs"]["maps_dir"], "08_before_after_comparison.png"))
        if os.path.exists(map_img_path):
            st.image(map_img_path, caption=f"Figure 8: Dual-Pane Before-and-After Spatial Coverage - {city}", use_container_width=True)

    # -------------------------------------------------------------
    # TAB 8: DATA SOURCES & LIMITATIONS
    # -------------------------------------------------------------
    with tab8:
        st.subheader("Data Sources, Integrity Audit & Project Limitations")

        st.markdown("""
        ### Authoritative Data Provenance
        - **Administrative Boundary:** Municipal urban agglomeration polygon centered on Nominatim geocoded city coordinates.
        - **Road Network:** OpenStreetMap driveable road network edges extracted from OpenStreetMap Foundation REST API v0.6.
        - **Existing EV Chargers:** Combined pipeline querying **live OpenStreetMap** (Overpass API with OSM REST API v0.6 XML fallback across nodes, ways, and relations, excluding `amenity=device_charging_station`) **merged & deduplicated (25m)** with verified external operator/directory records (`data/external/verified_charging_stations.csv`).
        - **Points of Interest:** Commercial, medical, educational, hospitality, and transit destinations parsed directly from raw OpenStreetMap XML tags.
        - **Coordinate Reference System:** Project uses WGS84 (`EPSG:4326`) for geographic exchange and UTM Zone 43N (`EPSG:32643`) for metric calculations.
        
        ### Methodological Assumptions & Limitations
        1. **Crowdsourced Data Incompleteness:** OpenStreetMap coverage varies across cities. In tier-2/3 cities like Raichur, active EV chargers from Ather, Tata Power, YoCharge, Statiq, or Zeon may be absent from OSM.
        2. **Straight-Line Euclidean Buffering:** Service coverage is modeled via radial buffers. Real-world travel distance depends on road topology and turn restrictions.
        3. **Preliminary Planning Proxy:** GIS recommendations identify spatial hotspots. Real-world implementation requires physical site feasibility checks:
           - Land ownership and zoning permissions
           - High-voltage electrical grid substation capacity (BESCOM / GESCOM)
           - Civil parking bay space and vehicular ingress/egress.
        """)

        # Data Quality Summary Table
        quality_csv = resolve_path(os.path.join(config["outputs"]["tables_dir"], "data_quality_summary.csv"))
        if os.path.exists(quality_csv):
            st.markdown("#### Layer Sanitization & Quality Summary")
            st.dataframe(pd.read_csv(quality_csv), use_container_width=True)


if __name__ == "__main__":
    main()
