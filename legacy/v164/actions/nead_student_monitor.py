"""NEAD/IFB student monitoring for Rafael.

Primary path: Moodle Web Services when a token is explicitly configured.
Fallback: a dedicated Playwright browser profile, where the user logs in once.
No password is stored by this module. Audio/microphone code is untouched.

Actions:
  status | setup | scan | report | schedule_status | configure_daily
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import unicodedata
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urljoin, urlparse

try:
    import requests
except Exception:  # pragma: no cover
    requests = None

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None

BASE = Path(__file__).resolve().parent.parent
STATE_DIR = BASE / "memory" / "nead_monitor"
CONFIG_FILE = STATE_DIR / "config.json"
DB_FILE = STATE_DIR / "history.sqlite3"
PROFILE_DIR = STATE_DIR / "browser_profile"
LOGIN_URL = "https://nead.ifb.edu.br/login/index.php?loginredirect=1"
MOODLE_ROOT = "https://nead.ifb.edu.br"
DAILY_SCRIPT = BASE / "actions" / "nead_daily_runner.py"


def _now() -> int:
    return int(time.time())


def _load_config() -> dict[str, Any]:
    defaults = {
        "enabled": True,
        "url": MOODLE_ROOT,
        "analysis_time": "07:00",
        "alert_days": 7,
        "history_enabled": True,
        "browser_headless": True,
        "role_context": "auto",
        "mediator_role_keywords": ["mediador", "tutor", "teacher", "editingteacher", "coordinator", "coordenador"],
        "include_unknown_roles": False,
        "completion_enabled": True,
        "max_students_per_course": 120,
        "completion_workers": 4,
        "browser_access_fallback": False,
        "last_scan": None,
        "last_result": None,
    }
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            defaults.update(data)
    except (OSError, json.JSONDecodeError):
        pass
    return defaults


def _save_config(data: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_FILE)


def _db() -> sqlite3.Connection:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS scans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scanned_at INTEGER NOT NULL,
        source TEXT NOT NULL,
        payload TEXT NOT NULL
    )""")
    conn.commit()
    return conn


def _safe_url(url: str) -> str:
    value = str(url or MOODLE_ROOT).strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "nead.ifb.edu.br" or parsed.username or parsed.password:
        raise ValueError("O monitor só aceita HTTPS em nead.ifb.edu.br.")
    return value


def _api_token() -> str:
    # Never persist this token in skill/config JSON.
    return os.getenv("NEAD_MOODLE_TOKEN", "").strip()


def _api_call(function: str, **params: Any) -> Any:
    if requests is None:
        raise RuntimeError("requests não está instalado.")
    token = _api_token()
    if not token:
        raise RuntimeError("NEAD_MOODLE_TOKEN não configurado.")
    endpoint = MOODLE_ROOT + "/webservice/rest/server.php"
    payload = {"wstoken": token, "wsfunction": function, "moodlewsrestformat": "json", **params}
    response = requests.post(endpoint, data=payload, timeout=(5, 25))
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict) and data.get("exception"):
        raise RuntimeError(str(data.get("message") or data.get("errorcode") or "Erro Moodle Web Service"))
    return data


def _norm_role(value: object) -> str:
    return _clean(str(value or "")).lower()

def _course_roles(course: dict[str, Any]) -> set[str]:
    roles = course.get("roles") or []
    out = set()
    for role in roles if isinstance(roles, list) else []:
        if isinstance(role, dict):
            out.add(_norm_role(role.get("shortname") or role.get("name")))
        else:
            out.add(_norm_role(role))
    return {x for x in out if x}

def _is_mediator_course(course: dict[str, Any], keywords: list[str]) -> bool:
    roles = _course_roles(course)
    keys = {_norm_role(x) for x in keywords}
    return any(role in keys or any(key and key in role for key in keys) for role in roles)

def _is_student_role(role: object) -> bool:
    value = _norm_role(role)
    return value in {"student", "aluno"} or "student" in value or "aluno" in value

