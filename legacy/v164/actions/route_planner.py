"""Route planning with optional Google Routes API details.

Uses Google Maps URLs for the map itself and, when GOOGLE_MAPS_API_KEY is
configured, calls the Routes API only on demand to obtain distance, duration,
traffic-aware duration and step-by-step instructions. No routing service is
initialized at startup.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus
import json
import os
import webbrowser

try:
    import requests
except Exception:  # optional until route planning is used
    requests = None

_MODES = {
    "car": "driving", "carro": "driving", "dirigir": "driving", "drive": "driving",
    "walk": "walking", "walking": "walking", "a_pe": "walking", "a pé": "walking",
    "bicicleta": "bicycling", "bike": "bicycling", "bicycling": "bicycling",
    "transit": "transit", "transporte_publico": "transit", "ônibus": "transit", "onibus": "transit",
}


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").split())[:limit]


def _mode(value: Any) -> str:
    raw = _clean(value, 40).lower()
    return _MODES.get(raw, "driving")


def _maps_url(origin: str, destination: str, travelmode: str, waypoints: list[str] | None = None) -> str:
    parts = ["https://www.google.com/maps/dir/?api=1"]
    if origin:
        parts.append(f"&origin={quote_plus(origin)}")
    parts.append(f"&destination={quote_plus(destination)}")
    parts.append(f"&travelmode={quote_plus(travelmode)}")
    clean_points = [p for p in (waypoints or []) if str(p).strip()][:9]
    if clean_points:
        parts.append(f"&waypoints={quote_plus('|'.join(clean_points))}")
    return "".join(parts)


def _to_seconds(value: str) -> float:
    try:
        return float(str(value).rstrip("s"))
    except Exception:
        return 0.0


def _format_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    hours, rem = divmod(seconds, 3600)
    minutes, _ = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes:02d}min"
    return f"{minutes} min"


def _format_distance(meters: int) -> str:
    km = max(0.0, float(meters)) / 1000.0
    if km >= 100:
        return f"{km:.0f} km"
    return f"{km:.1f} km"


def _compute_google_route(origin: str, destination: str, travelmode: str, waypoints: list[str]) -> dict[str, Any] | None:
    """Compute route details only when a Google Routes API key exists."""
    api_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key or requests is None or not origin:
        return None

    mode_map = {"driving": "DRIVE", "walking": "WALK", "bicycling": "BICYCLE", "transit": "TRANSIT"}
    travel_mode = mode_map.get(travelmode, "DRIVE")
    body: dict[str, Any] = {
        "origin": {"address": origin},
        "destination": {"address": destination},
        "travelMode": travel_mode,
        "languageCode": "pt-BR",
    }
    if waypoints:
        body["intermediates"] = [{"address": p} for p in waypoints[:25]]

    if travel_mode == "DRIVE":
        body["routingPreference"] = "TRAFFIC_AWARE"

    field_mask = ",".join([
        "routes.distanceMeters", "routes.duration", "routes.staticDuration",
        "routes.localizedValues", "routes.legs.distanceMeters", "routes.legs.duration",
        "routes.legs.staticDuration", "routes.legs.localizedValues",
        "routes.legs.steps.distanceMeters", "routes.legs.steps.staticDuration",
        "routes.legs.steps.navigationInstruction", "routes.legs.steps.localizedValues",
        "routes.legs.steps.travelMode", "routes.polyline.encodedPolyline",
    ])
    url = "https://routes.googleapis.com/directions/v2:computeRoutes"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": field_mask,
    }

    try:
        response = requests.post(url, headers=headers, json=body, timeout=12)
        response.raise_for_status()
        payload = response.json()
        routes = payload.get("routes") or []
        if not routes:
            return None
        route = routes[0]
        distance = int(route.get("distanceMeters") or 0)
        duration = _to_seconds(route.get("duration", "0s"))
        static_duration = _to_seconds(route.get("staticDuration", "0s"))
        traffic_delay = max(0.0, duration - static_duration)

        steps: list[dict[str, Any]] = []
        for leg in route.get("legs") or []:
            for step in leg.get("steps") or []:
                nav = step.get("navigationInstruction") or {}
                instr = _clean(nav.get("instructions"), 320)
                if not instr:
                    continue
                steps.append({
                    "instruction": instr,
                    "distance_m": int(step.get("distanceMeters") or 0),
                    "distance": _format_distance(int(step.get("distanceMeters") or 0)),
                    "mode": step.get("travelMode") or travel_mode,
                })

        return {
            "distance_m": distance,
            "distance": _format_distance(distance),
            "duration_s": duration,
            "duration": _format_duration(duration),
            "static_duration_s": static_duration,
            "static_duration": _format_duration(static_duration),
            "traffic_delay_s": traffic_delay,
            "traffic_delay": _format_duration(traffic_delay) if traffic_delay > 0 else "Sem atraso estimado",
            "traffic": bool(traffic_delay > 60),
            "steps": steps[:80],
            "polyline": ((route.get("polyline") or {}).get("encodedPolyline") or ""),
            "source": "Google Routes API",
        }
    except Exception as exc:
        return {"error": f"Não foi possível obter detalhes da rota: {exc.__class__.__name__}"}


def _route_report(title: str, origin: str, destination: str, travelmode: str, url: str, details: dict[str, Any] | None) -> str:
    data = {
        "origin": origin or "localização atual",
        "destination": destination,
        "travelmode": travelmode,
        "maps_url": url,
        "details": details or {},
    }
    return json.dumps(data, ensure_ascii=False)


def route_planner(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    origin = _clean(args.get("origin"), 500)
    destination = _clean(args.get("destination") or args.get("to") or args.get("place"), 500)
    if not destination:
        return {"ok": False, "message": "Informe o destino para montar o trajeto."}

    travelmode = _mode(args.get("travelmode") or args.get("mode") or "driving")
    waypoints = [str(x).strip() for x in (args.get("waypoints") or []) if str(x).strip()]
    url = _maps_url(origin, destination, travelmode, waypoints)
    details = _compute_google_route(origin, destination, travelmode, waypoints)
    if details and details.get("error"):
        details = None

    title = f"TRAJETO — {destination[:32]}"
    payload = _route_report(title, origin, destination, travelmode, url, details)

    shown = False
    if player is not None and hasattr(player, "show_route_map"):
        try:
            player.show_route_map(title, url, payload)
            shown = True
        except Exception:
            shown = False

    if bool(args.get("open_browser", False)) or not shown:
        try:
            webbrowser.open(url, new=2)
        except Exception:
            pass

    message = "Mapa do trajeto preparado."
    if details:
        message += f" Distância: {details['distance']}. Tempo: {details['duration']}."
        if travelmode == "driving":
            message += f" Trânsito: {details['traffic_delay']}."
    else:
        message += " Para tempo, distância, trânsito e instruções dentro da HUD, configure GOOGLE_MAPS_API_KEY."

    return {
        "ok": True,
        "origin": origin or None,
        "destination": destination,
        "travelmode": travelmode,
        "waypoints": waypoints,
        "maps_url": url,
        "map_shown": shown,
        "route_details": details,
        "message": message,
    }


__all__ = ["route_planner"]
