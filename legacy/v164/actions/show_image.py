"""Mostra uma imagem pedida por voz e apaga o arquivo temporário depois.

A busca usa o Wikimedia Commons (sem chave). O arquivo fica em
%TEMP%/rafael_images e é removido após ``keep_seconds``; arquivos antigos que
ficaram para trás (ex.: Rafael fechado antes do timer) são limpos na próxima chamada.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TEMP_DIR = Path(tempfile.gettempdir()) / "rafael_images"
MAX_BYTES = 15 * 1024 * 1024
_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp"}


def _cleanup_old(max_age_s: float) -> None:
    if not TEMP_DIR.is_dir():
        return
    cutoff = time.time() - max_age_s
    for item in TEMP_DIR.iterdir():
        try:
            if item.is_file() and item.stat().st_mtime < cutoff:
                item.unlink()
        except OSError:
            pass  # ainda aberto no visualizador; tenta de novo na próxima chamada


def _delete_later(path: Path, delay_s: float) -> None:
    def _try_delete(attempts: int = 5) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            if attempts > 1:  # visualizador ainda segura o arquivo
                timer = threading.Timer(60, _try_delete, args=(attempts - 1,))
                timer.daemon = True
                timer.start()

    timer = threading.Timer(delay_s, _try_delete)
    timer.daemon = True
    timer.start()


def _download(url: str) -> bytes:
    host = urllib.parse.urlparse(url).hostname or ""
    if not url.startswith("https://") or not host.endswith("wikimedia.org"):
        raise ValueError("URL de imagem fora do Wikimedia recusada.")
    req = urllib.request.Request(url, headers={"User-Agent": "Rafael/1.0 (show_image)"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Imagem grande demais.")
    return data


def show_image(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    from actions.web_search import _commons_image_search

    params = dict(parameters or {})
    query = str(params.get("query") or params.get("subject") or "").strip()
    if not query:
        return {"ok": False, "error": "Diga o que a imagem deve mostrar."}
    try:
        keep_s = max(10.0, min(3600.0, float(params.get("keep_seconds", 180))))
    except (TypeError, ValueError):
        keep_s = 180.0

    _cleanup_old(max_age_s=3600)
    try:
        results = _commons_image_search(query, max_results=8)
    except Exception as exc:
        return {"ok": False, "error": f"Busca de imagem falhou: {exc}"}

    for item in results:
        ext = _EXT.get(item.get("mime", ""))
        if not ext:
            continue  # pula SVG, PDF, áudio, vídeo
        try:
            data = _download(item.get("thumb_url") or item["url"])
        except Exception:
            continue
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix="img_", suffix=ext, dir=TEMP_DIR)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        path = Path(name)
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]  # visualizador padrão do Windows
        except Exception as exc:
            path.unlink(missing_ok=True)
            return {"ok": False, "error": f"Não consegui abrir a imagem: {exc}"}
        _delete_later(path, keep_s)
        if player:
            try:
                player.write_log(f"[Imagem] {item['title']} (apaga em {int(keep_s)}s)")
            except Exception:
                pass
        return {
            "ok": True,
            "shown": item["title"],
            "source": item.get("page_url", ""),
            "temporary_file": str(path),
            "deleted_after_seconds": int(keep_s),
        }
    return {"ok": False, "error": f"Não encontrei imagem para '{query}'. Tente o termo em inglês."}