def _student_users(users: list[dict[str, Any]], include_unknown: bool = False) -> list[dict[str, Any]]:
    result = []
    for user in users:
        name = str(user.get("fullname") or "").strip()
        if not name:
            continue
        roles = user.get("roles") or []
        role_values = []
        for role in roles if isinstance(roles, list) else []:
            if isinstance(role, dict):
                role_values.append(role.get("shortname") or role.get("name"))
            else:
                role_values.append(role)
        if role_values and not any(_is_student_role(r) for r in role_values):
            continue
        if not role_values and not include_unknown:
            continue
        result.append({
            "id": int(user.get("id", 0) or 0),
            "name": name[:200],
            "roles": [str(r).strip() for r in role_values if str(r).strip()],
        })
    return [u for u in result if u["id"] > 0]

def _api_student_completion(course_id: int, user_id: int) -> dict[str, Any]:
    try:
        raw = _api_call(
            "core_completion_get_activities_completion_status",
            courseid=course_id,
            userid=user_id,
        )
        statuses = raw if isinstance(raw, list) else raw.get("statuses", []) if isinstance(raw, dict) else []
        normalized = []
        for item in statuses if isinstance(statuses, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                state = int(item.get("state", 0))
            except (TypeError, ValueError):
                state = 0
            normalized.append({
                "cmid": int(item.get("cmid", 0) or 0),
                "state": state,
                "timecompleted": item.get("timecompleted"),
            })
        return {"user_id": user_id, "statuses": normalized, "ok": True}
    except Exception as exc:
        return {"user_id": user_id, "statuses": [], "ok": False, "error": str(exc)[:240]}

def _api_scan() -> dict[str, Any]:
    cfg = _load_config()
    site = _api_call("core_webservice_get_site_info")
    courses = _api_call("core_enrol_get_users_courses", userid=int(site["userid"])) or []
    if not isinstance(courses, list):
        courses = []

    requested_context = _norm_role(cfg.get("role_context", "auto"))
    mediator_keys = [str(x) for x in (cfg.get("mediator_role_keywords") or [])]
    mediator_courses = [c for c in courses if isinstance(c, dict) and _is_mediator_course(c, mediator_keys)]
    if requested_context in {"mediator", "mediador"}:
        scoped_courses = mediator_courses
        context = "mediator"
    elif requested_context in {"student", "aluno"}:
        scoped_courses = courses
        context = "student"
    else:
        # Auto mode deliberately prefers the mediator scope when it exists, so
        # a dual-role account never mistakes its own student courses for a class.
        scoped_courses = mediator_courses if mediator_courses else courses
        context = "mediator" if mediator_courses else "student"

    result_courses: list[dict[str, Any]] = []
    max_students = max(1, min(int(cfg.get("max_students_per_course", 120) or 120), 500))
    workers = max(1, min(int(cfg.get("completion_workers", 4) or 4), 8))
    completion_enabled = bool(cfg.get("completion_enabled", True))

    for course in scoped_courses[:100]:
        cid = int(course.get("id", 0) or 0)
        if cid <= 0:
            continue
        item: dict[str, Any] = {
            "id": cid,
            "name": str(course.get("fullname") or course.get("shortname") or f"Curso {cid}"),
            "shortname": str(course.get("shortname", "")),
            "roles": sorted(_course_roles(course)),
            "monitor_context": context,
            "students": [],
            "activities": [],
            "completion": [],
            "access": [],
            "access_available": False,
        }
        try:
            users = _api_call("core_enrol_get_enrolled_users", courseid=cid) or []
            item["students"] = _student_users(
                users if isinstance(users, list) else [],
                include_unknown=bool(cfg.get("include_unknown_roles", False)),
            )[:max_students]
        except Exception as exc:
            item["student_error"] = str(exc)[:240]
        try:
            activity_raw = _api_call(
                "core_course_get_contents",
                courseid=cid,
            ) or []
            activities = []
            for section in activity_raw if isinstance(activity_raw, list) else []:
                for mod in section.get("modules", []) if isinstance(section, dict) else []:
                    if not isinstance(mod, dict) or not mod.get("id"):
                        continue
                    activities.append({
                        "id": int(mod.get("id", 0)),
                        "name": str(mod.get("name") or "").strip()[:250],
                        "modname": str(mod.get("modname") or ""),
                        "completion": mod.get("completion"),
                    })
            item["activities"] = activities
        except Exception:
            # Completion endpoint may still provide usable data.
            try:
                raw = _api_call(
                    "core_completion_get_activities_completion_status",
                    courseid=cid,
                    userid=int(site["userid"]),
                )
                item["activities"] = raw if isinstance(raw, list) else []
            except Exception:
                pass

        if completion_enabled and context == "mediator" and item["students"]:
            completions = []
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="nead") as pool:
                futures = {
                    pool.submit(_api_student_completion, cid, int(student["id"])): student
                    for student in item["students"]
                }
                for future in as_completed(futures):
                    data = future.result()
                    student = futures[future]
                    completions.append({
                        "user_id": student["id"],
                        "name": student["name"],
                        "statuses": data.get("statuses", []),
                        "ok": bool(data.get("ok")),
                        "error": data.get("error", ""),
                    })
            item["completion"] = sorted(completions, key=lambda x: x["name"].casefold())

        result_courses.append(item)

    return {
        "source": "moodle_api",
        "user": site.get("fullname") or site.get("username"),
        "userid": site.get("userid"),
        "monitor_context": context,
        "courses": result_courses,
        "capabilities": {
            "student_list": True,
            "completion": any(bool(c.get("completion")) for c in result_courses),
            "access_logs": False,
        },
    }

