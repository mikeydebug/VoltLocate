"""
Unit tests for live OSM XML charging-station parsing, POI XML parsing,
verified external station loading, and metric-CRS deduplication.
Uses small synthetic XML/CSV fixtures strictly for isolated testing.
"""

import geopandas as gpd
from shapely.geometry import Point

from src.data_acquisition import (
    CHARGER_COLUMNS,
    parse_osm_xml_charging_stations,
    parse_osm_xml_pois,
    load_verified_charging_stations,
    merge_and_deduplicate_chargers,
)


def test_parse_osm_xml_charging_stations_nodes_ways_and_excludes_device_charger():
    xml_data = b"""<?xml version="1.0" encoding="UTF-8"?>
    <osm version="0.6">
      <node id="101" lat="16.2100" lon="77.3500">
        <tag k="amenity" v="charging_station"/>
        <tag k="name" v="Test EV Node"/>
        <tag k="operator" v="Ather Energy"/>
        <tag k="socket:type2_combo" v="2"/>
        <tag k="socket:type2_combo:output" v="60"/>
      </node>
      <node id="102" lat="16.2000" lon="77.3400">
        <tag k="amenity" v="device_charging_station"/>
        <tag k="fee" v="no"/>
      </node>
      <node id="1" lat="16.2200" lon="77.3600"/>
      <node id="2" lat="16.2202" lon="77.3602"/>
      <way id="201">
        <nd ref="1"/>
        <nd ref="2"/>
        <tag k="amenity" v="charging_station"/>
        <tag k="name" v="Test EV Way"/>
      </way>
    </osm>
    """
    records, device_excluded = parse_osm_xml_charging_stations(xml_data)

    assert device_excluded == 1
    assert len(records) == 2

    names = {r["name"] for r in records}
    assert names == {"Test EV Node", "Test EV Way"}

    node_rec = next(r for r in records if r["name"] == "Test EV Node")
    assert node_rec["operator"] == "Ather Energy"
    assert node_rec["power_kw"] == "60"
    assert node_rec["data_provenance"] == "openstreetmap"

    way_rec = next(r for r in records if r["name"] == "Test EV Way")
    assert round(way_rec["geometry"].y, 4) == 16.2201
    assert round(way_rec["geometry"].x, 4) == 77.3601


def test_parse_osm_xml_pois_preserves_amenities_and_excludes_chargers():
    xml_data = b"""<?xml version="1.0" encoding="UTF-8"?>
    <osm version="0.6">
      <node id="1" lat="16.2044" lon="77.3411">
        <tag k="amenity" v="hospital"/>
        <tag k="name" v="City Hospital"/>
      </node>
      <node id="2" lat="16.2055" lon="77.3422">
        <tag k="amenity" v="bank"/>
        <tag k="name" v="State Bank"/>
      </node>
      <node id="3" lat="16.2066" lon="77.3433">
        <tag k="amenity" v="charging_station"/>
        <tag k="name" v="Should Not Be POI"/>
      </node>
      <node id="4" lat="16.2077" lon="77.3444">
        <tag k="amenity" v="device_charging_station"/>
      </node>
      <node id="5" lat="16.2088" lon="77.3455">
        <tag k="shop" v="supermarket"/>
        <tag k="name" v="Central Market"/>
      </node>
    </osm>
    """
    pois = parse_osm_xml_pois(xml_data)
    assert len(pois) == 3

    by_name = {p["name"]: p for p in pois}
    assert by_name["City Hospital"]["category"] == "public_facility"
    assert by_name["City Hospital"]["sub_category"] == "hospital"
    assert by_name["State Bank"]["sub_category"] == "bank"
    assert by_name["Central Market"]["category"] == "commercial"
    assert "Should Not Be POI" not in by_name


def test_load_verified_charging_stations_skips_invalid_coords(tmp_path):
    csv_path = tmp_path / "verified.csv"
    csv_path.write_text(
        "station_id,name,operator,address,latitude,longitude,charger_type,power_kw,vehicle_type,source,source_url,verification_status,data_provenance\n"
        "EXT_1,Valid Station,Ather Energy,Gowshala Road,16.213775,77.351452,LEV DC,,2W,Official,https://example.com,verified_official,verified_external\n"
        "EXT_2,Missing Pin,Ather Energy,Thimmapurpet,,,LEV DC,,2W,Official,https://example.com,unverified,verified_external\n"
        "EXT_3,Null Island,Unknown,Nowhere,0,0,AC,,4W,Test,https://example.com,unverified,verified_external\n",
        encoding="utf-8",
    )
    config = {"data_sources": {"use_verified_stations": True, "verified_stations_path": str(csv_path)}}
    gdf = load_verified_charging_stations(config)

    assert len(gdf) == 1
    assert gdf.iloc[0]["station_id"] == "EXT_1"
    assert gdf.iloc[0]["operator"] == "Ather Energy"


def test_merge_and_deduplicate_chargers_prioritizes_verified():
    # Two records ~10m apart (duplicate) and one >1km away (distinct)
    verified = gpd.GeoDataFrame(
        [
            {
                "station_id": "EXT_001",
                "name": "Ather Verified",
                "operator": "Ather Energy",
                "data_provenance": "verified_external",
                "geometry": Point(77.351452, 16.213775),
            }
        ],
        columns=CHARGER_COLUMNS,
        geometry="geometry",
        crs="EPSG:4326",
    )
    osm = gpd.GeoDataFrame(
        [
            {
                "station_id": "OSM_node_1",
                "name": "Ather OSM Duplicate",
                "operator": "Ather",
                "data_provenance": "openstreetmap",
                "geometry": Point(77.351500, 16.213800),  # ~6m away
            },
            {
                "station_id": "OSM_node_2",
                "name": "Distinct OSM Station",
                "operator": "Zeon",
                "data_provenance": "openstreetmap",
                "geometry": Point(77.365000, 16.213775),  # >1.4km away
            },
        ],
        columns=CHARGER_COLUMNS,
        geometry="geometry",
        crs="EPSG:4326",
    )

    merged, dup_count = merge_and_deduplicate_chargers(osm, verified, projected_crs="EPSG:32643", distance_threshold_m=25.0)
    assert dup_count == 1
    assert len(merged) == 2
    assert set(merged["station_id"].tolist()) == {"EXT_001", "OSM_node_2"}
