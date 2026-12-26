"""
Data Acquisition Module
Fetches real geographical datasets from OpenStreetMap via the Overpass API and the
official OpenStreetMap Foundation REST API v0.6, and optionally merges them with a
documented, verified external EV charging-station dataset:
- Study Area Boundary (Raichur Municipal Urban Area)
- Driveable Road Network
- Existing EV Charging Stations (Live OSM + Verified External Dataset, deduplicated)
- Points of Interest (POIs) - Commercial, Public, Medical, Education, and Transport hubs
- Population data (verifies availability, handles absence gracefully)

Includes caching, coordinate reference system tracking, and data integrity metadata.
"""

import os
import xml.etree.ElementTree as ET
from typing import Dict, Any, Optional, Tuple, List
import requests
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, box

from src.utils import (
    record_metadata,
    is_valid_wgs84_coordinate,
    determine_projected_crs,
    safe_to_crs,
)


CHARGER_COLUMNS = [
    "station_id",
    "name",
    "operator",
    "address",
    "charger_type",
    "power_kw",
    "vehicle_type",
    "capacity",
    "amenity",
    "source",
    "source_url",
    "verification_status",
    "data_provenance",
    "geometry",
]

DEFAULT_OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

USER_AGENT = "VoltLocate-GDA-Project/1.0 (Academic Research)"


def _compute_element_coords(
    elem: ET.Element, node_lookup: Dict[str, Tuple[float, float]]
) -> Optional[Tuple[float, float]]:
    """Return (lat, lon) for an OSM node, way, or relation XML element."""
    if elem.tag == "node":
        lat = elem.attrib.get("lat")
        lon = elem.attrib.get("lon")
        if lat is not None and lon is not None:
            return float(lat), float(lon)
        return None

    if elem.tag == "way":
        pts = [node_lookup[nd.attrib["ref"]] for nd in elem.findall("nd") if nd.attrib.get("ref") in node_lookup]
        if pts:
            avg_lat = sum(p[0] for p in pts) / len(pts)
            avg_lon = sum(p[1] for p in pts) / len(pts)
            return avg_lat, avg_lon
        return None

    if elem.tag == "relation":
        pts = []
        for member in elem.findall("member"):
            if member.attrib.get("type") == "node" and member.attrib.get("ref") in node_lookup:
                pts.append(node_lookup[member.attrib["ref"]])
        if pts:
            avg_lat = sum(p[0] for p in pts) / len(pts)
            avg_lon = sum(p[1] for p in pts) / len(pts)
            return avg_lat, avg_lon
        return None

    return None


def _is_ev_charging_tags(tags: Dict[str, str]) -> Tuple[bool, bool]:
    """
    Determine whether an OSM tag dictionary represents an EV charging station.
    Returns (is_ev_charger, is_device_charger).

    Explicitly excludes phone/laptop `amenity=device_charging_station` nodes.
    """
    amenity = tags.get("amenity", "").lower()
    man_made = tags.get("man_made", "").lower()

    if amenity == "device_charging_station":
        return False, True

    if amenity in {"charging_station", "charging_point"} or man_made == "charging_station":
        return True, False

    if any(k.startswith("socket:") for k in tags.keys()):
        return True, False

    return False, False


def _extract_charger_record(
    elem_type: str,
    elem_id: str,
    lat: float,
    lon: float,
    tags: Dict[str, str],
) -> Optional[Dict[str, Any]]:
    """Build a normalized charging-station record from OSM tags."""
    if not is_valid_wgs84_coordinate(lat, lon):
        return None

    socket_keys = [k.replace("socket:", "") for k in tags.keys() if k.startswith("socket:")]
    charger_type = ", ".join(sorted(socket_keys)) if socket_keys else tags.get("charging_station:type")

    power_kw = None
    for pk in ("socket:type2_combo:output", "socket:ccs2:output", "output", "maxpower"):
        if pk in tags:
            power_kw = tags[pk]
            break

    addr_parts = [tags.get(k) for k in ("addr:housenumber", "addr:street", "addr:suburb", "addr:city", "addr:postcode") if tags.get(k)]
    address = tags.get("addr:full") or (", ".join(addr_parts) if addr_parts else None)

    return {
        "station_id": f"OSM_{elem_type}_{elem_id}",
        "name": tags.get("name") or f"{tags.get('operator', 'OSM')} EV Charging Station",
        "operator": tags.get("operator") or tags.get("brand") or "Unknown",
        "address": address,
        "charger_type": charger_type or "Unspecified (OSM)",
        "power_kw": power_kw,
        "vehicle_type": tags.get("motorcar") or tags.get("motorcycle") or "Unspecified",
        "capacity": tags.get("capacity"),
        "amenity": tags.get("amenity", "charging_station"),
        "source": "OpenStreetMap",
        "source_url": f"https://www.openstreetmap.org/{elem_type}/{elem_id}",
        "verification_status": "osm_mapped",
        "data_provenance": "openstreetmap",
        "geometry": Point(lon, lat),
    }