def _clean(text: str) -> str:
    value = unicodedata.normalize("NFKD", str(text or ""))
    value = "".join(c for c in value if not unicodedata.combining(c))
    return " ".join(value.split())


def _extract_course_links(html: str) -> list[dict[str, Any]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "html.parser")
    found: dict[int, dict[str, Any]] = {}
    for a in soup.select('a[href*="/course/view.php?id="]'):
        href = str(a.get("href", ""))
        match = re.search(r"[?&]id=(\d+)", href)
        if not match:
            continue
        cid = int(match.group(1))
        name = _clean(a.get_text(" ", strip=True))
        if cid and name and cid not in found:
            found[cid] = {"id": cid, "name": name[:300], "url": urljoin(MOODLE_ROOT, href)}
    return list(found.values())


def _table_rows(html: str) -> list[list[str]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "html.parser")
    rows: list[list[str]] = []
    for tr in soup.select("table tr"):
        cells = [_clean(x.get_text(" ", strip=True)) for x in tr.select("th,td")]
        if cells:
            rows.append(cells)
    return rows


def _extract_students(html: str) -> list[dict[str, Any]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "html.parser")
    students: dict[int, dict[str, Any]] = {}
    for a in soup.select('a[href*="/user/view.php?id="]'):
        href = str(a.get("href", ""))
        m = re.search(r"[?&]id=(\d+)", href)
        name = _clean(a.get_text(" ", strip=True))
        if m and name and len(name) > 2:
            uid = int(m.group(1))
            students.setdefault(uid, {"id": uid, "name": name[:200]})
    return list(students.values())


def _extract_activities(html: str) -> list[dict[str, Any]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "html.parser")
    activities: dict[int, dict[str, Any]] = {}
    for node in soup.select("li.activity"):
        link = node.select_one('a[href*="/mod/"]')
        if not link:
            continue
        href = str(link.get("href", ""))
        m = re.search(r"[?&]id=(\d+)", href)
        if not m:
            continue
        aid = int(m.group(1))
        name = _clean(link.get_text(" ", strip=True))
        if not name:
            continue
        text = _clean(node.get_text(" ", strip=True))
        activities[aid] = {"id": aid, "name": name[:250], "url": urljoin(MOODLE_ROOT, href), "text": text[:600]}
    return list(activities.values())


