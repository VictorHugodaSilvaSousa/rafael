"""Lazy tool execution router for Rafael.

The large legacy dispatch body is kept out of ``main.py`` so the UI/live
transport core stays small and easier to audit. The router is configured lazily
with the already-loaded runtime namespace; it does not import the action
modules at startup.
"""
from __future__ import annotations

import asyncio
import re
import traceback

from core.human_approval import gate_tool_call

_RUNTIME: dict[str, object] = {}
_CONFIGURED = False

def configure_runtime(namespace: dict[str, object]) -> None:
    """Bind the existing main runtime without importing optional actions."""
    global _RUNTIME, _CONFIGURED
    if _CONFIGURED:
        return
    # Only copy non-dunder names. Values are existing references; no modules are
    # imported here, preserving the lazy-loading behavior of v160.
    _RUNTIME = {k: v for k, v in namespace.items() if not k.startswith("__")}
    _CONFIGURED = True

def _runtime(name: str):
    try:
        return _RUNTIME[name]
    except KeyError:
        raise RuntimeError(f"Runtime dependency not configured: {name}") from None


def _install_runtime_globals() -> None:
    if _RUNTIME:
        for _name, _value in _RUNTIME.items():
            if _name not in globals():
                globals()[_name] = _value

async def _execute_tool_impl(self, fc) -> types.FunctionResponse:
    # O retorno é a fonte certa: a cópia de "types" feita no configure_runtime fica
    # None para sempre se o router for configurado antes do SDK carregar.
    _genai, types = _ensure_gemini()
    name = fc.name

    args = dict(fc.args or {})

    from core import privacy

    print(f"[JARVIS] 🔧 {name}  {privacy.redact(args)}")  # o log local também não guarda dado pessoal
    blocked, args = privacy.guard_tool_call(name, args)  # pastas protegidas, janelas sensíveis, URLs que levam dados
    if blocked:
        self.ui.write_log(f"SYS: {name} bloqueado pela privacidade.")
        return types.FunctionResponse(id=fc.id, name=name, response={"result": {"ok": False, "message": blocked}})
    self.ui.set_state("THINKING")

    # confirmed=true vindo do modelo não é consentimento: a pessoa aprova na tela.
    ask = getattr(self, "_ask_human_approval", None) or getattr(self.ui, "ask_approval", None)
    decision = await asyncio.to_thread(gate_tool_call, name, args, ask, self.ui.write_log)
    if not decision.allowed:
        self.ui.write_log(f"SYS: {name} não executado — {decision.message}")
        if not self.ui.muted:
            self.ui.set_state("LISTENING")
        return types.FunctionResponse(
            id=fc.id, name=name,
            response={"result": {"ok": False, "approved": False, "message": decision.message}}
        )
    args = decision.args

    if name == "use_skill":
        # Meta-skill do modo voz rápida: procura ou executa skills fora do catálogo enviado ao Live.
        from types import SimpleNamespace
        from core.skill_proxy import describe_skills, prepare_call

        if str(args.get("action", "list")).strip().lower() == "run":
            prepared = prepare_call(args)
            if "error" not in prepared:
                inner = SimpleNamespace(id=fc.id, name=prepared["skill"], args=prepared["arguments"])
                inner_response = await _execute_tool_impl(self, inner)  # passa pelo mesmo portão
                return types.FunctionResponse(id=fc.id, name=name, response=inner_response.response)
            proxy_result = {"ok": False, "message": prepared["error"]}
        else:
            proxy_result = describe_skills(str(args.get("topic") or ""))
        if not self.ui.muted:
            self.ui.set_state("LISTENING")
        return types.FunctionResponse(id=fc.id, name=name, response={"result": proxy_result})

    if name == "save_memory":
        category = args.get("category", "notes")
        key      = args.get("key", "")
        value    = args.get("value", "")
        if key and value:
            update_memory({category: {key: {"value": value}}})
            print(f"[Memory] 💾 save_memory: {category}/{key} = {value}")
        if not self.ui.muted:
            self.ui.set_state("LISTENING")
        return types.FunctionResponse(
            id=fc.id, name=name,
            response={"result": "ok", "silent": True}
        )

    loop   = asyncio.get_event_loop()
    result = "Done."

    try:
        if name == "home_assistant":
            result = home_assistant_action(args.get("action", "status"), bool(args.get("confirmed", False)))

        elif name == "identity_settings":
            target = str(args.get("target", "")).lower().strip()
            requested = " ".join(str(args.get("name", "")).strip().split())[:40]
            confirmed = bool(args.get("confirmed", False))
            if target not in {"assistant", "user"}:
                result = "Alvo inválido. Use assistant para Rafael ou user para o usuário."
            elif not requested:
                result = "O nome não pode ficar vazio."
            elif not confirmed:
                result = "A alteração não foi feita: preciso de confirmação explícita do novo nome."
            else:
                saved = save_display_name(target, requested)
                result = {
                    "ok": True,
                    "target": target,
                    "name": saved,
                    "note": "Alteração apenas no assistente; nenhuma conta, senha ou bloqueio do Windows foi modificada."
                }

        elif name == "media_tools":
            action = str(args.get("action", "analyze")).lower().strip()
            if action == "analyze":
                result = await loop.run_in_executor(None, lambda: analyze_media(args.get("path", "")))
            elif action == "thumbnail":
                result = await loop.run_in_executor(None, lambda: create_thumbnail(args.get("path", ""), args.get("output_path", "")))
            elif action == "frame":
                result = await loop.run_in_executor(None, lambda: extract_video_frame(args.get("path", ""), args.get("output_path", ""), args.get("second", 0)))
            elif action in {"create_image", "image", "photo", "create_photo"}:
                result = await loop.run_in_executor(
                    None,
                    lambda: create_image(
                        prompt=args.get("prompt", ""),
                        output_path=args.get("output_path", ""),
                        width=args.get("width", 1280),
                        height=args.get("height", 720),
                        title=args.get("title", ""),
                        subtitle=args.get("subtitle", ""),
                        overwrite=bool(args.get("overwrite", False)),
                        confirmed=bool(args.get("confirmed", False)),
                    ),
                )
            elif action in {"create_video", "video", "slideshow"}:
                result = await loop.run_in_executor(
                    None,
                    lambda: create_video(
                        prompt=args.get("prompt", ""),
                        output_path=args.get("output_path", ""),
                        image_paths=args.get("image_paths", []) or [],
                        seconds=args.get("seconds", 5.0),
                        fps=args.get("fps", 12),
                        width=args.get("width", 1280),
                        height=args.get("height", 720),
                        overwrite=bool(args.get("overwrite", False)),
                        confirmed=bool(args.get("confirmed", False)),
                    ),
                )
            else:
                result = "Ação inválida. Use analyze, thumbnail, frame, create_image ou create_video."

        elif name == "content_creator":
            result = await loop.run_in_executor(
                None, lambda: content_creator(args)
            )

        elif name == "income_advisor":
            result = await loop.run_in_executor(
                None, lambda: income_advisor(args, player=self.ui)
            )

        elif name == "wifi_sensing":
            action = str(args.get("action", "status")).lower().strip()
            result = wifi_status() if action == "status" else enable_opt_in(bool(args.get("confirmed", False)))

        elif name == "startup_monitor":
            action = str(args.get("action", "inventory")).lower().strip()
            if action == "inventory":
                result = await loop.run_in_executor(None, startup_inventory)
            elif action == "compare":
                result = await loop.run_in_executor(None, startup_compare)
            elif action == "remove":
                result = await loop.run_in_executor(None, lambda: remove_startup_item(args.get("name", ""), bool(args.get("confirmed", False))))
            else:
                result = "Ação inválida. Use inventory, compare ou remove."

        elif name == "light_automations":
            action = str(args.get("action", "clipboard")).lower().strip()
            if action == "clipboard":
                result = clipboard_channel(args.get("clipboard_action", "list"), args.get("channel", "alpha"), args.get("text", ""))
            elif action == "thermal_trend":
                result = await loop.run_in_executor(None, lambda: thermal_trend(args.get("samples", 3), args.get("interval_seconds", 2)))
            elif action == "dopamine_guard":
                result = dopamine_guard(args.get("scroll_events", 0), args.get("threshold", 60), bool(args.get("confirmed", False)))
            elif action == "inspect_cleanup":
                result = await loop.run_in_executor(None, lambda: inspect_cleanup(args.get("paths") or [], args.get("older_days", 30)))
            elif action == "cleanup":
                result = await loop.run_in_executor(None, lambda: cleanup_confirmed(args.get("paths") or [], args.get("older_days", 30), bool(args.get("confirmed", False))))
            elif action == "orphan_scan":
                result = await loop.run_in_executor(None, lambda: safe_orphan_scan(args.get("paths") or []))
            elif action == "media_focus":
                result = await loop.run_in_executor(
                    None, lambda: media_focus(str(args.get("mode_action", "status")), bool(args.get("confirmed", False)))
                )
            elif action == "auto_brightness":
                result = await loop.run_in_executor(
                    None, lambda: auto_brightness(str(args.get("mode_action", "status")), bool(args.get("confirmed", False)))
                )
            else:
                result = "Ação inválida. Use clipboard, thermal_trend, dopamine_guard, inspect_cleanup, cleanup, orphan_scan, media_focus ou auto_brightness."
        elif name == "quick_search":
            result = await loop.run_in_executor(
                None,
                lambda: browser_search(str(args.get("query", "")), str(args.get("target", "google"))),
            )

        elif name == "power_control":
            result = await loop.run_in_executor(
                None,
                lambda: power_action(str(args.get("action", "status")), bool(args.get("confirmed", False)), int(args.get("delay_seconds", 30) or 30)),
            )

        elif name == "skill_manager":
            result = await loop.run_in_executor(
                None, lambda: skill_action(str(args.get("action", "list")), args)
            )
            if isinstance(result, dict) and result.get("ok") and str(args.get("action", "")).lower() == "run":
                # Execute only the small, prevalidated declarative vocabulary.
                executed = []
                for step in result.get("steps", []):
                    step_action = step.get("action")
                    if step_action == "open_url":
                        executed.append(await loop.run_in_executor(None, lambda s=step: open_url(s["url"])))
                    elif step_action == "search":
                        executed.append(await loop.run_in_executor(None, lambda s=step: browser_search(s["query"], s["target"])))
                    elif step_action == "notify":
                        self.ui.write_log(f"SKILL: {step['text']}")
                        executed.append({"ok": True, "notification": step["text"]})
                    elif step_action == "timer":
                        executed.append(schedule_timer(
                            step["seconds"], step["label"],
                            lambda label: self.speak(f"Lembrete: {label}")
                        ))
                result = {"ok": True, "name": result.get("name"), "executed": executed}

        elif name == "evolution_manager":
            result = await loop.run_in_executor(
                None, lambda: evolution_action(str(args.get("action", "status")), args)
            )

        elif name == "rafael_command_center":
            result = await loop.run_in_executor(
                None, lambda: rafael_command_center(str(args.get("action", "overview")), args)
            )

        elif name == "plugin_loader":
            result = await loop.run_in_executor(None, lambda: plugin_loader_control(
                action=str(args.get("action", "status")),
                confirmed=bool(args.get("confirmed", False)),
                interval_seconds=float(args.get("interval_seconds", 30)),
                thresholds=args.get("thresholds") or {},
            ))
        elif name == "plugin_manager":
            result = await loop.run_in_executor(
                None, lambda: plugin_action(str(args.get("action", "list")), args)
            )

        elif name == "capability_evolution":
            result = await loop.run_in_executor(
                None, lambda: capability_evolution_action(str(args.get("action", "list")), args)
            )

        elif name == "student_import":
            action = str(args.get("action", "preview")).strip().lower()
            # Reuse the file selected in the desktop UI when the user did not
            # provide an explicit source path; no file is read otherwise.
            if not (args.get("source_files") or args.get("source_paths") or args.get("source_file")):
                current_file = self.ui.current_file
                if current_file:
                    args = {**args, "source_file": current_file}
            if action in {"run", "import", "importar", "schedule", "agendar"}:
                if action in {"run", "import", "importar"} and not bool(args.get("confirmed", False)):
                    result = await loop.run_in_executor(None, lambda: student_import({**args, "action": "run"}))
                elif action in {"schedule", "agendar"} and not bool(args.get("confirmed", False)):
                    result = await loop.run_in_executor(None, lambda: student_import({**args, "action": "schedule"}))
                else:
                    normalized = {**args, "action": "run" if action in {"import", "importar"} else ("schedule" if action == "agendar" else action)}
                    result = await loop.run_in_executor(None, lambda: student_import(normalized))
            else:
                result = await loop.run_in_executor(None, lambda: student_import(args))

        elif name == "quick_notepad":
            action = str(args.get("action", "open")).strip().lower()
            if action not in {"open", "append", "close"}:
                result = {"ok": False, "error": "Ação inválida. Use open, append ou close."}
            else:
                self.ui.show_quick_notepad(action, str(args.get("text", ""))[:2000])
                result = {"ok": True, "action": action, "path": "memory/notes/quick_notes.txt"}

        elif name == "advanced_operations":
            action = str(args.get("action", "offline")).strip().lower()
            routed = dict(args)
            routed.pop("action", None)
            result = await loop.run_in_executor(None, lambda: advanced_operation(action, **routed))

        elif name == "system_maintenance":
            action = str(args.get("action", "status")).lower().strip()
            confirmed = bool(args.get("confirmed", False))
            if action == "energy_saver":
                result = await loop.run_in_executor(None, lambda: apply_energy_saver_if_confirmed(confirmed))
            elif action == "balanced":
                result = await loop.run_in_executor(None, lambda: restore_balanced_if_confirmed(confirmed))
            else:
                result = await loop.run_in_executor(
                    None, lambda: maintenance_action(action, confirmed, args.get("paths") or [])
                )

        elif name == "finance_info":
            action = str(args.get("action", "quote")).lower().strip()
            if action == "quote":
                result = await loop.run_in_executor(None, lambda: quote_asset(args.get("symbol", ""), args.get("period", "1d")))
            elif action == "crypto":
                result = await loop.run_in_executor(None, lambda: crypto_price(args.get("asset", ""), args.get("currency", "brl")))
            elif action == "add_alert":
                result = await loop.run_in_executor(None, lambda: add_alert(args.get("symbol", ""), args.get("direction", "above"), args.get("target")))
            elif action == "list_alerts":
                result = await loop.run_in_executor(None, list_alerts)
            elif action == "check_alerts":
                result = await loop.run_in_executor(None, check_alerts)
            else:
                result = "Ação inválida. Use quote, crypto, add_alert, list_alerts ou check_alerts."

        elif name == "game_workspace":
            action = str(args.get("action", "inspect")).lower().strip()
            if action == "inspect":
                result = await loop.run_in_executor(None, inspect_tools)
            elif action == "prepare":
                result = await loop.run_in_executor(
                    None, lambda: prepare_workspace(args.get("game_name", ""), args.get("workspace_path", ""))
                )
            elif action == "preview_install":
                result = await loop.run_in_executor(
                    None, lambda: preview_install(args.get("tool_id", ""))
                )
            elif action == "install":
                result = await loop.run_in_executor(
                    None, lambda: install_tool(args.get("tool_id", ""), bool(args.get("confirmed", False)))
                )
            else:
                result = "Ação inválida. Use inspect, prepare, preview_install ou install."

        elif name == "game_development":
            result = await loop.run_in_executor(
                None, lambda: game_development(args, player=self.ui)
            )

        elif name == "context_capsule":
            result = await loop.run_in_executor(
                None, lambda: context_capsule(parameters=args, player=self.ui)
            )

        elif name == "knowledge_vault":
            result = await loop.run_in_executor(
                None, lambda: knowledge_vault(parameters=args, player=self.ui)
            )

        elif name == "game_studio":
            result = await loop.run_in_executor(
                None, lambda: game_studio(parameters=args, player=self.ui)
            )

        elif name == "game_media":
            result = await loop.run_in_executor(
                None, lambda: game_media_pack(parameters=args, player=self.ui)
            )

        elif name == "game_environment":
            result = await loop.run_in_executor(
                None, lambda: game_environment_pack(parameters=args, player=self.ui)
            )

        elif name == "game_production":
            result = await loop.run_in_executor(
                None, lambda: game_production(parameters=args, player=self.ui)
            )

        elif name == "minecraft_studio":
            result = await loop.run_in_executor(
                None, lambda: minecraft_studio(parameters=args, player=self.ui)
            )

        elif name == "face_registry":
            action = str(args.get("action", "list")).lower().strip()
            camera_index = int(args.get("camera_index", 0) or 0)
            if action == "enroll":
                person_name = str(args.get("name", "")).strip()
                if not person_name:
                    result = "Informe o nome da pessoa que será cadastrada."
                else:
                    result = await loop.run_in_executor(
                        None, lambda: enroll_person(person_name, camera_index=camera_index)
                    )
            elif action == "recognize":
                result = await loop.run_in_executor(
                    None, lambda: recognize_camera(camera_index=camera_index)
                )
            elif action == "list":
                result = await loop.run_in_executor(None, list_people)
            elif action == "delete":
                person_name = str(args.get("name", "")).strip()
                result = await loop.run_in_executor(None, lambda: delete_person(person_name))
            elif action == "repair":
                from core.installer import install_optional_dependency
                progress: list[str] = []
                result = await loop.run_in_executor(
                    None,
                    lambda: install_optional_dependency("vision_support", progress.append),
                )
                if progress:
                    result = {**result, "progress": progress}
            else:
                result = "Ação inválida. Use enroll, recognize, list, delete ou repair."

        elif name == "security_sentinel":
            action = str(args.get("action", "status")).lower().strip()
            camera_index = max(0, int(args.get("camera_index", 0) or 0))
            confirmed = bool(args.get("confirmed", False))
            if action == "webcam_status":
                result = await loop.run_in_executor(None, lambda: webcam_sentinel("status", camera_index))
            elif action == "webcam_start":
                result = await loop.run_in_executor(None, lambda: webcam_sentinel("start", camera_index, bool(args.get("send_telegram", False)), confirmed))
            elif action == "webcam_stop":
                result = await loop.run_in_executor(None, lambda: webcam_sentinel("stop", camera_index))
            elif action == "webcam_snapshot":
                result = await loop.run_in_executor(None, lambda: webcam_sentinel("snapshot", camera_index, bool(args.get("send_telegram", False)), confirmed))
            elif action == "login_alert":
                result = await loop.run_in_executor(None, lambda: login_alert(confirmed))
            elif action == "proximity_status":
                result = await loop.run_in_executor(None, lambda: proximity_check(str(args.get("address", ""))))
            elif action == "auto_lock_check":
                result = await loop.run_in_executor(None, lambda: auto_lock_check(str(args.get("address", "")), confirmed))
            elif action == "auto_lock_status":
                result = await loop.run_in_executor(None, lambda: auto_lock_monitor("status", str(args.get("address", "")), confirmed))
            elif action == "auto_lock_start":
                result = await loop.run_in_executor(None, lambda: auto_lock_monitor("start", str(args.get("address", "")), confirmed))
            elif action == "auto_lock_stop":
                result = await loop.run_in_executor(None, lambda: auto_lock_monitor("stop", str(args.get("address", "")), confirmed))
            elif action == "face_presence":
                result = await loop.run_in_executor(None, lambda: face_presence(camera_index))
            elif action == "presence_status":
                result = await loop.run_in_executor(None, lambda: presence_watch("status", camera_index))
            elif action == "presence_start":
                result = await loop.run_in_executor(None, lambda: presence_watch("start", camera_index, confirmed))
            elif action == "presence_stop":
                result = await loop.run_in_executor(None, lambda: presence_watch("stop", camera_index))
            else:
                result = "Ação inválida para security_sentinel."

        elif name == "local_sentinel":
            action = str(args.get("action", "status")).lower().strip()
            confirmed = bool(args.get("confirmed", False))
            monitors = args.get("monitors")
            interval = args.get("interval_seconds")
            if action in {"status", "start", "stop", "enable_monitors", "disable_monitors", "set_interval", "alerts", "clear_clipboard"}:
                result = await loop.run_in_executor(None, lambda: sentinel_control(action, confirmed, monitors, interval))
            elif action == "startup_status":
                result = await loop.run_in_executor(None, lambda: sentinel_startup("status", False))
            elif action == "startup_install":
                result = await loop.run_in_executor(None, lambda: sentinel_startup("install", confirmed))
            elif action == "startup_remove":
                result = await loop.run_in_executor(None, lambda: sentinel_startup("remove", confirmed))
            elif action in {"process_inspect", "process_suspend", "process_terminate"}:
                sub_action = action.removeprefix("process_")
                result = await loop.run_in_executor(None, lambda: process_guard(sub_action, args.get("pid", 0), confirmed))
            elif action in {"firewall_status", "block_ip", "unblock_ip"}:
                sub_action = "status" if action == "firewall_status" else action
                result = await loop.run_in_executor(None, lambda: network_firewall_rule(sub_action, str(args.get("ip", "")), confirmed))
            elif action in {"thermal_status", "thermal_power_saver", "thermal_balanced"}:
                sub_action = "status" if action == "thermal_status" else action.removeprefix("thermal_")
                result = await loop.run_in_executor(None, lambda: thermal_profile(sub_action, confirmed))
            elif action == "audio_diagnostics":
                result = await loop.run_in_executor(None, audio_input_diagnostics)
            else:
                result = "Ação inválida para local_sentinel."

        elif name == "local_operations_center":
            result = await loop.run_in_executor(
                None,
                lambda: local_operations_center(
                    action=str(args.get("action", "overview")),
                    confirmed=bool(args.get("confirmed", False)),
                    file_path=str(args.get("file_path", "")),
                    samples=args.get("samples", 1),
                    focus_action=str(args.get("focus_action", "status")),
                ),
            )

        elif name == "connected_assistance":
            result = await loop.run_in_executor(
                None,
                lambda: connected_assistance(
                    action=str(args.get("action", "status")),
                    confirmed=bool(args.get("confirmed", False)),
                    query=str(args.get("query", "")),
                    provider=str(args.get("provider", "google")),
                    url=str(args.get("url", "")),
                    fields=args.get("fields"),
                    topic=str(args.get("topic", "")),
                    attendees=args.get("attendees"),
                    duration_minutes=args.get("duration_minutes", 30),
                    subject=str(args.get("subject", "")),
                    body=str(args.get("body", "")),
                    recipients=args.get("recipients"),
                ),
            )

        elif name == "mobile_companion":
            result = await loop.run_in_executor(
                None,
                lambda: mobile_companion(
                    action=str(args.get("action", "status")),
                    confirmed=bool(args.get("confirmed", False)),
                    host=str(args.get("host", "")),
                    port=args.get("port", 8791),
                ),
            )

        elif name == "idle_automations":
            action = str(args.get("action", "status")).lower().strip()
            confirmed = bool(args.get("confirmed", False))
            roots = args.get("roots") if isinstance(args.get("roots"), list) else None
            subjects = args.get("subjects") if isinstance(args.get("subjects"), list) else []
            threshold = args.get("idle_threshold_seconds")
            if action in {"status", "start", "stop", "configure"}:
                result = await loop.run_in_executor(
                    None,
                    lambda: idle_automation_control(
                        action,
                        confirmed,
                        roots=roots,
                        idle_threshold_seconds=threshold,
                    ),
                )
            elif action == "duplicates":
                result = await loop.run_in_executor(None, lambda: idle_duplicate_audit(roots or []))
            elif action == "report":
                result = await loop.run_in_executor(None, idle_daily_report)
            elif action == "screen":
                result = await loop.run_in_executor(None, idle_screen_payload)
            elif action == "caches_preview":
                result = await loop.run_in_executor(None, idle_cache_preview)
            elif action == "caches_purge":
                result = await loop.run_in_executor(None, lambda: idle_cache_purge(confirmed))
            elif action == "resources":
                result = await loop.run_in_executor(None, idle_resource_candidates)
            elif action == "email_subjects":
                result = await loop.run_in_executor(None, lambda: idle_email_subjects(subjects))
            else:
                result = "Ação inválida para idle_automations."

        elif name == "email_digest":
            max_items = max(1, min(int(args.get("max_items", 10) or 10), 30))
            result = await loop.run_in_executor(None, lambda: unread_email_subjects(max_items))

        elif name == "morning_mode":
            result = await loop.run_in_executor(
                None,
                lambda: morning_mode(bool(args.get("open_tabs", True)), bool(args.get("include_email", True)), str(args.get("city", ""))),
            )

        elif name == "home_assistant_http":
            result = await loop.run_in_executor(
                None,
                lambda: home_assistant_http(
                    str(args.get("domain", "")), str(args.get("service", "")), str(args.get("entity_id", "")),
                    args.get("value"), bool(args.get("confirmed", False)),
                ),
            )

        elif name == "secure_leave":
            result = await loop.run_in_executor(None, lambda: secure_leave(bool(args.get("confirmed", False))))

        elif name == "bluetooth_control":
            result = await loop.run_in_executor(
                None,
                lambda: bluetooth_control(str(args.get("action", "status")), str(args.get("address", "")), bool(args.get("confirmed", False))),
            )

        elif name == "power_monitor":
            result = await loop.run_in_executor(None, lambda: power_monitor(str(args.get("action", "status")), bool(args.get("confirmed", False)), float(args.get("interval_seconds", 30) or 30)))

        elif name == "session_continuity":
            result = await loop.run_in_executor(None, lambda: session_continuity(str(args.get("action", "status")), str(args.get("bundle_path", "")), args.get("urls") or [], bool(args.get("confirmed", False))))

        elif name == "mobile_handoff":
            action = str(args.get("action", "read")).strip().lower()
            if action == "update":
                result = await loop.run_in_executor(None, lambda: __import__("actions.mobile_handoff", fromlist=["update"]).update(str(args.get("source", "desktop")), str(args.get("task", "")), args.get("context") or {}))
            elif action == "clear":
                result = await loop.run_in_executor(None, lambda: __import__("actions.mobile_handoff", fromlist=["clear"]).clear())
            else:
                result = await loop.run_in_executor(None, lambda: __import__("actions.mobile_handoff", fromlist=["read"]).read())

        elif name == "audio_routing":
            result = await loop.run_in_executor(None, lambda: audio_route(str(args.get("action", "status")), str(args.get("target", "")), str(args.get("room", "")), bool(args.get("confirmed", False))))

        elif name == "system_audio_capture":
            action = str(args.get("action", "status"))
            confirmed = bool(args.get("confirmed", False))
            if action == "start":
                result = await loop.run_in_executor(
                    None,
                    lambda: system_audio_control(
                        "start", confirmed, self._enqueue_system_audio_chunk,
                        str(args.get("device", "")),
                        float(args.get("duration_seconds", 0) or 0),
                    ),
                )
                if isinstance(result, dict) and result.get("ok"):
                    self._system_audio_active = True
            elif action == "stop":
                result = await loop.run_in_executor(
                    None, lambda: system_audio_control("stop", confirmed)
                )
                self._system_audio_active = False
            elif action in {"devices", "discover", "list"}:
                result = await loop.run_in_executor(None, lambda: system_audio_control("devices"))
            else:
                result = await loop.run_in_executor(None, lambda: system_audio_control("status"))

        elif name == "security_guardian":
            result = await loop.run_in_executor(
                None,
                lambda: security_guardian(
                    str(args.get("action", "status")),
                    bool(args.get("confirmed", False)),
                    float(args.get("interval_seconds", 30) or 30),
                ),
            )

        elif name == "delivery_tracker":
            result = await loop.run_in_executor(None, lambda: delivery_tracker(str(args.get("action", "list")), str(args.get("code", "")), bool(args.get("confirmed", False))))

        elif name == "live_context":
            result = await loop.run_in_executor(None, lambda: live_context(str(args.get("action", "status")), bool(args.get("confirmed", False)), str(args.get("note", ""))))

        elif name == "speech_coach":
            result = await loop.run_in_executor(None, lambda: speech_coach(str(args.get("action", "status")), str(args.get("transcript", "")), bool(args.get("confirmed", False))))

        elif name == "debate_simulator":
            result = await loop.run_in_executor(None, lambda: debate_simulator(str(args.get("action", "status")), str(args.get("idea", "")), str(args.get("context", ""))))

        elif name == "decision_matrix":
            result = await loop.run_in_executor(None, lambda: decision_matrix(str(args.get("action", "analyze")), args.get("options"), args.get("criteria")))

        elif name == "first_principles_decon":
            result = await loop.run_in_executor(None, lambda: first_principles_decon(
                str(args.get("action", "analyze")), str(args.get("problem", "")), str(args.get("goal", "")),
                str(args.get("constraints", "")), str(args.get("plan_name", "")), bool(args.get("confirmed", False))
            ))

        elif name == "automation_extras":
            action = str(args.get("action", "price_list")).lower().strip()
            confirmed = bool(args.get("confirmed", False))
            if action == "price_list":
                result = await loop.run_in_executor(None, price_monitor, "list")
            elif action == "price_add":
                result = await loop.run_in_executor(None, lambda: price_monitor("add", str(args.get("url", "")), str(args.get("label", "")), float(args.get("target_price", 0) or 0), confirmed))
            elif action == "price_remove":
                result = await loop.run_in_executor(None, lambda: price_monitor("remove", str(args.get("url", "")), confirmed=confirmed))
            elif action == "price_check":
                result = await loop.run_in_executor(None, lambda: price_monitor("check", str(args.get("url", ""))))
            elif action == "nightly_status":
                result = await loop.run_in_executor(None, nightly_sweep, "status")
            elif action == "nightly_run":
                result = await loop.run_in_executor(None, lambda: nightly_sweep("run", confirmed, str(args.get("backup_path", ""))))
            elif action == "feedback_status":
                result = await loop.run_in_executor(None, feedback_sound, "status")
            elif action == "feedback_set":
                result = await loop.run_in_executor(None, lambda: feedback_sound("set", args.get("enabled"), confirmed))
            elif action == "feedback_beep":
                result = await loop.run_in_executor(None, feedback_sound, "beep")
            else:
                result = "Ação inválida para automation_extras."

        elif name == "open_app":

            r = await loop.run_in_executor(None, lambda: open_app(parameters=args, response=None, player=self.ui))
            result = r or f"Opened {args.get('app_name')}."

        elif name == "weather_report":
            r = await loop.run_in_executor(None, lambda: weather_action(parameters=args, player=self.ui))
            result = r or "Weather delivered."

        elif name == "browser_control":
            r = await loop.run_in_executor(None, lambda: browser_control(parameters=args, player=self.ui))
            result = r or "Done."

        elif name == "file_controller":
            r = await loop.run_in_executor(None, lambda: file_controller(parameters=args, player=self.ui))
            result = r or "Done."

        elif name == "send_message":
            r = await loop.run_in_executor(None, lambda: send_message(parameters=args, response=None, player=self.ui, session_memory=None))
            result = r or f"Message sent to {args.get('receiver')}."

        elif name == "conversation_delegate":
            r = await loop.run_in_executor(None, lambda: conversation_delegate(parameters=args, response=None, player=self.ui))
            result = r

        elif name == "reminder":
            r = await loop.run_in_executor(None, lambda: reminder(parameters=args, response=None, player=self.ui))
            result = r or "Reminder set."

        elif name == "youtube_video":
            r = await loop.run_in_executor(None, lambda: youtube_video(parameters=args, response=None, player=self.ui))
            result = r or "Done."

        elif name == "screen_process":
            import time as _t_mod
            _now = _t_mod.monotonic()
            _cooldown = 4.0  # seconds — covers echo window after speaking ends
            if self._vision_busy or (_now - self._vision_last_time) < _cooldown:
                _wait = max(0, _cooldown - (_now - self._vision_last_time))
                print(f"[Vision] ⏳ Cooldown active ({_wait:.1f}s remaining) — ignoring duplicate call")
                result = "Vision is still processing the previous request. I will not call this again."
            else:
                self._vision_busy      = True
                self._vision_last_time = _now
                angle     = str(args.get("angle", "screen") or "screen").lower().strip()
                user_text = args.get("text", "What do you see?")
                capture_ok = False
                try:
                    if angle == "camera":
                        img_b, mime_t = await loop.run_in_executor(None, _capture_camera)
                        # Only announce/preview the camera after a real frame
                        # was captured successfully. Optional OpenCV is never
                        # assumed to be present in the Lite installation.
                        self.ui.start_camera_stream()
                        self._vision_cam_active = True
                        print(f"[Vision] 📷 Camera: {len(img_b):,} bytes")
                        _stall = "camera"
                    else:
                        img_b, mime_t = await loop.run_in_executor(None, _capture_screen)
                        print(f"[Vision] 🖥️  Screen: {len(img_b):,} bytes")
                        _stall = "screen"
                    capture_ok = True
                except Exception as exc:
                    self._vision_busy = False
                    self._vision_last_time = 0.0
                    self._pending_vision = None
                    self._vision_cam_active = False
                    message = str(exc).strip() or "captura indisponível"
                    result = (
                        f"[VISION_UNAVAILABLE] Não consegui acessar a {('câmera' if angle == 'camera' else 'tela')}: "
                        f"{message}. O recurso não foi ativado; o modo local de texto continua disponível."
                    )
                    print(f"[Vision] ⚠️ Capture unavailable: {message}")
                if capture_ok:
                    self._pending_vision = (img_b, mime_t, user_text, angle)
                    result = (
                        f"[VISION_ACTIVE] {_stall.capitalize()} captured. "
                        f"Immediately say ONE short natural sentence in the user's own language, "
                        f"telling them you are looking at their {_stall} right now. "
                        f"Do NOT describe or guess content — the actual image arrives in the NEXT message."
                    )

        elif name == "close_camera":
            self.ui.stop_camera_stream()
            result = "Camera closed."

        elif name == "computer_settings":
            r = await loop.run_in_executor(None, lambda: computer_settings(parameters=args, response=None, player=self.ui))
            result = r or "Done."

        elif name == "desktop_control":
            r = await loop.run_in_executor(None, lambda: desktop_control(parameters=args, player=self.ui))
            result = r or "Done."

        elif name == "code_helper":
            r = await loop.run_in_executor(None, lambda: code_helper(parameters=args, player=self.ui, speak=self.speak))
            result = r or "Done."

        elif name == "programming_mentor":
            r = await loop.run_in_executor(None, lambda: programming_mentor(parameters=args, player=self.ui))
            result = r or "Não consegui gerar a mentoria."

        elif name == "technology_mentor":
            r = await loop.run_in_executor(None, lambda: technology_mentor(parameters=args, player=self.ui))
            result = r or "Não encontrei uma resposta na base local de tecnologia."

        elif name == "income_advisor":
            r = await loop.run_in_executor(None, lambda: income_advisor(parameters=args, player=self.ui))
            result = r or "Não consegui preparar a orientação solicitada."

        elif name == "daily_planner":
            r = await loop.run_in_executor(None, lambda: daily_planner(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o planejamento local."

        elif name == "study_coach":
            r = await loop.run_in_executor(None, lambda: study_coach(parameters=args, player=self.ui))
            result = r or "Não consegui preparar a sessão de estudos."

        elif name == "project_organizer":
            r = await loop.run_in_executor(None, lambda: project_organizer(parameters=args, player=self.ui))
            result = r or "Não consegui preparar a organização local."

        elif name == "research_report":
            r = await loop.run_in_executor(None, lambda: report_builder(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o relatório."
            if isinstance(r, dict) and r.get("ok"):
                self.ui.show_content(str(r.get("title", "RELATÓRIO"))[:48], str(r))
        elif name == "voice_rearm":
            self._set_voice_silenced(False)
            self._interrupted = False
            self._audio_abort_event.clear()
            try:
                self.ui.set_state("LISTENING")
            except Exception:
                pass
            result = {"ok": True, "listening": True, "microphone_changed": False, "message": "Escuta do Rafael rearmada. O microfone físico não foi desligado nem religado."}

        elif name == "resource_telemetry":
            r = await loop.run_in_executor(None, lambda: resource_telemetry(parameters=args, player=self.ui))
            result = r or "Não consegui consultar a telemetria."
        elif name == "academic_workspace":
            if not args.get("file_path") and getattr(self.ui, "current_file", None):
                args["file_path"] = self.ui.current_file
            r = await loop.run_in_executor(None, lambda: academic_workspace(parameters=args, player=self.ui))
            result = r or "Não consegui analisar o material acadêmico."
        elif name == "database_expert":
            r = await loop.run_in_executor(None, lambda: database_expert(parameters=args, player=self.ui))
            result = r or "Não consegui preparar a orientação de banco de dados."
        elif name == "github_research":
            r = await loop.run_in_executor(None, lambda: github_research(parameters=args, player=self.ui))
            result = r or "Não consegui pesquisar no GitHub."
        elif name == "show_image":
            r = await loop.run_in_executor(None, lambda: show_image(parameters=args, player=self.ui))
            result = r or "Não consegui mostrar a imagem."
        elif name == "windows_autopilot":
            r = await loop.run_in_executor(None, lambda: windows_autopilot(parameters=args, player=self.ui))
            result = r or "Não consegui executar a automação do Windows."
        elif name == "usb_event_security":
            r = await loop.run_in_executor(None, lambda: usb_event_security(parameters=args, player=self.ui))
            result = r or "Não consegui verificar o USB."
        elif name == "intelligent_recorder":
            from actions.intelligent_recorder import control as intelligent_record_control
            action = str(args.get("action", "status"))
            result = await loop.run_in_executor(
                None,
                lambda: intelligent_record_control(
                    action=action,
                    name=str(args.get("name", "")),
                    duration_seconds=float(args.get("duration_seconds", 0) or 0),
                    fps=int(args.get("fps", 10) or 10),
                    width=int(args.get("width", 1280) or 1280),
                    height=int(args.get("height", 720) or 720),
                    path=str(args.get("path", "")),
                    confirmed=bool(args.get("confirmed", False)),
                ),
            )

        elif name == "background_mode":
            action = str(args.get("action", "status") or "status")
            r = await loop.run_in_executor(None, lambda: background_mode(action=action, player=self.ui))
            result = r or "Não consegui alterar o modo segundo plano."
            if isinstance(r, dict) and "enabled" in r:
                self._background_mode_active = bool(r.get("enabled"))

        elif name == "nead_student_monitor":
            r = await loop.run_in_executor(None, lambda: nead_student_monitor(parameters=args, player=self.ui, speak=self.speak))
            result = r or "Não consegui consultar o NEAD."

        elif name == "site_change_monitor":
            action = str(args.get("action", "status"))
            interval = float(args.get("interval_minutes", 60) or 60)
            confirmed = bool(args.get("confirmed", False))
            r = await loop.run_in_executor(None, lambda: site_change_monitor(action, interval, confirmed))
            result = r or "Não consegui consultar o monitor do IFB."

        elif name == "route_planner":
            r = await loop.run_in_executor(None, lambda: route_planner(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o mapa do trajeto."

        elif name == "research_dossier":
            r = await loop.run_in_executor(None, lambda: research_dossier(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o dossiê de pesquisa."

        elif name == "capability_status":
            r = await loop.run_in_executor(None, lambda: capability_status(parameters=args, player=self.ui))
            result = r or "Não consegui consultar os recursos ativos."

        elif name == "spreadsheet_pipeline":
            r = await loop.run_in_executor(None, lambda: spreadsheet_pipeline(parameters=args, player=self.ui))
            result = r or "Não consegui preparar a prévia da planilha."

        elif name == "dev_agent":
            r = await loop.run_in_executor(None, lambda: dev_agent(parameters=args, player=self.ui, speak=self.speak))
            result = r or "Done."

        elif name == "app_builder":
            r = await loop.run_in_executor(None, lambda: app_builder(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o aplicativo."

        elif name == "web_search":
            r = await loop.run_in_executor(None, lambda: web_search_action(parameters=args, player=self.ui))
            result = r or "Done."
            # Mirror results to the on-screen content panel
            _mode = args.get("mode", "search")
            if r and not r.startswith("No results") and not r.startswith("Search failed"):
                _query = args.get("query") or ", ".join(args.get("items", []))
                _label = f"{_mode.upper()} — {_query[:38]}" if _query else _mode.upper()
                self.ui.show_content(_label, r)
        elif name == "document_workspace":
            if not args.get("file_paths") and not args.get("file_path"):
                try:
                    selected = list(self.ui.current_files)
                except Exception:
                    selected = []
                if len(selected) > 1:
                    args["file_paths"] = selected
                elif selected:
                    args["file_path"] = selected[0]
            r = await loop.run_in_executor(None, lambda: document_workspace(parameters=args, player=self.ui))
            result = r or "Não consegui analisar os documentos."

        elif name == "file_processor":
            if not args.get("file_paths") and not args.get("file_path"):
                try:
                    selected = list(self.ui.current_files)
                except Exception:
                    selected = []
                if len(selected) > 1:
                    args["file_paths"] = selected
                elif selected:
                    args["file_path"] = selected[0]
            if not args.get("file_path") and not args.get("file_paths") and self.ui.current_file:
                args["file_path"] = self.ui.current_file
            r = await loop.run_in_executor(
                None,
                lambda: file_processor(parameters=args, player=self.ui, speak=self.speak)
            )
            result = r or "Done."

        elif name == "student_activity_audit":
            if not args.get("file_path") and self.ui.current_file:
                args["file_path"] = self.ui.current_file
            r = await loop.run_in_executor(
                None,
                lambda: student_activity_audit(parameters=args, player=self.ui, speak=self.speak),
            )
            result = r or "Não consegui analisar a participação dos alunos."

        elif name == "student_spreadsheet":
            if not args.get("file_path") and self.ui.current_file:
                args["file_path"] = self.ui.current_file
            r = await loop.run_in_executor(
                None,
                lambda: student_spreadsheet(parameters=args, player=self.ui, speak=self.speak),
            )
            result = r or "Done."

        elif name == "minecraft_bot":
            result = await loop.run_in_executor(None, lambda: minecraft_bot(parameters=args, player=self.ui))

        elif name == "proactive_helper":
            result = await loop.run_in_executor(None, lambda: proactive_helper(parameters=args, player=self.ui))

        elif name == "game_buddy":
            result = await loop.run_in_executor(None, lambda: game_buddy(parameters=args, player=self.ui))

        elif name == "rotinas":
            result = await loop.run_in_executor(None, lambda: rotinas(parameters=args, player=self.ui))
        elif name == "mente":
            result = await loop.run_in_executor(None, lambda: mente(parameters=args, player=self.ui))
        elif name == "phone_control":
            result = await loop.run_in_executor(None, lambda: phone_control(parameters=args, player=self.ui))
        elif name == "escrever":
            result = await loop.run_in_executor(None, lambda: escrever(parameters=args, player=self.ui))
        elif name == "chamar_agente":
            result = await loop.run_in_executor(None, lambda: chamar_agente(parameters=args, player=self.ui))
        elif name == "ias_stark":
            result = await loop.run_in_executor(None, lambda: ias_stark(parameters=args, player=self.ui))
        elif name == "autostart":
            result = await loop.run_in_executor(None, lambda: autostart(parameters=args, player=self.ui))

        elif name == "work_toolkit":
            result = await loop.run_in_executor(None, lambda: work_toolkit(parameters=args, player=self.ui))

        elif name == "leisure_hub":
            result = await loop.run_in_executor(None, lambda: leisure_hub(parameters=args, player=self.ui))

        elif name == "daily_life":
            result = await loop.run_in_executor(None, lambda: daily_life(parameters=args, player=self.ui))

        elif name == "agent_memory":
            result = await loop.run_in_executor(None, lambda: agent_memory(parameters=args, player=self.ui))

        elif name == "agent_skills":
            result = await loop.run_in_executor(None, lambda: agent_skills(parameters=args, player=self.ui))

        elif name == "scheduled_task":
            result = await loop.run_in_executor(None, lambda: scheduled_task(parameters=args, player=self.ui))

        elif name == "autonomous_goal":
            result = self._autonomous_goal(args)

        elif name == "pc_audio":
            result = await loop.run_in_executor(None, lambda: pc_audio(parameters=args, player=self.ui))

        elif name == "screen_vision":
            result = await loop.run_in_executor(None, lambda: screen_vision(parameters=args, player=self.ui))

        elif name == "computer_control":

            r = await loop.run_in_executor(None, lambda: computer_control(parameters=args, player=self.ui))
            result = r or "Done."

        elif name == "game_updater":
            r = await loop.run_in_executor(None, lambda: game_updater(parameters=args, player=self.ui, speak=self.speak))
            result = r or "Done."

        elif name == "game_workspace":
            action = str(args.get("action", "inspect")).lower().strip()
            if action == "inspect":
                r = await loop.run_in_executor(None, inspect_tools)
            elif action == "prepare":
                r = await loop.run_in_executor(None, lambda: prepare_workspace(args.get("game_name", ""), args.get("workspace_path", "")))
            elif action == "preview_install":
                r = await loop.run_in_executor(None, lambda: preview_install(args.get("tool_id", "")))
            elif action == "install":
                r = await loop.run_in_executor(None, lambda: install_tool(args.get("tool_id", ""), bool(args.get("confirmed", False))))
            else:
                r = {"ok": False, "message": "Ação inválida. Use inspect, prepare, preview_install ou install."}
            result = r or "Não consegui consultar o espaço de jogos."

        elif name == "game_profiles":
            r = await loop.run_in_executor(None, lambda: game_profiles(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o perfil de jogo."

        elif name == "context_capsule":
            r = await loop.run_in_executor(None, lambda: context_capsule(parameters=args, player=self.ui))
            result = r or "Não consegui atualizar a cápsula de contexto."

        elif name == "knowledge_vault":
            r = await loop.run_in_executor(None, lambda: knowledge_vault(parameters=args, player=self.ui))
            result = r or "Não consegui consultar o cofre local."

        elif name == "game_studio":
            r = await loop.run_in_executor(None, lambda: game_studio(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o estúdio de jogos."

        elif name == "game_development":
            r = await loop.run_in_executor(None, lambda: game_development(args, player=self.ui))
            result = r or "Não consegui preparar a base de desenvolvimento do jogo."

        elif name == "game_media":
            r = await loop.run_in_executor(None, lambda: game_media_pack(parameters=args, player=self.ui))
            result = r or "Não consegui preparar a mídia do jogo."

        elif name == "game_environment":
            r = await loop.run_in_executor(None, lambda: game_environment_pack(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o cenário do jogo."

        elif name == "game_production":
            r = await loop.run_in_executor(None, lambda: game_production(parameters=args, player=self.ui))
            result = r or "Não consegui preparar o lote de produção do jogo."

        elif name == "flight_finder":
            r = await loop.run_in_executor(None, lambda: flight_finder(parameters=args, player=self.ui))
            result = r or "Done."

        elif name == "agent_orchestrator":
            r = await loop.run_in_executor(
                None,
                lambda: agent_orchestrator(parameters=args, player=self.ui),
            )
            result = r or {"ok": False, "message": "Orquestrador sem resultado."}

        elif name == "rafael_engine_v2":
            r = await loop.run_in_executor(
                None,
                lambda: rafael_engine_v2(parameters=args, player=self.ui),
            )
            result = r or {"ok": False, "message": "Motor v2 sem resultado."}

        elif name == "super_agent":
            r = await loop.run_in_executor(
                None,
                lambda: super_agent(parameters=args, player=self.ui),
            )
            result = r or {"ok": False, "message": "Super agente sem resultado."}

        elif name == "system_status":
            r = await loop.run_in_executor(None, get_system_status)
            result = str(r)

        elif name == "performance_profile":
            performance = _load_runtime_config().get("performance", {})
            if not isinstance(performance, dict):
                performance = {}
            result = await loop.run_in_executor(
                None,
                lambda: format_profile_status(performance),
            )

        elif name == "resource_monitor":
            action = str(args.get("action", "snapshot")).lower()
            interval_seconds = args.get("interval_seconds", 1.0)
            samples = args.get("samples", 1)
            if action in {"start", "stop", "status"}:
                r = await loop.run_in_executor(
                    None,
                    lambda: manage_resource_alerts(
                        action,
                        bool(args.get("confirmed", False)),
                        interval_seconds,
                        args.get("thresholds"),
                    ),
                )
            else:
                r = await loop.run_in_executor(
                    None,
                    lambda: get_resource_monitor(action, interval_seconds, samples),
                )
            result = str(r)

        elif name == "work_mode":
            mode = args.get("mode", "status")
            enable = bool(args.get("enable", True))
            confirmed = str(args.get("confirmed", "")).strip().lower() in {"yes", "sim", "true", "confirmado"}
            r = await loop.run_in_executor(None, lambda: work_mode(mode, enable, confirmed))
            result = str(r)

        elif name == "context_layout":
            action = args.get("action", "detect")
            context = args.get("context", "auto")
            confirm = bool(args.get("confirm", False))
            r = await loop.run_in_executor(
                None,
                lambda: context_layout(action, context, confirm),
            )
            result = str(r)

        elif name == "manage_monitor":

            action = args.get("action", "").lower().strip()
            topic  = args.get("topic", "").strip()
            if action == "add" and topic:
                result = await asyncio.to_thread(add_monitor, topic)
            elif action == "remove" and topic:
                result = await asyncio.to_thread(remove_monitor, topic)
            elif action == "list":
                topics = await asyncio.to_thread(list_monitors)
                result = ("Monitoring: " + ", ".join(topics)) if topics else "No topics are being monitored."
            else:
                result = "Specify action (add/remove/list) and a topic."

        elif name in {"shutdown_rafael", "shutdown_jarvis"}:

            self.ui.write_log("SYS: Shutdown requested.")
            async def _do_shutdown():
                await self._save_session_summary()
                if self.session:
                    try:
                        await self._send_live_text("Say a brief natural goodbye to the user.")
                    except Exception:
                        pass
                await asyncio.sleep(1.5)
                import os as _os
                _os._exit(0)
            asyncio.create_task(_do_shutdown())

        else:
            result = f"Unknown tool: {name}"

    except Exception as e:
        result = f"Tool '{name}' failed: {e}"
        traceback.print_exc()
        self.speak_error(name, e)
        try:  # o Grande Sábio investiga o código (só propõe; aplicar exige sua aprovação)
            from core.grande_sabio import note_failure

            note_failure(name, args, e, traceback.format_exc(), notify=self.ui.write_log)
        except Exception:  # noqa: BLE001 - registrar falha nunca pode quebrar a resposta
            pass

    if not self.ui.muted:
        self.ui.set_state("LISTENING")

    if isinstance(result, str) and re.match(r"(NÃO consegui|Failed to|Could not|Erro|Error)", result):
        try:
            from core.grande_sabio import note_failure

            note_failure(name, args, result, "", notify=self.ui.write_log)  # sem traceback: só registra
        except Exception:  # noqa: BLE001
            pass

    print(f"[JARVIS] 📤 {name} → {privacy.redact(str(result)[:80])}")
    return types.FunctionResponse(
        id=fc.id, name=name,
        response={"result": privacy.protect_result(result)}  # dados do PC chegam mascarados a um modelo da nuvem
    )
