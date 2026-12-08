#!/usr/bin/env python3
"""
Portugal Property Intelligence - Geodata Extraction
Grundstück NIC AAA001303314 (Monsanto e Idanha-a-Velha, Idanha-a-Nova)

Reproduzierbarer Abruf amtlicher Geodaten (DGT OGC API, SNIT-WMS, Património-WFS,
ICNF-WFS, APA-WFS, Copernicus DEM), Verschneidung mit dem Katasterpolygon in
EPSG:3763 und Ausgabe eines Due-Diligence-Pakets.

Aufruf:  python fetch_property.py            (schreibt in das Verzeichnis dieses Skripts)
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from shapely.geometry import Point, box, mapping
from shapely.ops import unary_union
from urllib3.util.retry import Retry

# --------------------------------------------------------------------------------------
# Stammdaten (Vorgabe des Auftrags) - werden gegen die API validiert, nicht übernommen
# --------------------------------------------------------------------------------------
PROPERTY = {
    "adresse": "Rua de Monsantel 5, 6060-084 Monsanto, Portugal",
    "gps_wgs84": [40.0535585, -7.1334529],
    "distrito": "Castelo Branco",
    "concelho": "Idanha-a-Nova",
    "freguesia": "Monsanto e Idanha-a-Velha",
    "dicofre": "050520",
    "nic": "AAA001303314",
    "inspire_id": "PT.DGT.CP.AAA001303314",
    "hist_katasterreferenz": "050520_N_6",
    "amtliche_flaeche_m2": 8838,
    "bbox_wgs84": [-7.134047, 40.052746, -7.132735, 40.053910],
}

OGC = "https://ogcapi.dgterritorio.gov.pt"
SNIG_SEARCH = "https://snig.dgterritorio.gov.pt/rndg/srv/api/search/records/_search"
CRS_M = "EPSG:3763"  # PT-TM06/ETRS89
CRS_LL = "EPSG:4326"
UA = "monsanto-property-geodata/1.0 (python-requests)"

ROOT = Path(__file__).resolve().parent
RAW, PROC, DOCS, CACHE = ROOT / "raw", ROOT / "processed", ROOT / "documents", ROOT / "_cache"
for d in (RAW, PROC, DOCS):  # jeder Lauf erzeugt einen sauberen Stand (Cache bleibt)
    shutil.rmtree(d, ignore_errors=True)
for d in (RAW, RAW / "pages", RAW / "meta", RAW / "wms", PROC, DOCS, CACHE):
    d.mkdir(parents=True, exist_ok=True)

NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")
ERRORS: list[dict] = []
SOURCES: dict[str, dict] = {}

# Status-Vokabular (bewusst getrennt - ein API-Fehler ist NIE "keine Auflage")
S_OVERLAP = "ueberschneidung"
S_NO_OVERLAP = "keine_raeumliche_ueberschneidung"
S_NO_DATA = "keine_daten_verfuegbar"
S_API_ERR = "api_fehler"
S_INCOMPLETE = "unvollstaendige_daten"
S_UNVERIFIED = "nicht_verifiziert"


# --------------------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------------------
def make_session() -> requests.Session:
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=2, status_forcelist=(429, 502, 503, 504),
                  allowed_methods=("GET", "POST"))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = UA
    return s


HTTP = make_session()


def log_error(source: str, layer: str, url: str, status, message: str, kind: str = S_API_ERR):
    ERRORS.append({"source": source, "layer": layer, "url": url, "http_status": status,
                   "kind": kind, "message": str(message)[:800],
                   "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    print(f"  [!] {source}/{layer}: {kind} {status} {str(message)[:160]}")


def fetch(url: str, *, source: str, layer: str, params=None, timeout=90, method="GET",
          json_body=None, expect=None, headers=None) -> requests.Response | None:
    try:
        r = HTTP.request(method, url, params=params, json=json_body, timeout=timeout, headers=headers)
    except Exception as e:  # noqa: BLE001
        log_error(source, layer, url, None, f"{type(e).__name__}: {e}")
        return None
    if r.status_code != 200:
        log_error(source, layer, r.url, r.status_code, r.text[:500])
        return None
    if expect == "json":
        try:
            r.json()
        except ValueError:
            log_error(source, layer, r.url, 200, "Antwort ist kein JSON: " + r.text[:300])
            return None
    if expect == "pdf" and not r.content.startswith(b"%PDF"):
        log_error(source, layer, r.url, 200, "Antwort ist kein PDF (" + r.headers.get("content-type", "") + ")")
        return None
    if expect == "image" and not r.headers.get("content-type", "").startswith("image"):
        log_error(source, layer, r.url, 200, "Antwort ist kein Bild: " + r.text[:300])
        return None
    return r


def add_source(key: str, **kw):
    SOURCES.setdefault(key, {"retrieved_at": NOW})
    SOURCES[key].update({k: v for k, v in kw.items() if v is not None})


def wjson(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


# --------------------------------------------------------------------------------------
# Metadaten (SNIG/GeoNetwork) -> Datenstand und Lizenz
# --------------------------------------------------------------------------------------
_SNIG_CACHE: dict[str, dict] = {}


def snig_metadata(uuid: str) -> dict:
    if not uuid:
        return {}
    if uuid in _SNIG_CACHE:
        return _SNIG_CACHE[uuid]
    body = {"query": {"ids": {"values": [uuid]}}, "size": 1}
    r = fetch(SNIG_SEARCH, source="SNIG", layer=f"meta:{uuid}", method="POST", json_body=body,
              expect="json", timeout=60, headers={"Accept": "application/json"})
    out: dict = {"snig_uuid": uuid, "snig_url": f"https://snig.dgterritorio.gov.pt/rndg/srv/por/catalog.search#/metadata/{uuid}"}
    if r is not None:
        hits = r.json().get("hits", {}).get("hits", [])
        if hits:
            src = hits[0]["_source"]
            wjson(RAW / "meta" / f"snig_{uuid}.json", src)
            out["title"] = (src.get("resourceTitleObject") or {}).get("default")
            lic = []
            for k, v in src.items():
                if re.search(r"(licenseObject|OtherConstraintsObject|UseLimitationObject|legalConstraints)", k):
                    for item in (v if isinstance(v, list) else [v]):
                        if isinstance(item, dict):
                            item = item.get("default") or item.get("langpor") or json.dumps(item, ensure_ascii=False)
                        if item and str(item) not in lic:
                            lic.append(str(item))
            out["license_constraints"] = lic or None
            dates = {}
            for k in ("resourceDate", "publicationDateForResource", "changeDate", "revisionDateForResource",
                      "creationDateForResource", "resourceTemporalDateRange", "dateStamp"):
                if src.get(k):
                    dates[k] = src[k]
            out["dates"] = dates or None
            out["organisation"] = [(o.get("organisationObject") or {}).get("default")
                                   for o in (src.get("contactForResource") or []) if isinstance(o, dict)] or None
        else:
            out["note"] = "SNIG-Record nicht gefunden"
    _SNIG_CACHE[uuid] = out
    return out


# --------------------------------------------------------------------------------------
# OGC API Features (DGT)
# --------------------------------------------------------------------------------------
def ogc_collection_meta(cid: str) -> dict | None:
    r = fetch(f"{OGC}/collections/{cid}", params={"f": "json"}, source="DGT OGC API",
              layer=cid, expect="json")
    if r is None:
        return None
    meta = r.json()
    wjson(RAW / "meta" / f"ogc_{cid}.json", meta)
    canon = next((l["href"] for l in meta.get("links", []) if l.get("rel") == "canonical"), "")
    m = re.search(r"metadata/([0-9a-fA-F-]{20,})", canon)
    meta["_snig_uuid"] = m.group(1) if m else None
    return meta


def ogc_items(cid: str, bbox_ll, name: str, extra=None, limit=1000, max_pages=50, check_complete=True):
    """Lädt alle Features (mit Paginierung über rel=next). Rohseiten werden unverändert gespeichert."""
    params = {"f": "json", "limit": limit}
    if bbox_ll is not None:
        params["bbox"] = ",".join(f"{v:.6f}" for v in bbox_ll)
    if extra:
        params.update(extra)
    url, feats, page, matched, info = f"{OGC}/collections/{cid}/items", [], 0, None, {}
    while url and page < max_pages:
        r = fetch(url, params=params if page == 0 else None, source="DGT OGC API", layer=cid,
                  expect="json", timeout=180)
        if r is None:
            info["status"] = S_API_ERR if page == 0 else S_INCOMPLETE
            info["request_url"] = url
            break
        (RAW / "pages" / f"{name}_p{page:03d}.json").write_bytes(r.content)
        d = r.json()
        if page == 0:
            info["request_url"] = r.url
            info["timeStamp"] = d.get("timeStamp")
        if "features" not in d:
            log_error("DGT OGC API", cid, r.url, 200, "keine 'features' in Antwort: " + r.text[:300])
            info["status"] = S_API_ERR
            break
        feats.extend(d["features"])
        matched = d.get("numberMatched", matched)
        nxt = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        url, page = nxt, page + 1
        if not d["features"]:
            break
    info.setdefault("status", "ok")
    info["pages"] = page
    info["numberMatched"] = matched
    info["numberReturned_total"] = len(feats)
    if check_complete and info["status"] == "ok" and matched is not None and matched != len(feats):
        info["status"] = S_INCOMPLETE
        log_error("DGT OGC API", cid, info.get("request_url", ""), 200,
                  f"numberMatched={matched} aber {len(feats)} Features geladen", kind=S_INCOMPLETE)
    fc = {"type": "FeatureCollection", "features": feats,
          "x_source": {"url": info.get("request_url"), "retrieved_at": NOW, "pages": page,
                       "numberMatched": matched}}
    if info["status"] != S_API_ERR:
        wjson(RAW / f"{name}.geojson", fc)
    gdf = to_gdf(feats)
    return gdf, info


def to_gdf(features, crs=CRS_LL) -> gpd.GeoDataFrame:
    feats = [f for f in features if f.get("geometry")]
    if not feats:
        return gpd.GeoDataFrame(geometry=[], crs=crs)
    gdf = gpd.GeoDataFrame.from_features(feats)
    if gdf.crs is None:
        b = gdf.total_bounds
        gdf = gdf.set_crs(CRS_M if np.nanmax(np.abs(b)) > 1000 else crs)
    gdf["_fid"] = [f.get("id") for f in feats]
    gdf["geometry"] = gdf.geometry.make_valid()
    return gdf


# --------------------------------------------------------------------------------------
# Generischer WFS 2.0 (ArcGIS / GeoServer)
# --------------------------------------------------------------------------------------
def wfs_get(base: str, typename: str, name: str, bbox_ll, source: str, out_fmt="GEOJSON",
            bbox_mode="urn_latlon", count=5000):
    minx, miny, maxx, maxy = bbox_ll
    if bbox_mode == "urn_latlon":
        bbox = f"{miny},{minx},{maxy},{maxx},urn:ogc:def:crs:EPSG::4326"
    else:  # Projektionsbox EPSG:3763
        b = gpd.GeoSeries([box(*bbox_ll)], crs=CRS_LL).to_crs(CRS_M).total_bounds
        bbox = f"{b[0]:.1f},{b[1]:.1f},{b[2]:.1f},{b[3]:.1f},EPSG:3763"
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": typename,
              "bbox": bbox, "outputFormat": out_fmt, "count": count}
    r = fetch(base, params=params, source=source, layer=typename, timeout=180)
    info = {"request_url": r.url if r is not None else base, "status": "ok"}
    if r is None:
        info["status"] = S_API_ERR
        return gpd.GeoDataFrame(geometry=[], crs=CRS_LL), info
    (RAW / f"{name}.geojson").write_bytes(r.content)
    try:
        d = r.json()
    except ValueError:
        log_error(source, typename, r.url, 200, "kein GeoJSON: " + r.text[:300])
        info["status"] = S_API_ERR
        return gpd.GeoDataFrame(geometry=[], crs=CRS_LL), info
    feats = d.get("features", [])
    info["numberReturned_total"] = len(feats)
    if len(feats) >= count:
        info["status"] = S_INCOMPLETE
        log_error(source, typename, r.url, 200, f"count-Limit {count} erreicht", kind=S_INCOMPLETE)
    return to_gdf(feats), info


# --------------------------------------------------------------------------------------
# Geometrie-Helfer
# --------------------------------------------------------------------------------------
def bbox_ll_of(geom_m, buffer_m: float):
    return tuple(gpd.GeoSeries([geom_m.buffer(buffer_m)], crs=CRS_M).to_crs(CRS_LL).total_bounds)


def class_key(row, fields):
    vals = [str(row[f]) for f in fields if f in row and pd.notna(row[f]) and str(row[f]).strip()]
    return " | ".join(vals) if vals else "(ohne Klassenattribut)"


def pick_fields(gdf, wanted):
    if wanted:
        f = [w for w in wanted if w in gdf.columns]
        if f:
            return f
    n4 = [c for c in gdf.columns if re.search(r"_n4_[cl]$", c)]
    if n4:
        return sorted(n4)
    for cand in ("tipologia", "designacao", "categoria", "classe", "nome", "servidao"):
        if cand in gdf.columns:
            return [cand]
    return []


def analyse_layer(gdf_ll, prop_m, fields, layer_name):
    """Überschneidungen (pro Klasse aufgelöst -> keine Doppelzählung) und Umgebung."""
    res = {"n_features_im_suchraum": int(len(gdf_ll)), "klassen_im_grundstueck": [],
           "umgebung": [], "class_fields": fields}
    inter_feats = []
    if gdf_ll.empty:
        return res, inter_feats
    g = gdf_ll.to_crs(CRS_M)
    g = g[~g.geometry.is_empty & g.geometry.notna()].copy()
    g["_cls"] = g.apply(lambda r: class_key(r, fields), axis=1)
    A = prop_m.area
    gtypes = set(g.geom_type.str.replace("Multi", ""))
    res["geometrietyp"] = sorted(gtypes)
    for cls, grp in g.groupby("_cls"):
        polys = grp[grp.geom_type.isin(["Polygon", "MultiPolygon"])]
        lines = grp[grp.geom_type.isin(["LineString", "MultiLineString"])]
        pts = grp[grp.geom_type.isin(["Point", "MultiPoint"])]
        dist = float(grp.distance(prop_m).min())
        entry = {"klasse": cls, "n_objekte": int(len(grp)), "min_distanz_m": round(dist, 1)}
        if not polys.empty:
            u = unary_union(list(polys.geometry)).intersection(prop_m)
            a = u.area if not u.is_empty else 0.0
            if a > 0.01:
                e = dict(entry, flaeche_m2=round(a, 1), anteil_prozent=round(100 * a / A, 2))
                res["klassen_im_grundstueck"].append(e)
                inter_feats.append({"geometry": u, "layer": layer_name, "klasse": cls,
                                    "flaeche_m2": round(a, 1), "anteil_prozent": round(100 * a / A, 2)})
                continue
        if not lines.empty:
            u = unary_union(list(lines.geometry)).intersection(prop_m)
            if not u.is_empty and u.length > 0.01:
                e = dict(entry, laenge_im_grundstueck_m=round(u.length, 1))
                res["klassen_im_grundstueck"].append(e)
                inter_feats.append({"geometry": u, "layer": layer_name, "klasse": cls,
                                    "laenge_m": round(u.length, 1)})
                continue
        if not pts.empty:
            inside = pts[pts.intersects(prop_m)]
            if len(inside):
                res["klassen_im_grundstueck"].append(dict(entry, n_im_grundstueck=int(len(inside))))
                for geom in inside.geometry:
                    inter_feats.append({"geometry": geom, "layer": layer_name, "klasse": cls})
                continue
        res["umgebung"].append(entry)
    res["umgebung"].sort(key=lambda e: e["min_distanz_m"])
    polys_all = g[g.geom_type.isin(["Polygon", "MultiPolygon"])]
    if not polys_all.empty:
        u = unary_union(list(polys_all.geometry)).intersection(prop_m)
        res["layer_gesamt_flaeche_m2"] = round(u.area, 1)
        res["layer_gesamt_anteil_prozent"] = round(100 * u.area / A, 2)
        res["abdeckung_hinweis"] = ("Summe der Klassen > 100 % deutet auf überlappende Polygone "
                                    "unterschiedlicher Klassen hin (keine Doppelzählung innerhalb einer Klasse).")
    res["min_distanz_m"] = round(float(g.distance(prop_m).min()), 1)
    return res, inter_feats


# --------------------------------------------------------------------------------------
# Layer-Konfiguration
# --------------------------------------------------------------------------------------
OGC_LAYERS = [
    # file-name,     collection,                     Suchpuffer m, Klassenfelder,                              Thema
    ("crus",         "crus",                          300, ["classe_2021", "categoria_2021", "designacao_no_plano"], "Planungsrecht (CRUS)"),
    ("ran",          "srup_ran",                      300, ["tipologia", "designacao"],                    "RAN"),
    ("ren",          "srup_ren_areal",                300, ["tipologia", "designacao"],                    "REN Flächen"),
    ("ren_linear",   "srup_ren_linear",               300, ["tipologia", "designacao"],                    "REN Linien"),
    ("cos",          "cos2025v1",                     300, ["cos25v1_n4_c", "cos25v1_n4_l"],                "Bodennutzung COS2025"),
    ("cos2023",      "cos2023v1",                     300, None,                                           "Bodennutzung COS2023"),
    ("cosc2025",     "COSc2025",                      300, None,                                           "Bodennutzung konjunkturell 2025"),
    ("wildfire",     "srup_perigosidade_inc_rural",   300, ["tipologia"],                                  "Waldbrandgefahr"),
    ("sgifr_areas",  "sgifr_areas",                  1000, None,                                           "SGIFR Flächen"),
    ("sgifr_linhas", "sgifr_linhas",                 1000, None,                                           "SGIFR Linien"),
    ("sgifr_pontos", "sgifr_pontos",                 1000, None,                                           "SGIFR Punkte"),
    ("natura_zpe",   "srup_zpe",                     5000, None,                                           "Natura 2000 ZPE"),
    ("natura_zec",   "srup_zec",                     5000, None,                                           "Natura 2000 ZEC"),
    ("areas_protegidas", "srup_areas_protegidas",    5000, None,                                           "Schutzgebiete"),
    ("arvores_areal", "srup_arvores_areal",          1000, None,                                           "Bäume öff. Interesse"),
    ("arvores_point", "srup_arvores_point",          1000, None,                                           "Bäume öff. Interesse"),
    ("albufeiras",   "srup_albufeiras",              3000, None,                                           "Stauseen (öff. Gewässer)"),
    ("aquiferos",    "srup_aquiferos",               3000, None,                                           "Trinkwasserfassungen"),
    ("defesa_militar", "srup_defesa_militar",        3000, None,                                           "Militär"),
    ("defesa_militar_zonas", "srup_defesa_militar_zonas", 3000, None,                                      "Militär Zonen"),
    ("aeronautica",  "srup_aeronautica",             3000, None,                                           "Luftfahrt"),
    ("marcos_geod",  "srup_marcos_geod",             1000, None,                                           "Geodätische Marken"),
    ("rede_viaria_srup", "srup_rede_viaria",         1000, ["tipologia", "designacao"],                    "Straßen-Servitut"),
    ("rede_eletrica", "srup_rede_eletrica",          3000, None,                                           "Stromnetz (SRUP)"),
    ("rede_ferroviaria", "srup_rede_ferroviaria",    5000, None,                                           "Bahn"),
    ("estradas",     "estradas",                     2000, ["nome"],                                       "Straßennetz"),
    ("linhas_agua",  "linhas_agua",                  1000, ["namn1"],                                      "Gewässer"),
    ("curvas_nivel", "altimetria_curvas_nivel",       150, ["h_ortometr"],                                 "Höhenlinien"),
    ("cotas",        "altimetria_pontos",            1000, None,                                           "Höhenpunkte"),
]

EXT_WFS = [
    # name, base, typename, buffer, fields, source, bbox_mode, outFormat, snig uuid, thema
    ("patrimonio_zep", "https://geo.patrimoniocultural.gov.pt/arcgis/services/PatrimonioClassificadoEmViasClassificacao/Atlas_Patrimonio_Servicos/MapServer/WFSServer",
     "PatrimonioClassificadoEmViasClassificacao_Atlas_Patrimonio_Servicos:ZEP", 5000, None, "Património Cultural I.P.", "urn_latlon", "GEOJSON",
     "e161388f-dca4-4d8c-bfcf-1725e144f7bb", "Denkmalschutz ZEP"),
    ("patrimonio_zgp", "https://geo.patrimoniocultural.gov.pt/arcgis/services/PatrimonioClassificadoEmViasClassificacao/Atlas_Patrimonio_Servicos/MapServer/WFSServer",
     "PatrimonioClassificadoEmViasClassificacao_Atlas_Patrimonio_Servicos:ZGP", 5000, None, "Património Cultural I.P.", "urn_latlon", "GEOJSON",
     "e161388f-dca4-4d8c-bfcf-1725e144f7bb", "Denkmalschutz ZGP"),
    ("patrimonio_restricoes", "https://geo.patrimoniocultural.gov.pt/arcgis/services/PatrimonioClassificadoEmViasClassificacao/Atlas_Patrimonio_Servicos/MapServer/WFSServer",
     "PatrimonioClassificadoEmViasClassificacao_Atlas_Patrimonio_Servicos:Restricoes", 5000, None, "Património Cultural I.P.", "urn_latlon", "GEOJSON",
     "e161388f-dca4-4d8c-bfcf-1725e144f7bb", "Denkmalschutz Restriktionen"),
    ("patrimonio_imovel", "https://geo.patrimoniocultural.gov.pt/arcgis/services/PatrimonioClassificadoEmViasClassificacao/Atlas_Patrimonio_Servicos/MapServer/WFSServer",
     "PatrimonioClassificadoEmViasClassificacao_Atlas_Patrimonio_Servicos:PatrimonioImovel", 5000, None, "Património Cultural I.P.", "urn_latlon", "GEOJSON",
     "e161388f-dca4-4d8c-bfcf-1725e144f7bb", "Denkmäler"),
    ("arqueologia", "https://geo.patrimoniocultural.gov.pt/arcgis/services/PatrimonioArqueologico/Sitios_Arqueologicos/MapServer/WFSServer",
     None, 2000, None, "Património Cultural I.P.", "urn_latlon", "GEOJSON",
     "f02c3572-3209-4d19-9693-c194f2541319", "Archäologische Fundstellen"),
    ("icnf_zec", "https://si.icnf.pt/wfs/zec", None, 5000, None, "ICNF", "proj", "application/json",
     "81d14922-a193-45ee-b209-75b47615c133", "Natura 2000 ZEC (ICNF)"),
    ("icnf_zpe", "https://si.icnf.pt/wfs/zpe", None, 5000, None, "ICNF", "proj", "application/json",
     "54ec0a53-0fa2-47ab-8a7e-f1ce52cea936", "Natura 2000 ZPE (ICNF)"),
    ("flood_area", "https://inspire.apambiente.pt/getogc/services/INSPIRE/NZ_Diretiva200760CE_ptcont_20/MapServer/WFSServer",
     "INSPIRE_NZ_Diretiva200760CE_ptcont_20:NZ.FloodedArea", 3000, None, "APA", "urn_latlon", "GEOJSON",
     "bfe53aa5-5593-45be-9acb-df7c4063d4db", "Überschwemmungsgebiete (RL 2007/60/EG)"),
    ("flood_risk", "https://inspire.apambiente.pt/getogc/services/INSPIRE/NZ_Diretiva200760CE_ptcont_20/MapServer/WFSServer",
     "INSPIRE_NZ_Diretiva200760CE_ptcont_20:NZ.FloodRiskZone", 3000, None, "APA", "urn_latlon", "GEOJSON",
     "bfe53aa5-5593-45be-9acb-df7c4063d4db", "Hochwasser-Risikozonen"),
]

PDM_WMS = "https://servicos.dgterritorio.pt/sdisnitWMSPDM1_0505_073_1/wmservice.aspx"
REN_WMS = "https://servicos.dgterritorio.pt/SDISNITWMSREN_0505_1/WMService.aspx"
PDM_UUID = "4b0f1f25-a95e-45b4-acb1-9e727b1caf1b"
REN_UUID = "0BA0AB77-35D7-4C89-BE88-7276F05185C8"
CRUS_MUN_UUID = "57c06510-ce3c-4810-987c-45095609f769"
CM_PDM_PAGE = "https://www.cm-idanhanova.pt/areas/urbanismo-e-planeamento/pdm.aspx"
DEM_URL = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N40_00_W008_00_DEM/"
           "Copernicus_DSM_COG_10_N40_00_W008_00_DEM.tif")


def wfs_first_typename(base: str, source: str) -> str | None:
    r = fetch(base, params={"service": "WFS", "version": "2.0.0", "request": "GetCapabilities"},
              source=source, layer="GetCapabilities")
    if r is None:
        return None
    names = re.findall(r"<(?:wfs:)?Name>([^<]+)</(?:wfs:)?Name>", r.text)
    return names[0] if names else None


# --------------------------------------------------------------------------------------
# 1) Grundstück
# --------------------------------------------------------------------------------------
def step_property():
    print("[1] Katasterpolygon über NIC")
    meta = ogc_collection_meta("cadastro")
    r = fetch(f"{OGC}/collections/cadastro/items",
              params={"f": "json", "nationalcadastralreference": PROPERTY["nic"]},
              source="DGT OGC API", layer="cadastro", expect="json")
    if r is None:
        sys.exit("Katasterpolygon nicht abrufbar - Abbruch (siehe errors.json)")
    (RAW / "cadastro_nic.json").write_bytes(r.content)
    d = r.json()
    if d.get("numberMatched") != 1 or len(d["features"]) != 1:
        log_error("DGT OGC API", "cadastro", r.url, 200, f"NIC liefert {d.get('numberMatched')} Treffer",
                  kind=S_UNVERIFIED)
    f = d["features"][0]
    prop_ll = to_gdf([f])
    prop_m = prop_ll.to_crs(CRS_M).geometry.iloc[0]
    p = f["properties"]
    gps = gpd.GeoSeries([Point(PROPERTY["gps_wgs84"][1], PROPERTY["gps_wgs84"][0])], crs=CRS_LL).to_crs(CRS_M).iloc[0]
    given_bbox = PROPERTY["bbox_wgs84"]
    bb = prop_ll.total_bounds
    validation = {
        "nic_treffer": d.get("numberMatched"),
        "nic_api": p.get("nationalcadastralreference"),
        "nic_stimmt": p.get("nationalcadastralreference") == PROPERTY["nic"],
        "inspire_id_stimmt": p.get("inspireid") == PROPERTY["inspire_id"],
        "dicofre_api": p.get("administrativeunit"),
        "dicofre_stimmt": p.get("administrativeunit") == PROPERTY["dicofre"],
        "areavalue_api_m2": p.get("areavalue"),
        "flaeche_geometrie_epsg3763_m2": round(prop_m.area, 2),
        "abweichung_geometrie_vs_amtlich_prozent": round(100 * (prop_m.area - PROPERTY["amtliche_flaeche_m2"]) / PROPERTY["amtliche_flaeche_m2"], 3),
        "umfang_m": round(prop_m.length, 2),
        "geometrie_gueltig": bool(prop_ll.geometry.iloc[0].is_valid),
        "geometrietyp": prop_ll.geom_type.iloc[0],
        "anzahl_teilflaechen": len(getattr(prop_m, "geoms", [prop_m])),
        "anzahl_stuetzpunkte": int(sum(len(pg.exterior.coords) for pg in getattr(prop_m, "geoms", [prop_m]))),
        "bbox_api_wgs84": [round(v, 6) for v in bb],
        "bbox_vorgabe_wgs84": given_bbox,
        "bbox_max_abweichung_grad": round(float(np.max(np.abs(np.array(bb) - np.array(given_bbox)))), 7),
        "gps_punkt_im_polygon": bool(prop_m.contains(gps)),
        "gps_distanz_zum_polygon_m": round(prop_m.distance(gps), 2),
        "gps_distanz_zum_schwerpunkt_m": round(prop_m.centroid.distance(gps), 2),
        "schwerpunkt_wgs84": list(gpd.GeoSeries([prop_m.centroid], crs=CRS_M).to_crs(CRS_LL).iloc[0].coords[0][::-1]),
        "beginlifespanversion": p.get("beginlifespanversion"),
    }
    prop_ll.drop(columns=["_fid"]).to_file(PROC / "property.geojson", driver="GeoJSON")
    add_source("cadastro", name="Cadastro Predial (Continente) - DGT", url=r.url,
               collection_title=meta.get("title") if meta else None,
               data_date=p.get("beginlifespanversion"), **snig_metadata(meta.get("_snig_uuid") if meta else None))
    print(f"    Fläche {prop_m.area:.1f} m² (amtlich {p.get('areavalue')}), GPS im Polygon: {validation['gps_punkt_im_polygon']}")
    return prop_ll, prop_m, p, validation


# --------------------------------------------------------------------------------------
# 2) Verwaltungsgrenzen / Abdeckungsprüfung
# --------------------------------------------------------------------------------------
def step_admin(prop_m):
    print("[2] CAOP2025 Verwaltungszuordnung")
    out = {}
    bb = bbox_ll_of(prop_m, 1)
    for cid in ("freguesias", "municipios"):
        meta = ogc_collection_meta(cid)
        g, info = ogc_items(cid, bb, f"caop_{cid}")
        if info["status"] == S_API_ERR or g.empty:
            out[cid] = {"status": info["status"]}
            continue
        gm = g.to_crs(CRS_M)
        hit = g[gm.intersects(prop_m)]
        out[cid] = {"status": "ok", "treffer": json.loads(hit.drop(columns="geometry").to_json(default_handler=str))}
        out[cid + "_geometry"] = hit
        add_source(f"caop_{cid}", name=f"CAOP2025 {cid} - DGT", url=info["request_url"],
                   **snig_metadata(meta.get("_snig_uuid") if meta else None))
    return out


# --------------------------------------------------------------------------------------
# 3) DGT OGC API Layer
# --------------------------------------------------------------------------------------
def step_ogc_layers(prop_m, concelho_bbox, available):
    print("[3] DGT OGC API Layer")
    results, inters, gdfs = {}, [], {}
    for name, cid, buf, fields, topic in OGC_LAYERS:
        print(f"  - {cid} ({buf} m)")
        entry = {"collection": cid, "thema": topic, "suchpuffer_m": buf}
        if cid not in available:
            entry["status"] = S_NO_DATA
            entry["hinweis"] = "Collection nicht im aktuellen API-Katalog"
            log_error("DGT OGC API", cid, f"{OGC}/collections", None, "Collection nicht im Katalog", kind=S_NO_DATA)
            results[name] = entry
            continue
        meta = ogc_collection_meta(cid)
        g, info = ogc_items(cid, bbox_ll_of(prop_m, buf), name)
        entry.update(info)
        if info["status"] == S_API_ERR:
            entry["hinweis"] = "Abfrage fehlgeschlagen - KEINE Aussage über Vorhandensein möglich"
            results[name] = entry
            continue
        fl = pick_fields(g, fields)
        ana, feats = analyse_layer(g, prop_m, fl, name)
        entry.update(ana)
        if info["status"] == S_INCOMPLETE:
            pass
        elif ana["klassen_im_grundstueck"]:
            entry["status"] = S_OVERLAP
        elif len(g):
            entry["status"] = S_NO_OVERLAP
        else:
            # 0 Objekte im Suchraum: ist die Collection im Concelho überhaupt befüllt?
            gc, ci = ogc_items(cid, concelho_bbox, f"_coverage_{name}", limit=1, max_pages=1,
                                 check_complete=False)
            (RAW / f"_coverage_{name}.geojson").unlink(missing_ok=True)
            if ci["status"] == S_API_ERR:
                entry["status"] = S_UNVERIFIED
                entry["hinweis"] = "0 Objekte im Suchraum, Abdeckungsprüfung fehlgeschlagen"
            elif (ci.get("numberMatched") or len(gc)) == 0:
                entry["status"] = S_NO_DATA
                entry["hinweis"] = ("Collection enthält im gesamten Concelho-Rechteck keine Objekte - "
                                    "Datenlücke möglich, NICHT als 'keine Auflage' zu werten")
            else:
                entry["status"] = S_NO_OVERLAP
                entry["hinweis"] = (f"keine Objekte im Umkreis von {buf} m; Collection im Concelho-Rechteck "
                                    f"befüllt ({ci.get('numberMatched')} Objekte)")
        results[name] = entry
        inters.extend(feats)
        if len(g):
            gdfs[name] = g
        temporal = ((meta or {}).get("extent") or {}).get("temporal")
        add_source(f"ogc_{cid}", name=f"{(meta or {}).get('title', cid)} - DGT OGC API", url=info.get("request_url"),
                   collection=cid, temporal_extent=temporal,
                   **snig_metadata((meta or {}).get("_snig_uuid")))
    return results, inters, gdfs


# --------------------------------------------------------------------------------------
# 4) Externe WFS
# --------------------------------------------------------------------------------------
def step_ext_wfs(prop_m):
    print("[4] Externe WFS (Património, ICNF, APA)")
    results, inters, gdfs = {}, [], {}
    for name, base, tn, buf, fields, source, mode, fmt, uuid, topic in EXT_WFS:
        print(f"  - {name}")
        entry = {"thema": topic, "quelle": source, "suchpuffer_m": buf}
        if tn is None:
            tn = wfs_first_typename(base, source)
            if tn is None:
                entry["status"] = S_API_ERR
                results[name] = entry
                continue
        entry["typename"] = tn
        g, info = wfs_get(base, tn, name, bbox_ll_of(prop_m, buf), source, out_fmt=fmt, bbox_mode=mode)
        entry.update(info)
        if info["status"] == S_API_ERR:
            entry["hinweis"] = "Abfrage fehlgeschlagen - KEINE Aussage über Vorhandensein möglich"
            results[name] = entry
            continue
        fl = pick_fields(g, fields) if not g.empty else []
        if not fl and not g.empty:
            for c in g.columns:
                if re.search(r"(design|nome|name|categ|tipo|grau|siteName|code|ZEP|ZGP)", c, re.I) and c != "geometry":
                    fl.append(c)
                    if len(fl) >= 2:
                        break
        ana, feats = analyse_layer(g, prop_m, fl, name)
        entry.update(ana)
        if info["status"] != S_INCOMPLETE:
            entry["status"] = S_OVERLAP if ana["klassen_im_grundstueck"] else S_NO_OVERLAP
            if not len(g):
                entry["hinweis"] = f"keine Objekte im Umkreis von {buf} m (Dienst antwortete fehlerfrei)"
        results[name] = entry
        inters.extend(feats)
        if len(g):
            gdfs[name] = g
        add_source(name, name=f"{topic} - {source}", url=info.get("request_url"), typename=tn,
                   **snig_metadata(uuid))
    return results, inters, gdfs


# --------------------------------------------------------------------------------------
# 5) SNIT WMS: PDM (Ordenamento/Condicionantes), REN-Karte
# --------------------------------------------------------------------------------------
def wms_caps(base, name, source):
    r = fetch(base, params={"service": "WMS", "request": "GetCapabilities", "version": "1.3.0"},
              source=source, layer="GetCapabilities")
    if r is None:
        return None, []
    (RAW / "wms" / f"{name}_capabilities.xml").write_bytes(r.content)
    layers = re.findall(r"<Layer[^>]*queryable=\"1\"[^>]*>\s*<Name>(.*?)</Name>\s*<Title>(.*?)</Title>", r.text)
    if not layers:
        layers = re.findall(r"<Layer[^>]*>\s*<Name>(.*?)</Name>\s*<Title>(.*?)</Title>", r.text)
    fmts = re.findall(r"<GetFeatureInfo>(.*?)</GetFeatureInfo>", r.text, re.S)
    info_formats = re.findall(r"<Format>(.*?)</Format>", fmts[0]) if fmts else []
    return info_formats, layers


def sample_points(prop_m, n=9):
    """Repräsentativer Punkt + gleichmäßiges Raster innerhalb des Polygons."""
    pts = [prop_m.representative_point()]
    minx, miny, maxx, maxy = prop_m.bounds
    k = 5
    for x in np.linspace(minx, maxx, k + 2)[1:-1]:
        for y in np.linspace(miny, maxy, k + 2)[1:-1]:
            p = Point(x, y)
            if prop_m.buffer(-3).contains(p):
                pts.append(p)
    # gleichmäßig ausdünnen
    if len(pts) > n:
        idx = np.linspace(0, len(pts) - 1, n).astype(int)
        pts = [pts[i] for i in idx]
    return pts


def parse_featureinfo(text: str) -> list[dict]:
    rows = []
    # Intergraph GeoMedia GML (SNIT): <Layer Name=".."><Attribute Name="X">v</Attribute>...
    for lm in re.finditer(r"<Layer Name=\"([^\"]+)\">(.*?)</Layer>", text, re.S):
        attrs = {k: v for k, v in re.findall(r"<Attribute[^>]*Name=\"([^\"]+)\"[^>]*>([^<]*)</Attribute>", lm.group(2)) if v}
        attrs["_layer"] = lm.group(1)
        rows.append(attrs)
    if rows:
        return rows
    for m in re.finditer(r"<(?:\w+:)?(?:FIELDS|Feature|row)\b([^>]*)/?>", text):
        attrs = dict(re.findall(r'(\w[\w\-\.]*)="([^"]*)"', m.group(1)))
        if attrs:
            rows.append(attrs)
    if not rows:
        kv = dict(re.findall(r"<(\w+)>([^<>]{1,200})</\1>", text))
        if kv:
            rows.append(kv)
    if not rows:
        plain = re.sub(r"<[^>]+>", " ", text)
        plain = re.sub(r"\s+", " ", plain).strip()
        if plain:
            rows.append({"_text": plain[:600]})
    return rows


def step_wms(prop_m, name, base, source, uuid, topic):
    print(f"[5] WMS {name}")
    entry = {"thema": topic, "quelle": source, "url": base}
    info_formats, layers = wms_caps(base, name, source)
    if info_formats is None:
        entry["status"] = S_API_ERR
        return entry, []
    entry["layers"] = [{"name": n, "title": t} for n, t in layers]
    entry["getfeatureinfo_formate"] = info_formats
    pref = [f for f in ("application/vnd.ogc.gml", "text/xml", "application/vnd.esri.wms_featureinfo_xml",
                        "text/plain", "text/html") if f in info_formats] or info_formats[:1]
    pts = sample_points(prop_m)
    gfi = []
    for lname, ltitle in layers:
        layer_vals = []
        for i, pt in enumerate(pts):
            half = 25
            bb = (pt.x - half, pt.y - half, pt.x + half, pt.y + half)
            params = {"service": "WMS", "version": "1.3.0", "request": "GetFeatureInfo",
                      "layers": lname, "query_layers": lname, "styles": "", "crs": "EPSG:3763",
                      "bbox": ",".join(f"{v:.2f}" for v in bb), "width": 101, "height": 101,
                      "i": 50, "j": 50, "info_format": pref[0] if pref else "text/xml", "feature_count": 10}
            r = fetch(base, params=params, source=source, layer=f"GFI {lname}", timeout=60)
            if r is None:
                layer_vals.append({"punkt": i, "status": S_API_ERR})
                continue
            fn = RAW / "wms" / f"{name}_gfi_{re.sub(r'[^A-Za-z0-9]+', '_', lname)}_{i}.txt"
            fn.write_bytes(r.content)
            ll = gpd.GeoSeries([pt], crs=CRS_M).to_crs(CRS_LL).iloc[0]
            layer_vals.append({"punkt": i, "lat": round(ll.y, 6), "lon": round(ll.x, 6),
                               "werte": parse_featureinfo(r.text), "roh": fn.name})
        gfi.append({"layer": lname, "title": ltitle, "abfragen": layer_vals})
        has_data = any(a.get("werte") for a in layer_vals)
        gfi[-1]["daten_am_grundstueck"] = has_data
        # Legenden aus GetFeatureInfo (LEGENDLINK) sichern
        for a in layer_vals:
            for row in a.get("werte") or []:
                lk = row.get("LEGENDLINK")
                if lk and not gfi[-1].get("legende"):
                    rl = fetch(lk.replace(" ", "%20"), source=source, layer=f"Legende {lname}", expect="image", timeout=90)
                    if rl is not None:
                        out = DOCS / "pdm" / f"legende_{name}_{re.sub(r'[^A-Za-z0-9]+', '_', lname)}{Path(lk).suffix or '.jpg'}"
                        out.parent.mkdir(exist_ok=True)
                        out.write_bytes(rl.content)
                        gfi[-1]["legende"] = str(out.relative_to(ROOT))
        if not has_data and name.startswith("ren"):
            continue  # REN-Blatt deckt Grundstück nicht ab -> kein Kartenauszug
        # Kartenausschnitte als Beleg: Detail (+150 m) und Übersicht (+800 m; Scan 1:25 000)
        for tag, buf, w in (("detail", 150, 900), ("uebersicht", 800, 1400)):
            x0, y0, x1, y1 = prop_m.buffer(buf).bounds
            h = int(w * (y1 - y0) / (x1 - x0))
            rm = fetch(base, params={"service": "WMS", "version": "1.3.0", "request": "GetMap", "layers": lname,
                                     "styles": "", "crs": "EPSG:3763", "bbox": f"{x0:.2f},{y0:.2f},{x1:.2f},{y1:.2f}",
                                     "width": w, "height": h, "format": "image/png", "transparent": "true"},
                       source=source, layer=f"GetMap {lname}", expect="image", timeout=90)
            if rm is not None:
                out = DOCS / "wms_auszuege" / f"{name}_{re.sub(r'[^A-Za-z0-9]+', '_', lname)}_{tag}.png"
                out.parent.mkdir(exist_ok=True)
                out.write_bytes(rm.content)
                gfi[-1][f"getmap_png_{tag}"] = str(out.relative_to(ROOT))
                gfi[-1][f"getmap_bbox_epsg3763_{tag}"] = [x0, y0, x1, y1]
        if gfi[-1].get("getmap_png_uebersicht"):
            gfi[-1]["getmap_png"] = gfi[-1]["getmap_png_uebersicht"]
            gfi[-1]["getmap_bbox_epsg3763"] = gfi[-1]["getmap_bbox_epsg3763_uebersicht"]
    entry["getfeatureinfo"] = gfi
    entry["status"] = S_UNVERIFIED
    entry["hinweis"] = ("SNIT-WMS publiziert die Plankarten überwiegend als georeferenzierte Raster; "
                        "GetFeatureInfo liefert ggf. nur Pixel-/Blattinformationen. Auswertung der PNG-Auszüge "
                        "gegen die Legende im Regulamento erforderlich (visuelle/fachliche Verifikation).")
    add_source(f"wms_{name}", name=f"{topic} - {source}", url=base, **snig_metadata(uuid))
    return entry, gfi


# --------------------------------------------------------------------------------------
# 6) Orthofotos
# --------------------------------------------------------------------------------------
def step_ortho(prop_m):
    print("[6] Orthofotos")
    out = {}
    x = prop_m.buffer(60)
    bb = gpd.GeoSeries([x], crs=CRS_M).to_crs(CRS_LL).total_bounds
    for cid in ("ortos2025-rgb", "ortos-rgb", "ortos2018-rgb"):
        meta = ogc_collection_meta(cid)
        params = {"f": "png", "bbox": ",".join(f"{v:.6f}" for v in bb), "width": 1000,
                  "height": int(1000 * (bb[3] - bb[1]) / (bb[2] - bb[0]) / np.cos(np.radians(40.05)))}
        r = fetch(f"{OGC}/collections/{cid}/map", params=params, source="DGT OGC API Maps",
                  layer=cid, expect="image", timeout=120)
        rec = {"collection": cid, "title": (meta or {}).get("title"),
               "temporal": ((meta or {}).get("extent") or {}).get("temporal")}
        if r is not None:
            fn = PROC / f"ortho_{cid}.png"
            fn.write_bytes(r.content)
            rec.update(status="ok", file=str(fn.relative_to(ROOT)), bbox_wgs84=[float(v) for v in bb],
                       url=r.url)
            add_source(f"ortho_{cid}", name=rec["title"], url=r.url, **snig_metadata((meta or {}).get("_snig_uuid")))
        else:
            rec["status"] = S_API_ERR
        out[cid] = rec
    return out


# --------------------------------------------------------------------------------------
# 7) Höhenmodell / Hangneigung (Copernicus GLO-30, frei)
# --------------------------------------------------------------------------------------
def step_dem(prop_m):
    print("[7] Höhenmodell Copernicus GLO-30")
    import rasterio
    from rasterio.features import geometry_mask
    from rasterio.warp import Resampling, reproject
    from rasterio.windows import from_bounds

    tif = CACHE / "copernicus_glo30_N40_W008.tif"
    if not tif.exists():
        r = fetch(DEM_URL, source="Copernicus DEM (AWS Open Data)", layer="GLO-30", timeout=600)
        if r is None:
            return {"status": S_API_ERR}
        tif.write_bytes(r.content)
    env_ll = gpd.GeoSeries([prop_m.buffer(400)], crs=CRS_M).to_crs(CRS_LL).total_bounds
    with rasterio.open(tif) as src:
        win = from_bounds(*env_ll, transform=src.transform)
        arr = src.read(1, window=win).astype("float64")
        tr = src.window_transform(win)
        src_crs = src.crs
    # Ausschnitt roh speichern
    prof = {"driver": "GTiff", "height": arr.shape[0], "width": arr.shape[1], "count": 1,
            "dtype": "float32", "crs": src_crs, "transform": tr}
    with rasterio.open(RAW / "dem_copernicus_glo30_clip.tif", "w", **prof) as dst:
        dst.write(arr.astype("float32"), 1)
    # nach EPSG:3763, 10 m Raster (bilinear)
    x0, y0, x1, y1 = prop_m.buffer(300).bounds
    res = 10.0
    W, H = int((x1 - x0) / res), int((y1 - y0) / res)
    dst_tr = rasterio.transform.from_origin(x0, y1, res, res)
    out = np.full((H, W), np.nan)
    reproject(arr, out, src_transform=tr, src_crs=src_crs, dst_transform=dst_tr, dst_crs=CRS_M,
              resampling=Resampling.bilinear, dst_nodata=np.nan)
    gy, gx = np.gradient(out, res, res)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    aspect = (np.degrees(np.arctan2(-gx, gy)) + 360) % 360  # 0 = Nord (Gefälle Richtung)
    mask = geometry_mask([mapping(prop_m)], out_shape=out.shape, transform=dst_tr, invert=True, all_touched=True)
    z, s, a = out[mask], slope[mask], aspect[mask]
    ok = ~np.isnan(z)
    z, s, a = z[ok], s[ok], aspect[mask][ok]
    if not len(z):
        return {"status": S_NO_DATA}
    dirs = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"]
    # Hangrichtung: Richtung des Gefälles = Gegenrichtung des Gradienten
    downhill = (a + 180) % 360
    dom = pd.Series([dirs[int(((d + 22.5) % 360) // 45)] for d in downhill]).value_counts(normalize=True)
    prof2 = {"driver": "GTiff", "height": H, "width": W, "count": 2, "dtype": "float32",
             "crs": CRS_M, "transform": dst_tr}
    with rasterio.open(PROC / "dem_slope_epsg3763_10m.tif", "w", **prof2) as dst:
        dst.write(out.astype("float32"), 1)
        dst.write(slope.astype("float32"), 2)
    add_source("dem", name="Copernicus DEM GLO-30 (DSM)", url=DEM_URL,
               license="Copernicus DEM - Lizenz für GLO-30 frei (ESA/Airbus, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA)",
               note="Oberflächenmodell (DSM, inkl. Vegetation/Gebäude), ~30 m; für Feinplanung DGT-LiDAR/Vermessung nötig")
    return {"status": "ok", "quelle": "Copernicus GLO-30 DSM, bilinear auf 10 m EPSG:3763 resampelt",
            "aufloesung_hinweis": "Native ~30 m: das Grundstück umfasst nur ~10 native Pixel - nur Indikation",
            "hoehe_min_m": round(float(z.min()), 1), "hoehe_max_m": round(float(z.max()), 1),
            "hoehe_mittel_m": round(float(z.mean()), 1),
            "neigung_mittel_grad": round(float(s.mean()), 1), "neigung_max_grad": round(float(s.max()), 1),
            "neigung_p90_grad": round(float(np.percentile(s, 90)), 1),
            "neigung_mittel_prozent": round(float(np.tan(np.radians(s.mean())) * 100), 1),
            "exposition_anteile": {k: round(float(v), 3) for k, v in dom.items()},
            "n_rasterzellen_10m": int(len(z))}


# --------------------------------------------------------------------------------------
# 8) OSM (Overpass) - Gebäude, Wege, Stromleitungen (optional)
# --------------------------------------------------------------------------------------
def step_osm(prop_m):
    print("[8] OpenStreetMap (Overpass)")
    s, w, n, e = (lambda b: (b[1], b[0], b[3], b[2]))(bbox_ll_of(prop_m, 1000))
    q = (f"[out:json][timeout:90];(way[highway]({s},{w},{n},{e});way[building]({s},{w},{n},{e});"
         f"way[power]({s},{w},{n},{e});node[power]({s},{w},{n},{e}););out geom;")
    r = fetch("https://overpass-api.de/api/interpreter", params={"data": q}, source="OSM Overpass",
              layer="highway/building/power", timeout=120, expect="json")
    if r is None:
        return {"osm": {"thema": "OSM Wege/Gebäude/Strom (nicht amtlich)", "status": S_API_ERR,
                        "hinweis": "Overpass nicht erreichbar - keine Aussage"}}, {}
    (RAW / "osm_overpass.json").write_bytes(r.content)
    feats = []
    for el in r.json().get("elements", []):
        tags = el.get("tags", {})
        if el["type"] == "node":
            geom = {"type": "Point", "coordinates": [el["lon"], el["lat"]]}
        else:
            coords = [[p["lon"], p["lat"]] for p in el.get("geometry", [])]
            if len(coords) < 2:
                continue
            closed = coords[0] == coords[-1] and len(coords) >= 4 and "highway" not in tags
            geom = {"type": "Polygon", "coordinates": [coords]} if closed else {"type": "LineString", "coordinates": coords}
        feats.append({"type": "Feature", "geometry": geom, "properties": {"osm_id": f"{el['type']}/{el['id']}", **tags}})
    g = to_gdf(feats)
    out, gd = {}, {}
    for key in ("highway", "building", "power"):
        sub = g[g[key].notna()] if key in g.columns else g.iloc[0:0]
        ana, _ = analyse_layer(sub, prop_m, [key], f"osm_{key}")
        ana["status"] = S_OVERLAP if ana["klassen_im_grundstueck"] else (S_NO_OVERLAP if len(sub) else S_UNVERIFIED)
        out[f"osm_{key}"] = ana
        if len(sub):
            gd[f"osm_{key}"] = sub
    add_source("osm", name="OpenStreetMap via Overpass API", url="https://overpass-api.de/api/interpreter",
               license="ODbL 1.0 (© OpenStreetMap-Mitwirkende)", note="nicht amtlich")
    return out, gd


# --------------------------------------------------------------------------------------
# 9) Zufahrt: Nachbarparzellen + Straßen
# --------------------------------------------------------------------------------------
def step_neighbours(prop_m):
    print("[9] Nachbarparzellen (Kataster, 150 m)")
    g, info = ogc_items("cadastro", bbox_ll_of(prop_m, 150), "cadastro")
    if info["status"] == S_API_ERR:
        return {"status": S_API_ERR}, g
    gm = g.to_crs(CRS_M)
    g["distanz_m"] = gm.distance(prop_m).round(2)
    g["grenzlaenge_m"] = [round(geom.boundary.intersection(prop_m.buffer(0.5)).length, 1) for geom in gm.geometry]
    nb = g[(g["distanz_m"] <= 1.0) & (g["nationalcadastralreference"] != PROPERTY["nic"])]
    rows = nb[["nationalcadastralreference", "areavalue", "distanz_m", "grenzlaenge_m"]].sort_values("grenzlaenge_m", ascending=False)
    return {"status": info["status"] if info["status"] != "ok" else "ok",
            "n_parzellen_im_suchraum": int(len(g)),
            "angrenzende_parzellen": rows.to_dict("records"),
            "hinweis": "Lücken zwischen Parzellen entlang der Nordgrenze entsprechen i.d.R. öffentlichen Wegen (nicht katastriert) - nicht verifiziert"}, g


# --------------------------------------------------------------------------------------
# 10) Dokumente (PDM, Diplome)
# --------------------------------------------------------------------------------------
def safe_name(url: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", requests.utils.unquote(url.rsplit("/", 1)[-1]))[:90]
    return base if base.lower().endswith(".pdf") else base + ".pdf"


def step_documents(srup_links: set[str]):
    print("[10] Amtliche Dokumente")
    docs = []
    r = fetch(CM_PDM_PAGE, source="CM Idanha-a-Nova", layer="pdm.aspx", timeout=60)
    links = []
    if r is not None:
        (RAW / "cm_idanhanova_pdm_page.html").write_bytes(r.content)
        for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', r.text, re.S):
            href = m.group(1).replace("&amp;", "&")
            label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(2))).strip()
            if href.lower().endswith(".pdf") and re.search(r"(PDM|Aviso|Relat|Delibera|dre\.pt)", href + label, re.I):
                links.append((urljoin(CM_PDM_PAGE, href), label, "Câmara Municipal de Idanha-a-Nova - Seite PDM"))
            if "AcessoSimples" in href or "snit" in href.lower():
                docs.append({"titel": label or "SNIT Plantas", "url": href, "status": "link_only",
                             "hinweis": "Plantas (SNIT) - interaktiver Link, nicht automatisiert geladen"})
    for u in sorted(srup_links):
        links.append((u, "Diploma der Servitut/Restriktion (aus SRUP-Attribut serv_hiperligacao)", "DGT SNIT"))
    seen = set()
    for url, label, origin in links:
        url = url.replace(" ", "%20")
        if url in seen:
            continue
        seen.add(url)
        sub = "pdm" if "cm-idanhanova" in url or "2s/" in url else "srup_diplomas"
        (DOCS / sub).mkdir(exist_ok=True)
        rr = fetch(url, source=origin, layer="document", expect="pdf", timeout=180)
        rec = {"titel": label, "url": url, "herkunft": origin}
        if rr is None:
            rec["status"] = S_API_ERR
        else:
            fn = DOCS / sub / safe_name(url)
            fn.write_bytes(rr.content)
            rec.update(status="ok", datei=str(fn.relative_to(ROOT)), bytes=len(rr.content),
                       sha256=hashlib.sha256(rr.content).hexdigest())
        docs.append(rec)
    add_source("cm_pdm", name="Câmara Municipal de Idanha-a-Nova - PDM-Dokumente", url=CM_PDM_PAGE,
               note="Regulamento/Alterações als PDF; Plantas über SNIT")
    return docs


# --------------------------------------------------------------------------------------
# 11) Karte
# --------------------------------------------------------------------------------------
def step_map(prop_ll, layer_gdfs, ortho, wms_entries, neighbours):
    print("[11] Interaktive Karte")
    import folium
    c = prop_ll.to_crs(CRS_M).geometry.iloc[0].centroid
    c = gpd.GeoSeries([c], crs=CRS_M).to_crs(CRS_LL).iloc[0]
    m = folium.Map(location=[c.y, c.x], zoom_start=17, max_zoom=21, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", max_zoom=21, max_native_zoom=19).add_to(m)
    for cid, rec in ortho.items():
        if rec.get("status") == "ok":
            b = rec["bbox_wgs84"]
            folium.raster_layers.ImageOverlay(str(ROOT / rec["file"]), bounds=[[b[1], b[0]], [b[3], b[2]]],
                                              name=f"Orthofoto DGT {cid}", show=(cid == "ortos-rgb"),
                                              opacity=1.0).add_to(m)
    for e in wms_entries:
        for lyr in e.get("getfeatureinfo", []):
            if lyr.get("getmap_png"):
                x0, y0, x1, y1 = lyr["getmap_bbox_epsg3763"]
                bb = gpd.GeoSeries([box(x0, y0, x1, y1)], crs=CRS_M).to_crs(CRS_LL).total_bounds
                folium.raster_layers.ImageOverlay(str(ROOT / lyr["getmap_png"]), bounds=[[bb[1], bb[0]], [bb[3], bb[2]]],
                                                  name=f"WMS: {lyr['title']}", show=False, opacity=0.75).add_to(m)
    palette = ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#a65628", "#f781bf", "#999999",
               "#66c2a5", "#fc8d62", "#8da0cb", "#e78ac3", "#a6d854", "#ffd92f", "#e5c494", "#b3b3b3"]
    if neighbours is not None and len(neighbours):
        nb = neighbours[neighbours["nationalcadastralreference"] != PROPERTY["nic"]][["nationalcadastralreference", "areavalue", "geometry"]]
        folium.GeoJson(nb.to_json(), name="Kataster Nachbarparzellen", show=True,
                       style_function=lambda f: {"color": "#ffffff", "weight": 1, "fillOpacity": 0},
                       tooltip=folium.GeoJsonTooltip(["nationalcadastralreference", "areavalue"])).add_to(m)
    for i, (name, g) in enumerate(sorted(layer_gdfs.items())):
        if name in ("cadastro",):
            continue
        col = palette[i % len(palette)]
        gg = g.copy()
        keep = [c for c in gg.columns if c != "geometry" and not c.startswith("_")][:8]
        for k in keep:
            gg[k] = gg[k].astype(str)
        folium.GeoJson(gg[keep + ["geometry"]].to_json(default=str), name=f"{name} ({len(gg)})", show=False,
                       style_function=lambda f, col=col: {"color": col, "weight": 2, "fillOpacity": 0.25},
                       tooltip=folium.GeoJsonTooltip(keep[:6]) if keep else None).add_to(m)
    folium.GeoJson(prop_ll[["nationalcadastralreference", "areavalue", "geometry"]].to_json(default=str),
                   name="Grundstück AAA001303314", style_function=lambda f: {"color": "#ffff00", "weight": 3, "fillOpacity": 0.05},
                   tooltip=folium.GeoJsonTooltip(["nationalcadastralreference", "areavalue"])).add_to(m)
    folium.Marker([PROPERTY["gps_wgs84"][0], PROPERTY["gps_wgs84"][1]], tooltip="GPS-Vorgabe").add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(str(ROOT / "property_map.html"))


# --------------------------------------------------------------------------------------
# 12) Markdown-Zusammenfassung
# --------------------------------------------------------------------------------------
STATUS_DE = {S_OVERLAP: "Überschneidung", S_NO_OVERLAP: "keine räumliche Überschneidung",
             S_NO_DATA: "keine Daten verfügbar", S_API_ERR: "API-Fehler", S_INCOMPLETE: "unvollständige Daten",
             S_UNVERIFIED: "nicht verifiziert", "ok": "ok"}


def fmt_classes(e, maxn=6):
    ks = e.get("klassen_im_grundstueck") or []
    parts = []
    for k in ks[:maxn]:
        if "flaeche_m2" in k:
            parts.append(f"{k['klasse']}: {k['flaeche_m2']:.0f} m² ({k['anteil_prozent']:.1f} %)")
        elif "laenge_im_grundstueck_m" in k:
            parts.append(f"{k['klasse']}: {k['laenge_im_grundstueck_m']:.0f} m Länge")
        else:
            parts.append(f"{k['klasse']}: {k.get('n_im_grundstueck', '')} Objekt(e)")
    if not parts and e.get("umgebung"):
        n = e["umgebung"][0]
        parts.append(f"nächstes Objekt: {n['klasse']} in {n['min_distanz_m']:.0f} m")
    return "; ".join(parts) or e.get("hinweis", "")


def write_markdown(summary):
    v = summary["grundstueck"]["validierung"]
    L = []
    L.append("# Grundstück Monsanto – Geodaten-Zusammenfassung\n")
    L.append(f"Abruf: {NOW} (UTC) · NIC **{PROPERTY['nic']}** · INSPIRE-ID `{PROPERTY['inspire_id']}`\n")
    L.append("> Automatisch aus amtlichen Diensten erzeugt. Kein Rechts- oder Baurechtsgutachten. "
             "CRUS ≠ verbindlicher Baurechtsnachweis; maßgeblich sind der gültige PDM (Regulamento, Planta de "
             "Ordenamento, Planta de Condicionantes) und eine Auskunft der Câmara Municipal (z. B. Pedido de "
             "Informação Prévia, PIP).\n")
    L.append("## Kernbefunde (automatisch, nur Überschneidungen mit dem Katasterpolygon)\n")
    for section in ("dgt_ogc_layer", "externe_wfs"):
        for name, e in (summary.get(section) or {}).items():
            if isinstance(e, dict) and e.get("status") == S_OVERLAP:
                L.append(f"- **{e.get('thema', name)}** (`{name}`): {fmt_classes(e)}")
    errs = [f"`{n}`" for sec in ("dgt_ogc_layer", "externe_wfs", "osm") for n, e in (summary.get(sec) or {}).items()
            if isinstance(e, dict) and e.get("status") in (S_API_ERR, S_INCOMPLETE)]
    if errs:
        L.append(f"- Ohne Aussage wegen API-Fehler/Unvollständigkeit: {', '.join(errs)}")
    L.append("")
    L.append("## 1. Grundstück und Validierung\n")
    L.append("| Prüfung | Ergebnis |\n|---|---|")
    rows = [
        ("NIC per API gefunden", f"{v['nic_treffer']} Treffer, NIC stimmt: {v['nic_stimmt']}"),
        ("INSPIRE-ID stimmt", v["inspire_id_stimmt"]),
        ("DICOFRE (administrativeunit)", f"{v['dicofre_api']} (stimmt: {v['dicofre_stimmt']})"),
        ("Amtliche Fläche (areavalue)", f"{v['areavalue_api_m2']} m²"),
        ("Geometriefläche EPSG:3763", f"{v['flaeche_geometrie_epsg3763_m2']} m² (Abw. {v['abweichung_geometrie_vs_amtlich_prozent']} %)"),
        ("Umfang", f"{v['umfang_m']} m"),
        ("Geometrie gültig / Typ", f"{v['geometrie_gueltig']} / {v['geometrietyp']}, {v['anzahl_teilflaechen']} Teilfläche(n)"),
        ("BBox-Abweichung zur Vorgabe", f"{v['bbox_max_abweichung_grad']}°"),
        ("GPS-Vorgabe im Polygon", f"{v['gps_punkt_im_polygon']} (Distanz {v['gps_distanz_zum_polygon_m']} m, zum Schwerpunkt {v['gps_distanz_zum_schwerpunkt_m']} m)"),
        ("Katasterversion seit", v["beginlifespanversion"]),
    ]
    adm = summary.get("verwaltung", {})
    for k in ("freguesias", "municipios"):
        t = (adm.get(k) or {}).get("treffer")
        if t:
            props = t["features"][0]["properties"] if isinstance(t, dict) and t.get("features") else {}
            rows.append((f"CAOP2025 {k}", ", ".join(f"{a}={b}" for a, b in list(props.items())[:6])))
    for a, b in rows:
        L.append(f"| {a} | {b} |")
    L.append("\n## 2. Planungsrecht, Schutzgebiete, Nutzung (Verschneidung mit dem Katasterpolygon)\n")
    L.append("| Ebene | Thema | Status | Ergebnis |\n|---|---|---|---|")
    for section in ("dgt_ogc_layer", "externe_wfs", "osm"):
        for name, e in (summary.get(section) or {}).items():
            if not isinstance(e, dict):
                continue
            L.append(f"| `{name}` | {e.get('thema', '')} | {STATUS_DE.get(e.get('status'), e.get('status'))} | {fmt_classes(e)} |")
    L.append("\n## 3. PDM Idanha-a-Nova (SNIT-WMS)\n")
    for w in summary.get("wms", []):
        L.append(f"**{w.get('thema')}** – Status: {STATUS_DE.get(w.get('status'), w.get('status'))}. {w.get('hinweis', '')}\n")
        for lyr in w.get("getfeatureinfo", []):
            vals = set()
            for a in lyr["abfragen"]:
                for row in a.get("werte") or []:
                    vals.add("; ".join(f"{k}={v}" for k, v in list(row.items())[:6]))
            png = f" · Auszug: `{lyr['getmap_png']}`" if lyr.get("getmap_png") else ""
            L.append(f"- {lyr['title']}: {len(lyr['abfragen'])} Probepunkte{png}")
            for x in sorted(vals)[:5]:
                L.append(f"    - GetFeatureInfo: `{x[:220]}`")
    L.append("\n## 4. Gelände (Copernicus GLO-30)\n")
    d = summary.get("gelaende", {})
    if d.get("status") == "ok":
        L.append(f"Höhe {d['hoehe_min_m']}–{d['hoehe_max_m']} m (Ø {d['hoehe_mittel_m']} m); Neigung Ø {d['neigung_mittel_grad']}° "
                 f"({d['neigung_mittel_prozent']} %), P90 {d['neigung_p90_grad']}°, max {d['neigung_max_grad']}°. "
                 f"Exposition: {', '.join(f'{k} {v*100:.0f} %' for k, v in d['exposition_anteile'].items())}. "
                 f"_{d['aufloesung_hinweis']}_\n")
    else:
        L.append(f"Status: {STATUS_DE.get(d.get('status'), d.get('status'))}\n")
    L.append("## 5. Zufahrt / Nachbarparzellen\n")
    nb = summary.get("nachbarparzellen", {})
    for r in nb.get("angrenzende_parzellen", [])[:12]:
        L.append(f"- {r['nationalcadastralreference']}: {r['areavalue']} m², gemeinsame Grenze ≈ {r['grenzlaenge_m']} m")
    if nb.get("hinweis"):
        L.append(f"\n_{nb['hinweis']}_\n")
    L.append("\n## 6. Dokumente\n")
    for doc in summary.get("dokumente", []):
        L.append(f"- [{STATUS_DE.get(doc.get('status'), doc.get('status'))}] {doc.get('titel', '')[:100]} – {doc.get('datei', doc.get('url'))}")
    L.append("\n## 7. Fehler, Lücken, offene Punkte\n")
    L.append(f"{len(ERRORS)} protokollierte Fehler/Hinweise, siehe `errors.json`.\n")
    for e in ERRORS[:40]:
        L.append(f"- {e['kind']} · {e['source']} / {e['layer']} · HTTP {e['http_status']} · {e['message'][:140]}")
    L.append("\n### Methodik\n")
    L.append("- Polygon per `nationalcadastralreference` aus `cadastro` (DGT OGC API), Verschneidung in EPSG:3763.\n"
             "- Pro Ebene werden Polygone derselben Klasse vor der Flächenberechnung vereinigt (keine Doppelzählung innerhalb einer Klasse); "
             "zusätzlich wird die Vereinigungsfläche aller Klassen einer Ebene ausgewiesen.\n"
             "- Statuswerte: *Überschneidung*, *keine räumliche Überschneidung* (Dienst ok, Daten im Gebiet vorhanden), "
             "*keine Daten verfügbar* (Collection im Concelho leer/fehlend – Datenlücke möglich), *API-Fehler* (keine Aussage), "
             "*unvollständige Daten*, *nicht verifiziert* (z. B. Raster-WMS).\n"
             "- Aus API-Fehlern oder fehlenden Daten wird **nie** auf das Fehlen einer Auflage geschlossen.\n")
    (ROOT / "property_summary.md").write_text("\n".join(L), encoding="utf-8")


# --------------------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------------------
def main():
    t0 = time.time()
    r = fetch(f"{OGC}/collections", params={"f": "json"}, source="DGT OGC API", layer="catalog", expect="json")
    if r is None:
        sys.exit("API-Katalog nicht erreichbar")
    (RAW / "collections.json").write_bytes(r.content)
    available = {c["id"]: c.get("title") for c in r.json()["collections"]}
    print(f"[0] {len(available)} Collections im Katalog")

    prop_ll, prop_m, prop_attr, validation = step_property()
    adm = step_admin(prop_m)
    mun = adm.pop("municipios_geometry", None)
    adm.pop("freguesias_geometry", None)
    concelho_bbox = tuple(mun.total_bounds) if mun is not None and len(mun) else bbox_ll_of(prop_m, 20000)

    ogc_res, inter1, gdf1 = step_ogc_layers(prop_m, concelho_bbox, available)
    ext_res, inter2, gdf2 = step_ext_wfs(prop_m)
    wms_pdm, _ = step_wms(prop_m, "pdm_idanha", PDM_WMS, "DGT SNIT", PDM_UUID, "PDM Idanha-a-Nova (Ordenamento/Condicionantes)")
    wms_ren, _ = step_wms(prop_m, "ren_idanha", REN_WMS, "DGT SNIT", REN_UUID, "Carta da REN Idanha-a-Nova")
    ortho = step_ortho(prop_m)
    try:
        dem = step_dem(prop_m)
    except Exception as e:  # noqa: BLE001
        log_error("Copernicus DEM", "GLO-30", DEM_URL, None, f"{type(e).__name__}: {e}")
        dem = {"status": S_API_ERR}
    osm, gdf3 = step_osm(prop_m)
    nb, nb_gdf = step_neighbours(prop_m)

    srup_links = set()
    for name, g in {**gdf1, **gdf2}.items():
        if "serv_hiperligacao" in g.columns:
            hit = g[g.to_crs(CRS_M).intersects(prop_m)]
            srup_links |= {u for u in hit["serv_hiperligacao"].dropna() if u.startswith("http")}
        for col in ("LegFounDoc", "Dip_Clas", "Dip_ZEP"):  # Classificação-Diplome (Património)
            if col in g.columns:
                hit = g[g.to_crs(CRS_M).intersects(prop_m)]
                for v in hit[col].dropna().astype(str):
                    srup_links |= set(re.findall(r"https?://[^\s\"\\<>]+\.pdf", v))
    docs = step_documents(srup_links)

    # Ergebnisdateien Geodaten
    inters = inter1 + inter2
    ig = gpd.GeoDataFrame(inters, geometry="geometry", crs=CRS_M) if inters else gpd.GeoDataFrame(
        {"layer": [], "klasse": []}, geometry=[], crs=CRS_M)
    ig.to_crs(CRS_LL).to_file(PROC / "intersections.geojson", driver="GeoJSON")
    gpkg = PROC / "property.gpkg"
    gpkg.unlink(missing_ok=True)
    prop_ll.to_crs(CRS_M).to_file(gpkg, layer="property", driver="GPKG")
    if len(ig):
        ig.to_file(gpkg, layer="intersections", driver="GPKG")
    for name, g in {**gdf1, **gdf2, **gdf3, "cadastro_umgebung": nb_gdf}.items():
        if g is None or not len(g):
            continue
        gg = g.copy()
        for c in gg.columns:
            if c != "geometry" and gg[c].dtype == object:
                gg[c] = gg[c].map(lambda x: json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list)) else x)
        try:
            gg.to_crs(CRS_M).to_file(gpkg, layer=name, driver="GPKG")
        except Exception as e:  # noqa: BLE001
            log_error("GPKG", name, str(gpkg), None, f"{type(e).__name__}: {e}", kind="lokaler_fehler")

    all_layers = {**gdf1, **gdf2, **gdf3}
    step_map(prop_ll, all_layers, ortho, [wms_pdm, wms_ren], nb_gdf)

    summary = {
        "abruf_utc": NOW,
        "vorgabe": PROPERTY,
        "grundstueck": {"attribute_api": prop_attr, "validierung": validation,
                        "geometrie_datei": "processed/property.geojson"},
        "verwaltung": adm,
        "dgt_ogc_layer": ogc_res,
        "externe_wfs": ext_res,
        "wms": [wms_pdm, wms_ren],
        "orthofotos": ortho,
        "gelaende": dem,
        "osm": osm,
        "nachbarparzellen": nb,
        "dokumente": docs,
        "nicht_automatisiert": {
            "BUPI mapapublico": "Kein dokumentierter öffentlicher API-Endpunkt; Web-Viewer. Für nicht-katastrierte Gebiete relevant – hier liegt ein Cadastro Predial vor.",
            "SNIC (snic.dgterritorio.gov.pt)": "Zugriff mit HTTP 403 verweigert (siehe errors.json, falls erneut geprüft).",
            "Finanças / Caderneta Predial, Conservatória (Certidão Permanente)": "Nicht öffentlich/kostenpflichtig - bewusst nicht abgerufen.",
            "Stromnetz E-REDES (Mittel-/Niederspannung)": "Kein offener amtlicher Geodienst für die Verteilnetz-Trassen gefunden; SRUP enthält nur Transportnetz.",
        },
        "statuslegende": STATUS_DE,
        "fehleranzahl": len(ERRORS),
        "laufzeit_s": None,
    }
    # Zusatzprüfung: SNIC/BUPI Erreichbarkeit dokumentieren
    for key, url in (("SNIC", "https://snic.dgterritorio.gov.pt/"), ("BUPI", "https://mapapublico.bupi.gov.pt/")):
        rr = fetch(url, source=key, layer="root", timeout=30)
        summary["nicht_automatisiert"][f"{key}_http_check"] = "erreichbar" if rr is not None else "nicht erreichbar (siehe errors.json)"

    summary["laufzeit_s"] = round(time.time() - t0, 1)
    summary["fehleranzahl"] = len(ERRORS)
    wjson(ROOT / "property_summary.json", summary)
    wjson(ROOT / "sources.json", SOURCES)
    wjson(ROOT / "errors.json", ERRORS)
    write_markdown(summary)

    # ZIP (ohne Cache)
    zpath = ROOT.parent / "monsanto_property.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob("*")):
            if (p.is_file() and CACHE not in p.parents and "__pycache__" not in p.parts
                    and p.suffix != ".zip"):
                z.write(p, Path(ROOT.name) / p.relative_to(ROOT))
    print(f"\nFertig in {summary['laufzeit_s']} s · {len(ERRORS)} Fehler/Hinweise · {zpath}")


if __name__ == "__main__":
    main()