def _extract_last_access(html: str) -> list[dict[str, Any]]:
    """Best-effort extraction from Moodle log tables; exact columns vary by site."""
    rows = _table_rows(html)
    result: list[dict[str, Any]] = []
    if len(rows) < 2:
        return result
    header = [_clean(x).lower() for x in rows[0]]
    name_idx = next((i for i, x in enumerate(header) if "nome" in x or "name" in x or "usu" in x), None)
    date_idx = next((i for i, x in enumerate(header) if "hora" in x or "data" in x or "time" in x or "date" in x), None)
    if name_idx is None:
        return result
    for row in rows[1:201]:
        if name_idx >= len(row):
            continue
        name = row[name_idx]
        if not name or name.lower() in {"nome", "name"}:
            continue
        date_value = row[date_idx] if date_idx is not None and date_idx < len(row) else ""
        result.append({"name": name[:200], "last_access_text": date_value[:100]})
    return result


def _browser_scan() -> dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except Exception as exc:
        return {"ok": False, "error": f"Playwright indisponível: {type(exc).__name__}. Execute a configuração do navegador primeiro."}

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    courses: list[dict[str, Any]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            str(PROFILE_DIR), headless=bool(_load_config().get("browser_headless", True)),
            viewport={"width": 1440, "height": 900},
            locale="pt-BR",
        )
        page = browser.pages[0] if browser.pages else browser.new_page()
        try:
            page.goto(MOODLE_ROOT + "/my/", wait_until="domcontentloaded", timeout=30000)
            if "/login/" in page.url or "login" in (page.title() or "").lower():
                browser.close()
                return {"ok": False, "setup_required": True, "login_url": LOGIN_URL,
                        "error": "Sessão do NEAD ainda não está autenticada no perfil do monitor."}
            dashboard = page.content()
            course_links = _extract_course_links(dashboard)
            for course in course_links[:100]:
                item = dict(course)
                try:
                    page.goto(course["url"], wait_until="domcontentloaded", timeout=30000)
                    html = page.content()
                    item["students"] = _extract_students(html)
                    item["activities"] = _extract_activities(html)
                    # Progress report is permission-sensitive; if available, capture it.
                    progress_url = f"{MOODLE_ROOT}/report/progress/index.php?course={course['id']}"
                    page.goto(progress_url, wait_until="domcontentloaded", timeout=25000)
                    progress_html = page.content()
                    item["progress_rows"] = _table_rows(progress_html)[:202]
                    # Logs are also permission-sensitive. Capture only visible log rows.
                    log_url = f"{MOODLE_ROOT}/report/log/index.php?course={course['id']}&perpage=100"
                    page.goto(log_url, wait_until="domcontentloaded", timeout=25000)
                    item["access"] = _extract_last_access(page.content())
                except PlaywrightTimeout:
                    item["error"] = "Tempo esgotado ao consultar esta disciplina."
                except Exception as exc:
                    item["error"] = f"{type(exc).__name__}: {exc}"[:300]
                courses.append(item)
        finally:
            browser.close()
    return {"ok": True, "source": "browser", "courses": courses}


def _save_snapshot(result: dict[str, Any]) -> None:
    if not _load_config().get("history_enabled", True):
        return
    conn = _db()
    try:
        conn.execute("INSERT INTO scans(scanned_at, source, payload) VALUES (?, ?, ?)",
                     (_now(), str(result.get("source", "unknown")), json.dumps(result, ensure_ascii=False)))
        # Keep roughly one year of daily/periodic history without growing forever.
        cutoff = _now() - 370 * 86400
        conn.execute("DELETE FROM scans WHERE scanned_at < ?", (cutoff,))
        conn.commit()
    finally:
        conn.close()


def _completion_metrics(course: dict[str, Any]) -> list[dict[str, Any]]:
    metrics = []
    for item in course.get("completion") or []:
        if not isinstance(item, dict):
            continue
        statuses = item.get("statuses") or []
        pending = 0
        completed = 0
        for status in statuses if isinstance(statuses, list) else []:
            try:
                state = int(status.get("state", 0)) if isinstance(status, dict) else 0
            except (TypeError, ValueError):
                state = 0
            if state <= 0:
                pending += 1
            else:
                completed += 1
        total = pending + completed
        metrics.append({
            "user_id": int(item.get("user_id", 0) or 0),
            "name": str(item.get("name") or "").strip(),
            "pending_activities": pending,
            "completed_activities": completed,
            "activity_total": total,
            "completion_pct": round((completed / total) * 100, 1) if total else None,
            "completion_available": bool(item.get("ok")),
        })
    return metrics

