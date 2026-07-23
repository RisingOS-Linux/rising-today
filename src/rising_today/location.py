"""
Deteccion y persistencia de la ubicacion usada para el clima. Primer
arranque: intenta GeoIP automatico (aproximado a nivel ciudad, sin pedir
nada al usuario). El usuario puede corregirla en cualquier momento
buscando su ciudad (geocodificada via Open-Meteo, gratis, sin API key).
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

LOCATION_PATH = os.path.expanduser("~/.local/share/rising-today/location.json")

# HTTPS (a diferencia de ip-api.com, que solo da HTTPS en el plan pago)
GEOIP_URL = "https://ipapi.co/json/"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Fallback final si GeoIP falla y todavia no hay ubicacion guardada --
# nunca se persiste, para que el proximo arranque reintente GeoIP en vez
# de quedar pegado a Salta para siempre por un fallo transitorio de red.
FALLBACK_LOCATION = {"lat": -24.7859, "lon": -65.4117, "city": "Salta"}


def get_saved_location():
    if not os.path.exists(LOCATION_PATH):
        return None
    try:
        with open(LOCATION_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_location(lat, lon, city):
    os.makedirs(os.path.dirname(LOCATION_PATH), exist_ok=True)
    with open(LOCATION_PATH, "w", encoding="utf-8") as f:
        json.dump({"lat": lat, "lon": lon, "city": city}, f)


def geoip_lookup(timeout=5):
    """
    Ubicacion aproximada (nivel ciudad) a partir de la IP publica, sin
    pedir permisos ni API key. Puede fallar (sin internet, rate limit) --
    en ese caso devuelve None y quien llama debe degradar con gracia.
    """
    try:
        with urllib.request.urlopen(GEOIP_URL, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None

    if payload.get("error"):
        return None

    lat = payload.get("latitude")
    lon = payload.get("longitude")
    if lat is None or lon is None:
        return None

    city = payload.get("city") or payload.get("region") or "?"
    return {"lat": lat, "lon": lon, "city": city}


def geocode_city(name, count=5, timeout=6):
    """
    Busca coincidencias de ciudad via Open-Meteo Geocoding API (gratis,
    sin API key). Devuelve una lista de dicts
    {"name", "admin1", "country", "lat", "lon"}.
    """
    params = {"name": name, "count": str(count), "language": "es", "format": "json"}
    url = GEOCODING_URL + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return []

    results = []
    for item in payload.get("results", []):
        results.append({
            "name": item.get("name", ""),
            "admin1": item.get("admin1", ""),
            "country": item.get("country", ""),
            "lat": item.get("latitude"),
            "lon": item.get("longitude"),
        })
    return results


def get_current_location():
    """
    Ubicacion actual a usar para el clima: la guardada si existe; si no
    (primer arranque), intenta GeoIP y la persiste. Si GeoIP tambien
    falla, devuelve un fallback transitorio (NO se guarda, para
    reintentar GeoIP en el proximo arranque).
    """
    saved = get_saved_location()
    if saved:
        return saved

    geoip = geoip_lookup()
    if geoip:
        save_location(geoip["lat"], geoip["lon"], geoip["city"])
        return geoip

    return dict(FALLBACK_LOCATION)