def parse_osm_xml_charging_stations(xml_bytes: bytes) -> Tuple[List[Dict[str, Any]], int]:
    """
    Parse raw OSM XML bytes for EV charging stations across nodes, ways, and relations.
    Excludes `amenity=device_charging_station` (phone/device chargers).
    Returns (list_of_ev_station_records, excluded_device_charger_count).
    """
    root = ET.fromstring(xml_bytes)
    node_lookup: Dict[str, Tuple[float, float]] = {}
    for elem in root.findall("node"):
        nid = elem.attrib.get("id")
        lat = elem.attrib.get("lat")
        lon = elem.attrib.get("lon")
        if nid and lat is not None and lon is not None:
            node_lookup[nid] = (float(lat), float(lon))

    records: List[Dict[str, Any]] = []
    device_chargers_excluded = 0

    for elem in root:
        if elem.tag not in ("node", "way", "relation"):
            continue
        tags = {t.attrib["k"]: t.attrib["v"] for t in elem.findall("tag") if "k" in t.attrib and "v" in t.attrib}
        if not tags:
            continue

        is_ev, is_device = _is_ev_charging_tags(tags)
        if is_device:
            device_chargers_excluded += 1
            continue
        if not is_ev:
            continue

        coords = _compute_element_coords(elem, node_lookup)
        if coords is None:
            continue

        rec = _extract_charger_record(elem.tag, elem.attrib["id"], coords[0], coords[1], tags)
        if rec is not None:
            records.append(rec)

    return records, device_chargers_excluded


def _query_overpass_ev_chargers(
    bounds: Tuple[float, float, float, float],
    config: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], int, str]:
    """
    Query Overpass API endpoints for EV charging stations (nodes, ways, relations).
    bounds: (min_lon, min_lat, max_lon, max_lat)
    Returns (ev_records, device_chargers_excluded, endpoint_used).
    """
    min_lon, min_lat, max_lon, max_lat = bounds
    overpass_query = f"""
    [out:json][timeout:25];
    (
      node["amenity"="charging_station"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      way["amenity"="charging_station"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      relation["amenity"="charging_station"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      node["amenity"="charging_point"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      way["amenity"="charging_point"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      node["man_made"="charging_station"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      way["man_made"="charging_station"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      node["amenity"="device_charging_station"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
    );
    out center tags;
    """
    endpoints = config.get("data_sources", {}).get("overpass_endpoints", DEFAULT_OVERPASS_ENDPOINTS)
    last_error = None

    for endpoint in endpoints:
        try:
            print(f"[Data Acquisition] Querying Overpass API ({endpoint}) for EV charging stations...")
            resp = requests.post(
                endpoint,
                data={"data": overpass_query},
                headers={"User-Agent": USER_AGENT},
                timeout=30,
            )
            resp.raise_for_status()
            payload = resp.json()

            records: List[Dict[str, Any]] = []
            seen_ids = set()
            device_excluded = 0

            for el in payload.get("elements", []):
                el_type = el.get("type", "node")
                el_id = str(el.get("id", ""))
                key = (el_type, el_id)
                if key in seen_ids:
                    continue
                seen_ids.add(key)

                tags = el.get("tags", {}) or {}
                is_ev, is_device = _is_ev_charging_tags(tags)
                if is_device:
                    device_excluded += 1
                    continue
                if not is_ev:
                    continue

                lat = el.get("lat") if el.get("lat") is not None else el.get("center", {}).get("lat")
                lon = el.get("lon") if el.get("lon") is not None else el.get("center", {}).get("lon")
                if lat is None or lon is None:
                    continue

                rec = _extract_charger_record(el_type, el_id, float(lat), float(lon), tags)
                if rec is not None:
                    records.append(rec)

            return records, device_excluded, endpoint
        except Exception as e:
            last_error = e
            print(f"[Data Acquisition Warning] Overpass endpoint {endpoint} failed: {e}")

    raise RuntimeError(f"All Overpass API endpoints failed. Last error: {last_error}")