def _risk_for_course(course: dict[str, Any], alert_days: int = 7) -> dict[str, Any]:
    students = course.get("students") or []
    completion = _completion_metrics(course)
    pending_students = [x for x in completion if x.get("pending_activities", 0) > 0]
    incomplete_known = sum(1 for x in completion if x.get("completion_available"))
    access = course.get("access") or []
    access_available = bool(course.get("access_available")) or bool(access)
    level = "NORMAL"

    if pending_students:
        if any(int(x.get("pending_activities", 0)) >= 3 for x in pending_students):
            level = "RISCO"
        elif len(pending_students) >= max(3, int(max(1, len(students)) * 0.20)):
            level = "RISCO"
        else:
            level = "ATENÇÃO"

    inactive = None
    if access_available and students:
        access_names = {
            _clean(x.get("name", "")).lower()
            for x in access if isinstance(x, dict)
        }
        inactive = max(0, len(students) - len(access_names))

    return {
        "level": level,
        "students": len(students),
        "access_records": len({
            _clean(x.get("name", "")).lower()
            for x in access if isinstance(x, dict)
        }),
        "inactive_estimate": inactive,
        "pending_students": len(pending_students),
        "completion_checked": incomplete_known,
        "completion_available": bool(completion),
        "access_available": access_available,
        "alert_days": alert_days,
    }

def _summary(result: dict[str, Any]) -> dict[str, Any]:
    courses = result.get("courses") or []
    reports = []
    totals = {
        "courses": len(courses),
        "students": 0,
        "activities": 0,
        "access_records": 0,
        "completion_checked": 0,
        "pending_students": 0,
    }
    for course in courses:
        risk = _risk_for_course(course, int(_load_config().get("alert_days", 7)))
        metrics = _completion_metrics(course)
        totals["students"] += risk["students"]
        totals["activities"] += len(course.get("activities") or [])
        totals["access_records"] += risk["access_records"]
        totals["completion_checked"] += risk["completion_checked"]
        totals["pending_students"] += risk["pending_students"]
        reports.append({
            "course": course.get("name"),
            "risk": risk,
            "students": (course.get("students") or [])[:200],
            "activities": (course.get("activities") or [])[:200],
            "completion": metrics[:200],
        })
    return {"totals": totals, "courses": reports}

def _format_report(result: dict[str, Any]) -> str:
    summary = _summary(result)
    t = summary["totals"]
    lines = [
        "📊 NEAD — MONITORAMENTO",
        f"Disciplinas: {t['courses']} | Alunos: {t['students']} | Atividades: {t['activities']}",
        f"Conclusão individual verificada: {t['completion_checked']} | Alunos com pendências: {t['pending_students']}",
    ]
    if not t["access_records"]:
        lines.append("ℹ️ Último acesso: não disponível pela API atual; não foi feita inferência de ausência.")
    lines.append("")
    for item in summary["courses"]:
        r = item["risk"]
        lines.append(
            f"📚 {item['course']}: {r['level']} — {r['students']} alunos, "
            f"{len(item['activities'])} atividades"
        )
        if r["pending_students"]:
            lines.append(f"   • {r['pending_students']} aluno(s) com pelo menos uma atividade pendente")
        if r["inactive_estimate"] is not None:
            lines.append(f"   • possível ausência de acesso na amostra: {r['inactive_estimate']}")
        if r["completion_available"]:
            for student in item["completion"]:
                if student.get("pending_activities", 0) > 0:
                    lines.append(
                        f"   • {student['name']}: {student['pending_activities']} pendente(s), "
                        f"{student['completion_pct'] if student['completion_pct'] is not None else '?'}% concluído"
                    )
    return "\n".join(lines)

