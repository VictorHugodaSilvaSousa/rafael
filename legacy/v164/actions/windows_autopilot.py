from __future__ import annotations

import time
from typing import Any


def _require_confirm(params: dict[str, Any]) -> bool:
    return bool(params.get("confirmed", False))


def _inspect_windows() -> list[dict[str, str]]:
    try:
        from pywinauto import Desktop
        return [{"title": str(w.window_text()), "class": str(w.class_name())} for w in Desktop(backend="uia").windows(visible_only=True)[:100] if w.window_text()]
    except Exception as exc:
        return [{"error": str(exc)}]


def _opencv_match(parameters: dict[str, Any]) -> dict[str, Any]:
    try:
        import cv2
        import numpy as np
        import pyautogui
        template_path = str(parameters.get("template", "")).strip()
        if not template_path:
            return {"ok": False, "error": "Informe template."}
        screen = cv2.cvtColor(np.array(pyautogui.screenshot()), cv2.COLOR_RGB2GRAY)
        template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
        if template is None:
            return {"ok": False, "error": "Template não encontrado."}
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(result)
        h, w = template.shape[:2]
        found = float(score) >= float(parameters.get("confidence", 0.88))
        center = [int(loc[0] + w/2), int(loc[1] + h/2)] if found else None
        if found and bool(parameters.get("confirmed", False)):
            pyautogui.click(center[0], center[1])
        return {"ok": True, "found": found, "score": round(float(score), 3), "center": center, "clicked": bool(found and parameters.get("confirmed", False))}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def windows_autopilot(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    params = dict(parameters or {})
    action = str(params.get("action", "inspect")).lower().strip()
    if action == "vision_click":
        if not _require_confirm(params):
            return {"ok": True, "requires_confirmation": True, "action": action}
        return _opencv_match(params)
    if action == "inspect":
        return {"ok": True, "mode": "read_only", "windows": _inspect_windows()}

    if action in {"launch", "click", "type", "hotkey", "drag", "workflow"} and not _require_confirm(params):
        return {"ok": True, "requires_confirmation": True, "action": action,
                "message": "Confirme para permitir automação do Windows. Campos de senha/credenciais não são preenchidos automaticamente."}

    try:
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        if action == "launch":
            app_name = str(params.get("app_name", "")).strip()
            from actions.open_app import open_app
            return {"ok": True, "result": open_app(app_name, player=player)}

        title = str(params.get("window") or params.get("title") or "").strip()
        if not title:
            return {"ok": False, "error": "Informe a janela alvo."}
        window = desktop.window(title_re=f".*{title}.*")
        window.wait("visible", timeout=5)
        if action == "click":
            control = window.child_window(title=str(params.get("control", "")), auto_id=str(params.get("auto_id", "")))
            control.click_input()
            return {"ok": True, "clicked": str(params.get("control", params.get("auto_id", "")))}
        if action == "type":
            text = str(params.get("text", ""))
            control = window.child_window(title=str(params.get("control", "")), auto_id=str(params.get("auto_id", "")))
            control.set_focus()
            control.type_keys(text, with_spaces=True)
            return {"ok": True, "typed": min(len(text), 500)}
        if action == "hotkey":
            keys = str(params.get("keys", "CTRL+S"))
            window.type_keys(keys)
            return {"ok": True, "hotkey": keys}
        if action == "drag":
            control = window.child_window(title=str(params.get("control", "")), auto_id=str(params.get("auto_id", "")))
            control.drag_mouse_input(dst=(int(params.get("x", 0)), int(params.get("y", 0))))
            return {"ok": True, "dragged": True}
        if action == "workflow":
            steps = params.get("steps") or []
            if not isinstance(steps, list) or len(steps) > 20:
                return {"ok": False, "error": "Workflow inválido ou grande demais."}
            out = []
            for step in steps:
                item = dict(step)
                result = windows_autopilot({**item, "confirmed": True}, player=player)
                out.append(result)
                if not result.get("ok"):
                    break
                time.sleep(0.15)
            return {"ok": True, "workflow": out}
        return {"ok": False, "error": "Ação não suportada."}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "safe_recovery": True}