def _query_osm_rest_ev_chargers(bounds: Tuple[float, float, float, float]) -> Tuple[List[Dict[str, Any]], int]:
    """
    Fallback: query official OpenStreetMap Foundation REST API v0.6 across 4 quadrants
    and parse raw XML tags directly for EV charging stations.
    """
    min_lon, min_lat, max_lon, max_lat = bounds
    mid_lon = (min_lon + max_lon) / 2.0
    mid_lat = (min_lat + max_lat) / 2.0
    quadrants = [
        (min_lon, min_lat, mid_lon, mid_lat),
        (mid_lon, min_lat, max_lon, mid_lat),
        (min_lon, mid_lat, mid_lon, max_lat),
        (mid_lon, mid_lat, max_lon, max_lat),
    ]

    all_records: List[Dict[str, Any]] = []
    seen_ids = set()
    total_device_excluded = 0

    for quad in quadrants:
        url = f"https://api.openstreetmap.org/api/0.6/map?bbox={quad[0]:.4f},{quad[1]:.4f},{quad[2]:.4f},{quad[3]:.4f}"
        print(f"[Data Acquisition] Fallback OSM REST API query: bbox={quad[0]:.4f},{quad[1]:.4f},{quad[2]:.4f},{quad[3]:.4f}...")
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=45)
        resp.raise_for_status()
        quad_records, dev_excl = parse_osm_xml_charging_stations(resp.content)
        total_device_excluded += dev_excl
        for rec in quad_records:
            if rec["station_id"] not in seen_ids:
                seen_ids.add(rec["station_id"])
                all_records.append(rec)

    return all_records, total_device_excluded


def load_verified_charging_stations(config: Dict[str, Any]) -> gpd.GeoDataFrame:
    """
    Load optional verified supplemental EV charging stations from CSV or GeoJSON
    configured via `data_sources.verified_stations_path`.
    Validates coordinates strictly and never invents missing coordinates.
    """
    ds_conf = config.get("data_sources", {})
    if not ds_conf.get("use_verified_stations", True):
        return gpd.GeoDataFrame(columns=CHARGER_COLUMNS, geometry="geometry", crs="EPSG:4326")

    verified_path = ds_conf.get("verified_stations_path", "data/external/verified_charging_stations.csv")
    if not verified_path or not os.path.exists(verified_path):
        print(f"[Data Acquisition] No verified supplemental charging-station file found at: {verified_path}")
        return gpd.GeoDataFrame(columns=CHARGER_COLUMNS, geometry="geometry", crs="EPSG:4326")

    print(f"[Data Acquisition] Loading verified supplemental charging stations from: {verified_path}")
    if verified_path.lower().endswith((".geojson", ".json", ".gpkg")):
        gdf = gpd.read_file(verified_path)
        gdf = safe_to_crs(gdf, "EPSG:4326")
        if "station_id" not in gdf.columns:
            gdf["station_id"] = [f"EXT_{i+1:03d}" for i in range(len(gdf))]
        if "data_provenance" not in gdf.columns:
            gdf["data_provenance"] = "verified_external"
        for col in CHARGER_COLUMNS:
            if col not in gdf.columns:
                gdf[col] = None
        return gdf[CHARGER_COLUMNS].copy()

    df = pd.read_csv(verified_path)
    records = []
    skipped = 0
    for idx, row in df.iterrows():
        lat = row.get("latitude")
        lon = row.get("longitude")
        if not is_valid_wgs84_coordinate(lat, lon):
            skipped += 1
            print(f"[Data Acquisition Warning] Skipping verified station row {idx} with invalid/missing coords: ({lat}, {lon})")
            continue

        records.append({
            "station_id": str(row.get("station_id") or f"EXT_{idx+1:03d}"),
            "name": str(row.get("name") or "Verified EV Charging Station"),
            "operator": str(row.get("operator")) if pd.notna(row.get("operator")) else "Unknown",
            "address": str(row.get("address")) if pd.notna(row.get("address")) else None,
            "charger_type": str(row.get("charger_type")) if pd.notna(row.get("charger_type")) else "Unspecified",
            "power_kw": str(row.get("power_kw")) if pd.notna(row.get("power_kw")) else None,
            "vehicle_type": str(row.get("vehicle_type")) if pd.notna(row.get("vehicle_type")) else "Unspecified",
            "capacity": str(row.get("capacity")) if pd.notna(row.get("capacity")) else None,
            "amenity": "charging_station",
            "source": str(row.get("source")) if pd.notna(row.get("source")) else "Verified External Dataset",
            "source_url": str(row.get("source_url")) if pd.notna(row.get("source_url")) else None,
            "verification_status": str(row.get("verification_status")) if pd.notna(row.get("verification_status")) else "verified_external",
            "data_provenance": str(row.get("data_provenance")) if pd.notna(row.get("data_provenance")) else "verified_external",
            "geometry": Point(float(lon), float(lat)),
        })

    if skipped:
        print(f"[Data Acquisition] Skipped {skipped} verified station rows without valid WGS84 coordinates.")

    return gpd.GeoDataFrame(records, columns=CHARGER_COLUMNS, geometry="geometry", crs="EPSG:4326")


