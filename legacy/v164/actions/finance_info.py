"""Read-only market information helpers.

No brokerage credentials, order endpoints, or money-transfer actions are
implemented here. Quotes are snapshots and must be presented with timestamp
and source URL.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import quote

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
ALERTS_PATH = BASE_DIR / "memory" / "finance_alerts.json"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
COINGECKO_PRICE = "https://api.coingecko.com/api/v3/simple/price"


def _load_alerts() -> list[dict]:
    try:
        return json.loads(ALERTS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_alerts(alerts: list[dict]) -> None:
    ALERTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    ALERTS_PATH.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")


def quote_asset(symbol: str, period: str = "1d", interval: str = "5m") -> dict:
    symbol = (symbol or "").strip().upper()
    if not symbol:
        return {"ok": False, "message": "Informe um ticker, por exemplo PETR4.SA, AAPL ou BTC-USD."}
    period = period if period in {"1d", "5d", "1mo", "3mo", "6mo", "1y"} else "1d"
    interval = interval if interval in {"1m", "5m", "15m", "1h", "1d"} else "5m"
    url = YAHOO_CHART.format(quote(symbol, safe=""))
    try:
        response = requests.get(url, params={"range": period, "interval": interval, "includePrePost": "false"}, timeout=15)
        response.raise_for_status()
        result = response.json()["chart"]["result"][0]
        meta = result.get("meta", {})
        timestamps = result.get("timestamp") or []
        quote_data = (result.get("indicators", {}).get("quote") or [{}])[0]
        closes = [x for x in quote_data.get("close", []) if x is not None]
        price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
        previous = meta.get("chartPreviousClose") or (closes[-2] if len(closes) > 1 else None)
        change = ((price - previous) / previous * 100) if price is not None and previous else None
        return {
            "ok": True, "symbol": symbol, "price": price, "previous_close": previous,
            "change_percent": round(change, 3) if change is not None else None,
            "currency": meta.get("currency"), "exchange": meta.get("exchangeName"),
            "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": url,
        }
    except Exception as exc:
        return {"ok": False, "symbol": symbol, "message": f"Não foi possível obter a cotação agora: {exc}", "source": url}


def crypto_price(asset: str, currency: str = "brl") -> dict:
    asset = (asset or "").strip().lower()
    currency = (currency or "brl").strip().lower()
    if not asset:
        return {"ok": False, "message": "Informe o ID da criptomoeda, por exemplo bitcoin ou ethereum."}
    try:
        response = requests.get(COINGECKO_PRICE, params={"ids": asset, "vs_currencies": currency, "include_24hr_change": "true"}, timeout=15)
        response.raise_for_status()
        data = response.json().get(asset)
        if not data:
            return {"ok": False, "message": f"Cripto não encontrada: {asset}"}
        return {"ok": True, "asset": asset, "currency": currency, "data": data,
                "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": COINGECKO_PRICE}
    except Exception as exc:
        return {"ok": False, "message": f"Não foi possível obter o preço da cripto: {exc}", "source": COINGECKO_PRICE}


def add_alert(symbol: str, direction: str, target: float) -> dict:
    symbol = (symbol or "").strip().upper()
    direction = (direction or "above").strip().lower()
    if direction not in {"above", "below"} or not symbol:
        return {"ok": False, "message": "Use um símbolo e direction=above ou below."}
    try:
        target = float(target)
    except (TypeError, ValueError):
        return {"ok": False, "message": "O alvo do alerta precisa ser numérico."}
    alerts = _load_alerts()
    item = {"symbol": symbol, "direction": direction, "target": target, "created_at": int(time.time())}
    alerts.append(item)
    _save_alerts(alerts)
    return {"ok": True, "alert": item, "message": "Alerta salvo localmente; ele não executa ordens."}


def list_alerts() -> dict:
    return {"ok": True, "alerts": _load_alerts()}


def check_alerts() -> dict:
    triggered = []
    for alert in _load_alerts():
        data = quote_asset(alert["symbol"])
        price = data.get("price") if data.get("ok") else None
        if price is None:
            continue
        hit = price >= alert["target"] if alert["direction"] == "above" else price <= alert["target"]
        if hit:
            triggered.append({"alert": alert, "current_price": price, "quote": data})
    return {"ok": True, "triggered": triggered, "checked_at": int(time.time())}
