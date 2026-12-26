# Verified Supplemental EV Charging Station Dataset

This folder stores **real, independently verified EV charging stations** whose locations are published by official operator locators or public EV directories (such as Ather Energy, Tata Power, Zeon, Statiq, or PlugShare), but are **not yet mapped in OpenStreetMap (`amenity=charging_station`)**.

## Why This File Exists

OpenStreetMap is crowdsourced and incomplete in tier-2/tier-3 Indian cities like Raichur. Even after fixing the live Overpass / OSM REST API query in `src/data_acquisition.py`, OpenStreetMap currently contains **0** `amenity=charging_station` EV features across the entire Raichur district (only 1 `amenity=device_charging_station` phone charger at `16.195375, 77.339915`, which is explicitly excluded).

To prevent undercounting real infrastructure while maintaining strict data integrity:
1. `src/data_acquisition.py` fetches live OSM records first and saves them to `data/raw/existing_charging_stations_osm.geojson`.
2. It merges records from `data/external/verified_charging_stations.csv`.
3. Duplicate stations within **25 metres** (measured in projected metric CRS `EPSG:32643`) are removed cleanly.
4. Every record keeps its `source`, `source_url`, `verification_status`, and `data_provenance` (`openstreetmap` vs `verified_external`).

## Currently Included Verified Stations (Exact Published Coordinates)

| ID | Station Name | Operator | Coords (WGS84) | Source |
|---|---|---|---|---|
| `EXT_001` | Ather Space (Sri Vijayalaxmi TVS) – Gowshala Road | Ather Energy | `16.213775, 77.351452` | Official Ather Energy website JSON-LD |
| `EXT_002` | Santoshi's Raichur Hub (YoCharge / Chatura Energies) | YoCharge / Chatura Energies | `16.208390, 77.352540` | PlugShare / Ecogears |
| `EXT_003` | Tata Bellad Showroom Raichur | Tata Power | `16.206700, 77.329900` | PlugShare |

## Known Listings Awaiting Exact GPS Pin Verification

The following stations appear in public listings / directories, but their **exact GPS coordinates could not be reliably extracted from primary machine-readable sources** at build time. Per our zero-fabrication policy, **no guessed coordinates were invented** for them. If you verify their exact pin in the Ather App, PlugShare, or Google Maps, append a row to `verified_charging_stations.csv` and re-run `python main.py`:

- **Ather Grid – Thimmapurpet**: First Floor, Shop No. 4, Thimmapurpet, Raichur, Karnataka 584101
- **Ather Grid – SPV Central Market**: Raichur, Karnataka
- **I-NOK Entertainment (Joulepoint, 120 kW DC)**: 12/10-1-1, Manchalepur, Raichur, Karnataka 584102
- **Mahaveer Auto Service (HP Petroleum)**: 213, Arab Mohalla, Haji Colony, Androon Quilla, Raichur, Karnataka 584101
- **Zeon Charging Station – Pearl Lodge**: 144, New Colony, Chicksugur, Karnataka 584134 *(note: Chicksugur lies outside the ~95.9 km² municipal core boundary along the highway)*