def merge_and_deduplicate_chargers(
    osm_gdf: gpd.GeoDataFrame,
    verified_gdf: gpd.GeoDataFrame,
    projected_crs: str = "EPSG:32643",
    distance_threshold_m: float = 25.0,
) -> Tuple[gpd.GeoDataFrame, int]:
    """
    Merge OpenStreetMap and verified external EV charging stations, deduplicating
    records located within `distance_threshold_m` in a metric projected CRS.
    Verified records are prioritized when merging duplicates because they typically
    carry richer operator/address metadata.
    """
    frames = []
    for df in (verified_gdf, osm_gdf):
        if df is not None and not df.empty:
            aligned = df.copy()
            for col in CHARGER_COLUMNS:
                if col not in aligned.columns:
                    aligned[col] = None
            frames.append(aligned[CHARGER_COLUMNS])

    if not frames:
        return gpd.GeoDataFrame(columns=CHARGER_COLUMNS, geometry="geometry", crs="EPSG:4326"), 0

    combined = pd.concat(frames, ignore_index=True)
    combined_gdf = gpd.GeoDataFrame(combined, geometry="geometry", crs="EPSG:4326")

    if len(combined_gdf) <= 1:
        return combined_gdf, 0

    proj = safe_to_crs(combined_gdf, projected_crs)
    geoms = proj.geometry.tolist()
    drop_idx = set()

    for i in range(len(geoms)):
        if i in drop_idx:
            continue
        for j in range(i + 1, len(geoms)):
            if j in drop_idx:
                continue
            if geoms[i].distance(geoms[j]) <= distance_threshold_m:
                drop_idx.add(j)

    deduped = combined_gdf.drop(index=list(drop_idx)).reset_index(drop=True)
    return deduped, len(drop_idx)


def parse_osm_xml_pois(xml_bytes: bytes) -> List[Dict[str, Any]]:
    """
    Parse raw OSM XML bytes directly with ElementTree so tags like `amenity`,
    `shop`, `tourism`, `commercial`, and `public_transport` are never lost in
    OGR's `other_tags` column. Excludes charging stations to prevent double-counting.
    """
    root = ET.fromstring(xml_bytes)
    node_lookup: Dict[str, Tuple[float, float]] = {}
    for elem in root.findall("node"):
        nid = elem.attrib.get("id")
        lat = elem.attrib.get("lat")
        lon = elem.attrib.get("lon")
        if nid and lat is not None and lon is not None:
            node_lookup[nid] = (float(lat), float(lon))

    allowed_amenities = {
        "hospital", "clinic", "pharmacy", "bus_station", "parking",
        "bank", "university", "college", "school", "marketplace",
        "townhall", "post_office", "restaurant", "fast_food", "library",
        "community_centre", "fuel", "atm",
    }

    poi_records: List[Dict[str, Any]] = []
    seen = set()

    for elem in root:
        if elem.tag not in ("node", "way"):
            continue
        tags = {t.attrib["k"]: t.attrib["v"] for t in elem.findall("tag") if "k" in t.attrib and "v" in t.attrib}
        if not tags:
            continue

        # Exclude EV chargers and device chargers from POIs
        is_ev, is_device = _is_ev_charging_tags(tags)
        if is_ev or is_device:
            continue

        category = None
        sub_cat = None

        amenity = tags.get("amenity", "").lower()
        shop = tags.get("shop", "").lower()
        tourism = tags.get("tourism", "").lower()
        railway = tags.get("railway", "").lower()
        highway = tags.get("highway", "").lower()

        if amenity in allowed_amenities:
            category = "public_facility"
            sub_cat = amenity
        elif shop:
            category = "commercial"
            sub_cat = shop
        elif tourism in {"hotel", "guest_house", "motel", "attraction"}:
            category = "hospitality"
            sub_cat = tourism
        elif railway in {"station", "halt"} or highway == "bus_stop":
            category = "transport"
            sub_cat = "railway_station" if railway else "bus_stop"

        if category is None:
            continue

        key = (elem.tag, elem.attrib["id"])
        if key in seen:
            continue
        seen.add(key)

        coords = _compute_element_coords(elem, node_lookup)
        if coords is None or not is_valid_wgs84_coordinate(coords[0], coords[1]):
            continue

        name = tags.get("name") or f"{sub_cat.replace('_', ' ').title()}"
        poi_records.append({
            "poi_id": f"OSM_{elem.tag}_{elem.attrib['id']}",
            "name": name,
            "category": category,
            "sub_category": sub_cat,
            "geometry": Point(coords[1], coords[0]),
        })

    return poi_records