def _setup_browser(wait_seconds: int = 180) -> dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        return {"ok": False, "error": f"Playwright não instalado: {type(exc).__name__}"}
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(str(PROFILE_DIR), headless=False, viewport={"width": 1440, "height": 900}, locale="pt-BR")
        page = browser.pages[0] if browser.pages else browser.new_page()
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
        deadline = time.time() + max(30, min(int(wait_seconds), 600))
        while time.time() < deadline:
            if "/login/" not in page.url:
                browser.close()
                return {"ok": True, "authenticated": True, "profile": str(PROFILE_DIR)}
            time.sleep(2)
        browser.close()
    return {"ok": False, "authenticated": False, "profile": str(PROFILE_DIR), "message": "Login não concluído dentro do tempo limite."}


def _schedule_windows(hour: int, minute: int) -> dict[str, Any]:
    task = "Rafael_NEAD_Monitor"
    runner = str(DailyRunnerPath())
    python_exe = sys.executable
    cmd = ["schtasks", "/Create", "/SC", "DAILY", "/ST", f"{hour:02d}:{minute:02d}", "/TN", task,
           "/TR", f'"{python_exe}" "{runner}" --scheduled', "/F"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        return {"ok": proc.returncode == 0, "task": task, "stdout": proc.stdout[-1000:], "stderr": proc.stderr[-1000:]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def DailyRunnerPath() -> Path:
    return DAILY_SCRIPT


def nead_student_monitor(parameters: dict | None = None, player=None, speak=None, **_kwargs) -> str:
    p = parameters or {}
    action = str(p.get("action", "status") or "status").strip().lower()
    cfg = _load_config()
    if action == "status":
        token = bool(_api_token())
        return json.dumps({"ok": True, "enabled": cfg.get("enabled", True), "api_configured": token,
                           "browser_profile": str(PROFILE_DIR), "profile_exists": PROFILE_DIR.exists(),
                           "last_scan": cfg.get("last_scan"), "last_result": cfg.get("last_result"),
                           "daily_time": cfg.get("analysis_time", "07:00")}, ensure_ascii=False, indent=2)
    if action == "setup":
        return json.dumps(_setup_browser(int(p.get("wait_seconds", 180) or 180)), ensure_ascii=False, indent=2)
    if action in {"configure", "configure_daily"}:
        when = str(p.get("time", cfg.get("analysis_time", "07:00")))
        m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", when)
        if not m:
            return "Horário inválido. Use HH:MM."
        cfg["analysis_time"] = when
        cfg["enabled"] = True
        _save_config(cfg)
        if os.name == "nt" and bool(p.get("register_os_task", True)):
            scheduled = _schedule_windows(int(m.group(1)), int(m.group(2)))
        else:
            scheduled = {"ok": False, "message": "Agendamento do Windows só é registrado no Windows."}
        return json.dumps({"ok": True, "config": cfg, "scheduled": scheduled}, ensure_ascii=False, indent=2)
    if action in {"scan", "analyze", "report"}:
        try:
            if _api_token():
                result = _api_scan()
            else:
                result = _browser_scan()
            if not result.get("ok", True):
                return json.dumps(result, ensure_ascii=False, indent=2)
            result["ok"] = True
            result["scanned_at"] = _now()
            result["summary"] = _summary(result)
            _save_snapshot(result)
            cfg["last_scan"] = result["scanned_at"]
            cfg["last_result"] = {"ok": True, "source": result.get("source"), "courses": len(result.get("courses") or [])}
            _save_config(cfg)
            if action == "report":
                return _format_report(result)
            return json.dumps(result, ensure_ascii=False, indent=2)[:30000]
        except Exception as exc:
            cfg["last_result"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]}
            _save_config(cfg)
            return json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False, indent=2)
    if action == "history":
        conn = _db()
        try:
            rows = conn.execute("SELECT scanned_at, source, payload FROM scans ORDER BY id DESC LIMIT ?", (max(1, min(int(p.get("limit", 10) or 10), 50)),)).fetchall()
        finally:
            conn.close()
        return json.dumps([{"scanned_at": r[0], "source": r[1], "courses": len((json.loads(r[2]).get("courses") or []))} for r in rows], ensure_ascii=False, indent=2)
    return "Ação NEAD inválida. Use status, setup, scan, report, history ou configure_daily."


__all__ = ["nead_student_monitor"]