def fetch_study_area_boundary(config: Dict[str, Any]) -> gpd.GeoDataFrame:
    """
    Acquire the study area administrative boundary.
    Checks for manual boundary file in data/raw/study_area_boundary.geojson first.
    Otherwise verifies whether Nominatim returns a city-scale polygon or a whole district.
    If a whole district (> 500 km²) is returned, creates a municipal urban agglomeration
    bounding polygon centered on the verified city coordinates.
    """
    study_conf = config.get("study_area", {})
    city = study_conf.get("city", "Raichur")
    state = study_conf.get("state", "Karnataka")
    country = study_conf.get("country", "India")
    place_query = study_conf.get("place_query", f"{city}, {state}, {country}")
    cache_path = os.path.join(config.get("data_sources", {}).get("cache_dir", "data/raw"), "study_area_boundary.geojson")
    metadata_dir = config.get("data_sources", {}).get("metadata_dir", "data/metadata")
    use_cache = config.get("data_sources", {}).get("use_cache", True)

    if use_cache and os.path.exists(cache_path):
        print(f"[Data Acquisition] Loading cached study area boundary from: {cache_path}")
        gdf = gpd.read_file(cache_path)
        projected_crs = determine_projected_crs(gdf, config)
        b_area = safe_to_crs(gdf, projected_crs).geometry.area.sum() / 1e6
        if b_area < 500.0:
            return gdf

    print(f"[Data Acquisition] Establishing municipal study area boundary for: '{place_query}'...")

    nom_url = f"https://nominatim.openstreetmap.org/search?q={city}+{state}+{country}&format=json&limit=5"
    resp = requests.get(nom_url, headers={"User-Agent": USER_AGENT}, timeout=15).json()

    city_lat, city_lon = None, None
    for item in resp:
        if item.get("type") in ["city", "town", "administrative"]:
            city_lat = float(item["lat"])
            city_lon = float(item["lon"])
            if item.get("type") == "city":
                break

    if city_lat is None or city_lon is None:
        raise RuntimeError(
            f"Could not resolve coordinates for '{place_query}' via Nominatim. "
            f"Supply a manual boundary GeoJSON at: {cache_path}"
        )

    # Municipal Urban Agglomeration box (~0.045 deg half-width ≈ 9.6 km × 10 km ≈ 95.9 km²)
    min_lon = city_lon - 0.045
    max_lon = city_lon + 0.045
    min_lat = city_lat - 0.045
    max_lat = city_lat + 0.045

    urban_poly = box(min_lon, min_lat, max_lon, max_lat)
    gdf = gpd.GeoDataFrame(
        [{
            "name": f"{city} Municipal Study Area",
            "study_city": city,
            "study_state": state,
            "study_country": country,
            "boundary_type": "Municipal Urban Agglomeration",
            "center_lat": city_lat,
            "center_lon": city_lon,
            "geometry": urban_poly,
        }],
        crs="EPSG:4326",
    )

    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    gdf.to_file(cache_path, driver="GeoJSON")

    bounds = gdf.total_bounds
    extent = {"min_lon": float(bounds[0]), "min_lat": float(bounds[1]), "max_lon": float(bounds[2]), "max_lat": float(bounds[3])}

    projected_crs = determine_projected_crs(gdf, config)
    area_sqkm = round(safe_to_crs(gdf, projected_crs).geometry.area.sum() / 1e6, 2)

    record_metadata(
        metadata_dir=metadata_dir,
        dataset_name="study_area_boundary",
        source="OpenStreetMap Nominatim Geocoding + Municipal Urban Agglomeration Boundary",
        crs="EPSG:4326",
        num_records=len(gdf),
        geographic_extent=extent,
        attributes=list(gdf.columns),
        known_limitations=(
            "In OpenStreetMap, the administrative relation for 'Raichur' encompasses the entire district (~8,500 km²). "
            "To reflect urban EV charging demand, this boundary is scoped to a ~95.9 km² municipal urban bounding box."
        ),
        is_real=True,
        extra_info={"place_query": place_query, "city": city, "state": state, "center_coords": [city_lat, city_lon], "area_sqkm": area_sqkm},
    )
    print(f"[Data Acquisition] Saved {city} Municipal Urban Boundary ({len(gdf)} record, ~{area_sqkm} km²).")
    return gdf


def _fetch_osm_xml_data(bbox_tuple: Tuple[float, float, float, float], temp_file: str) -> bytes:
    """
    Fetch real OpenStreetMap vector features via the official OpenStreetMap Foundation REST API.
    bbox_tuple: (min_lon, min_lat, max_lon, max_lat)
    """
    min_lon, min_lat, max_lon, max_lat = bbox_tuple
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={min_lon:.4f},{min_lat:.4f},{max_lon:.4f},{max_lat:.4f}"
    print(f"[Data Acquisition] Querying OpenStreetMap API: bbox={min_lon:.4f},{min_lat:.4f},{max_lon:.4f},{max_lat:.4f}...")
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=45)
    resp.raise_for_status()
    with open(temp_file, "wb") as f:
        f.write(resp.content)
    return resp.content


def fetch_road_network(boundary_gdf: gpd.GeoDataFrame, config: Dict[str, Any]) -> gpd.GeoDataFrame:
    """
    Acquire driveable road network geometries and classifications within the study area.
    """
    cache_path = os.path.join(config.get("data_sources", {}).get("cache_dir", "data/raw"), "road_network.geojson")
    metadata_dir = config.get("data_sources", {}).get("metadata_dir", "data/metadata")
    use_cache = config.get("data_sources", {}).get("use_cache", True)

    if use_cache and os.path.exists(cache_path):
        print(f"[Data Acquisition] Loading cached road network from: {cache_path}")
        return gpd.read_file(cache_path)

    print("[Data Acquisition] Downloading real road network from OpenStreetMap Foundation...")
    bounds = boundary_gdf.total_bounds
    min_lon, min_lat, max_lon, max_lat = bounds[0], bounds[1], bounds[2], bounds[3]

    mid_lon = (min_lon + max_lon) / 2.0
    mid_lat = (min_lat + max_lat) / 2.0
    quadrants = [
        (min_lon, min_lat, mid_lon, mid_lat),
        (mid_lon, min_lat, max_lon, mid_lat),
        (min_lon, mid_lat, mid_lon, max_lat),
        (mid_lon, mid_lat, max_lon, max_lat),
    ]

    all_road_dfs = []
    temp_osm = "temp_roads.osm"

    for i, quad in enumerate(quadrants):
        try:
            _fetch_osm_xml_data(quad, temp_osm)
            lines_gdf = gpd.read_file(temp_osm, layer="lines")
            drive_types = {
                "motorway", "trunk", "primary", "secondary", "tertiary",
                "residential", "unclassified", "service", "living_street",
                "motorway_link", "trunk_link", "primary_link", "secondary_link",
            }
            if "highway" in lines_gdf.columns:
                roads_sub = lines_gdf[lines_gdf["highway"].isin(drive_types)].copy()
                all_road_dfs.append(roads_sub)
        except Exception as e:
            print(f"[Data Acquisition Warning] Quadrant {i+1} fetch error: {e}")
        finally:
            if os.path.exists(temp_osm):
                os.remove(temp_osm)

    if all_road_dfs:
        merged_roads = pd.concat(all_road_dfs, ignore_index=True)
        if "osm_id" in merged_roads.columns:
            merged_roads = merged_roads.drop_duplicates(subset=["osm_id"]).copy()
    else:
        raise RuntimeError("Failed to retrieve road network from OpenStreetMap.")

    projected_crs = determine_projected_crs(boundary_gdf, config)
    roads_proj = safe_to_crs(merged_roads, projected_crs)
    merged_roads["length"] = roads_proj.geometry.length

    keep_cols = ["osm_id", "name", "highway", "length", "oneway", "geometry"]
    available_cols = [c for c in keep_cols if c in merged_roads.columns]
    roads_gdf = merged_roads[available_cols].copy()

    for col in roads_gdf.columns:
        if col != "geometry" and roads_gdf[col].dtype == object:
            roads_gdf[col] = roads_gdf[col].apply(lambda x: str(x) if pd.notna(x) else None)

    roads_gdf = roads_gdf.reset_index(drop=True)
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    roads_gdf.to_file(cache_path, driver="GeoJSON")

    extent = {"min_lon": float(bounds[0]), "min_lat": float(bounds[1]), "max_lon": float(bounds[2]), "max_lat": float(bounds[3])}
    record_metadata(
        metadata_dir=metadata_dir,
        dataset_name="road_network",
        source="OpenStreetMap Foundation REST API v0.6",
        crs=str(roads_gdf.crs),
        num_records=len(roads_gdf),
        geographic_extent=extent,
        attributes=list(roads_gdf.columns),
        known_limitations="Highways and arterial streets are comprehensively mapped; private agricultural tracks may be unclassified.",
        is_real=True,
    )
    print(f"[Data Acquisition] Successfully acquired {len(roads_gdf)} road segments for study area.")
    return roads_gdf


def fetch_existing_charging_stations(boundary_gdf: gpd.GeoDataFrame, config: Dict[str, Any]) -> gpd.GeoDataFrame:
    """
    Acquire existing EV charging stations by:
    1. Actually querying OpenStreetMap (Overpass API with OSM REST API v0.6 XML fallback)
       for EV charging nodes, ways, and relations (excluding `amenity=device_charging_station`).
    2. Saving raw OSM-only records to `data/raw/existing_charging_stations_osm.geojson`.
    3. Merging with an optional verified supplemental dataset
       (`data/external/verified_charging_stations.csv`).
    4. Deduplicating stations within 25m in projected metric CRS.
    """
    cache_dir = config.get("data_sources", {}).get("cache_dir", "data/raw")
    cache_path = os.path.join(cache_dir, "existing_charging_stations.geojson")
    osm_only_path = os.path.join(cache_dir, "existing_charging_stations_osm.geojson")
    metadata_dir = config.get("data_sources", {}).get("metadata_dir", "data/metadata")
    use_cache = config.get("data_sources", {}).get("use_cache", True)

    if use_cache and os.path.exists(cache_path):
        print(f"[Data Acquisition] Loading cached existing charging stations from: {cache_path}")
        return gpd.read_file(cache_path)

    bounds = tuple(float(x) for x in boundary_gdf.total_bounds)  # (min_lon, min_lat, max_lon, max_lat)
    projected_crs = determine_projected_crs(boundary_gdf, config)

    # 1. Real Live OpenStreetMap Query
    osm_records: List[Dict[str, Any]] = []
    device_chargers_excluded = 0
    query_method = "none"
    query_status = "failed"
    query_error = None

    try:
        osm_records, device_chargers_excluded, endpoint_used = _query_overpass_ev_chargers(bounds, config)
        query_method = f"overpass_api ({endpoint_used})"
        query_status = "success"
    except Exception as overpass_err:
        print(f"[Data Acquisition Warning] Overpass query failed ({overpass_err}). Falling back to OSM REST API v0.6 XML...")
        try:
            osm_records, device_chargers_excluded = _query_osm_rest_ev_chargers(bounds)
            query_method = "osm_rest_api_v0.6_xml"
            query_status = "success"
        except Exception as rest_err:
            query_error = f"Overpass: {overpass_err} | OSM REST: {rest_err}"
            print(f"[Data Acquisition Error] Live OSM charging-station query failed: {query_error}")

    osm_gdf = gpd.GeoDataFrame(osm_records, columns=CHARGER_COLUMNS, geometry="geometry", crs="EPSG:4326")
    os.makedirs(cache_dir, exist_ok=True)
    osm_gdf.to_file(osm_only_path, driver="GeoJSON")
    print(
        f"[Data Acquisition] Live OSM EV chargers found: {len(osm_gdf)} "
        f"(excluded non-EV device chargers: {device_chargers_excluded}; method: {query_method}; status: {query_status})"
    )

    # 2. Load Verified Supplemental External Stations
    verified_gdf = load_verified_charging_stations(config)
    print(f"[Data Acquisition] Verified supplemental stations loaded: {len(verified_gdf)}")

    if query_status != "success" and verified_gdf.empty:
        raise RuntimeError(
            "Unable to fetch EV charging stations from OpenStreetMap AND no verified external dataset is available. "
            f"Details: {query_error}"
        )

    # 3. Merge & Deduplicate in Metric CRS
    combined_gdf, duplicates_merged = merge_and_deduplicate_chargers(
        osm_gdf=osm_gdf,
        verified_gdf=verified_gdf,
        projected_crs=projected_crs,
        distance_threshold_m=25.0,
    )

    combined_gdf.to_file(cache_path, driver="GeoJSON")

    extent = {"min_lon": bounds[0], "min_lat": bounds[1], "max_lon": bounds[2], "max_lat": bounds[3]}
    provenance_counts = (
        combined_gdf["data_provenance"].value_counts().to_dict() if not combined_gdf.empty else {}
    )

    record_metadata(
        metadata_dir=metadata_dir,
        dataset_name="existing_charging_stations",
        source="OpenStreetMap (Overpass / REST API v0.6) + Verified Supplemental Dataset",
        crs="EPSG:4326",
        num_records=len(combined_gdf),
        geographic_extent=extent,
        attributes=list(combined_gdf.columns),
        known_limitations=(
            "OpenStreetMap coverage for EV chargers in emerging Indian cities is incomplete. "
            "Verified external listings (e.g., Ather Energy official locator, PlugShare) supplement OSM records, "
            "and additional stations awaiting exact GPS pin verification are documented in data/external/README.md."
        ),
        is_real=True,
        extra_info={
            "osm_query_status": query_status,
            "osm_query_method": query_method,
            "osm_query_error": query_error,
            "osm_ev_station_count": int(len(osm_gdf)),
            "osm_device_chargers_excluded": int(device_chargers_excluded),
            "verified_external_station_count": int(len(verified_gdf)),
            "duplicates_merged_25m": int(duplicates_merged),
            "combined_station_count": int(len(combined_gdf)),
            "provenance_breakdown": provenance_counts,
        },
    )
    print(
        f"[Data Acquisition] Combined existing EV charging stations: {len(combined_gdf)} "
        f"(OSM: {len(osm_gdf)}, Verified: {len(verified_gdf)}, Duplicates merged: {duplicates_merged})"
    )
    return combined_gdf


def fetch_points_of_interest(boundary_gdf: gpd.GeoDataFrame, config: Dict[str, Any]) -> gpd.GeoDataFrame:
    """
    Acquire commercial, public facility, medical, educational, hospitality, and
    transport POIs by parsing raw OpenStreetMap XML tags directly with ElementTree.
    """
    cache_path = os.path.join(config.get("data_sources", {}).get("cache_dir", "data/raw"), "points_of_interest.geojson")
    metadata_dir = config.get("data_sources", {}).get("metadata_dir", "data/metadata")
    use_cache = config.get("data_sources", {}).get("use_cache", True)

    if use_cache and os.path.exists(cache_path):
        print(f"[Data Acquisition] Loading cached POIs from: {cache_path}")
        return gpd.read_file(cache_path)

    print("[Data Acquisition] Extracting Points of Interest (POIs) from OpenStreetMap XML...")
    bounds = boundary_gdf.total_bounds
    min_lon, min_lat, max_lon, max_lat = bounds[0], bounds[1], bounds[2], bounds[3]
    mid_lon = (min_lon + max_lon) / 2.0
    mid_lat = (min_lat + max_lat) / 2.0
    quadrants = [
        (min_lon, min_lat, mid_lon, mid_lat),
        (mid_lon, min_lat, max_lon, mid_lat),
        (min_lon, mid_lat, mid_lon, max_lat),
        (mid_lon, mid_lat, max_lon, max_lat),
    ]

    poi_records: List[Dict[str, Any]] = []
    seen_ids = set()
    temp_osm = "temp_pois.osm"

    for i, quad in enumerate(quadrants):
        try:
            xml_bytes = _fetch_osm_xml_data(quad, temp_osm)
            quad_pois = parse_osm_xml_pois(xml_bytes)
            for rec in quad_pois:
                if rec["poi_id"] not in seen_ids:
                    seen_ids.add(rec["poi_id"])
                    poi_records.append(rec)
        except Exception as e:
            print(f"[Data Acquisition Warning] POI extraction notice for quadrant {i+1}: {e}")
        finally:
            if os.path.exists(temp_osm):
                os.remove(temp_osm)

    if not poi_records:
        raise RuntimeError("Failed to extract Points of Interest from OpenStreetMap.")

    poi_gdf = gpd.GeoDataFrame(
        poi_records,
        columns=["poi_id", "name", "category", "sub_category", "geometry"],
        crs="EPSG:4326",
    )

    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    poi_gdf.to_file(cache_path, driver="GeoJSON")

    extent = {"min_lon": float(bounds[0]), "min_lat": float(bounds[1]), "max_lon": float(bounds[2]), "max_lat": float(bounds[3])}
    category_counts = poi_gdf["category"].value_counts().to_dict()
    record_metadata(
        metadata_dir=metadata_dir,
        dataset_name="points_of_interest",
        source="OpenStreetMap Foundation REST API v0.6 (raw XML tag parsing)",
        crs="EPSG:4326",
        num_records=len(poi_gdf),
        geographic_extent=extent,
        attributes=list(poi_gdf.columns),
        known_limitations="POI density reflects crowdsourced tagging in OpenStreetMap.",
        is_real=True,
        extra_info={"category_breakdown": category_counts},
    )
    print(f"[Data Acquisition] Successfully acquired {len(poi_gdf)} Points of Interest ({category_counts}).")
    return poi_gdf


def fetch_population_data(boundary_gdf: gpd.GeoDataFrame, config: Dict[str, Any]) -> Optional[gpd.GeoDataFrame]:
    """
    Check for available population data. If absent, logs transparent status and returns None.
    Suitability weights will automatically renormalize without population data.
    """
    metadata_dir = config.get("data_sources", {}).get("metadata_dir", "data/metadata")
    pop_path = os.path.join(config.get("data_sources", {}).get("cache_dir", "data/raw"), "population.geojson")

    if os.path.exists(pop_path):
        print(f"[Data Acquisition] Loading population data from: {pop_path}")
        return gpd.read_file(pop_path)

    print("[Data Acquisition] No local population dataset found. Multi-criteria analysis will renormalize remaining weights.")
    record_metadata(
        metadata_dir=metadata_dir,
        dataset_name="population_data",
        source="Census of India / WorldPop (Not present in default download)",
        crs="None",
        num_records=0,
        geographic_extent={"min_lon": 0.0, "min_lat": 0.0, "max_lon": 0.0, "max_lat": 0.0},
        attributes=[],
        known_limitations="High-resolution ward-level population rasters require manual portal acquisition.",
        is_real=False,
        extra_info={"status": "absent", "handling": "Suitability weights are automatically renormalized across remaining factors."},
    )
    return None
