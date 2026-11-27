"""Rafael no celular Android: abre aplicativos, links, discador, alarmes, mídia e volume, pelo ADB (depuração USB ou Wi-Fi).

Como funciona: o PC fala com o celular pelo ``adb`` (ferramenta oficial do Android). Nada é instalado no celular. Você precisa:
1. ativar "Opções do desenvolvedor" e "Depuração USB" (ou "Depuração sem fio") no celular;
2. ligar o cabo (ou parear) e tocar em "Permitir" na pergunta que aparece no celular;
3. ter o ``adb`` (pacote "platform-tools" do Android; o Rafael o procura no PATH e nas pastas comuns).

Limites de segurança (por código):
* tudo que muda o celular passa pela aprovação humana (``human_approval``); ler status e listar aparelhos é livre;
* o Rafael NUNCA digita PIN, desbloqueia, toca em botões da tela nem lê notificações ou mensagens: só abre, aciona intenções e teclas de mídia;
* ligar e enviar SMS só abrem o discador e o editor já preenchidos: quem toca em "ligar" ou "enviar" é você;
* print da tela do celular só com aprovação a cada vez e fica numa pasta local (nunca vai para a nuvem);
* nada vai para a shell do celular sem validação: pacote, número, URL e horários são conferidos e o texto é citado com aspas seguras.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

Runner = Callable[[list[str], float, bool], "tuple[int, Any, str]"]
SERIAL = re.compile(r"^[A-Za-z0-9._:\-]{3,64}$")
PACKAGE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-zA-Z0-9_]+)+$")
NUMBER = re.compile(r"^\+?[0-9]{3,15}$")
URL = re.compile(r"^https?://[^\s'\"`;|&<>]+$", re.I)

# nomes que a pessoa fala -> pacote. Se não estiver aqui, procura pelo nome entre os apps instalados.
APPS: dict[str, str] = {
    "whatsapp": "com.whatsapp", "zap": "com.whatsapp", "instagram": "com.instagram.android", "youtube": "com.google.android.youtube",
    "chrome": "com.android.chrome", "google": "com.google.android.googlequicksearchbox", "maps": "com.google.android.apps.maps",
    "mapas": "com.google.android.apps.maps", "spotify": "com.spotify.music", "telegram": "org.telegram.messenger",
    "gmail": "com.google.android.gm", "fotos": "com.google.android.apps.photos", "galeria": "com.google.android.apps.photos",
    "camera": "com.android.camera", "calculadora": "com.google.android.calculator", "relogio": "com.google.android.deskclock",
    "tiktok": "com.zhiliaoapp.musically", "facebook": "com.facebook.katana", "netflix": "com.netflix.mediaclient", "uber": "com.ubercab",
    "waze": "com.waze", "discord": "com.discord", "play store": "com.android.vending", "loja": "com.android.vending",
    "configuracoes": "com.android.settings", "ajustes": "com.android.settings", "contatos": "com.google.android.contacts",
    "telefone": "com.google.android.dialer", "mensagens": "com.google.android.apps.messaging", "drive": "com.google.android.apps.docs",
    "agenda": "com.google.android.calendar", "twitter": "com.twitter.android", "x": "com.twitter.android", "linkedin": "com.linkedin.android",
    "pinterest": "com.pinterest", "twitch": "tv.twitch.android.app", "kindle": "com.amazon.kindle", "duolingo": "com.duolingo",
}
KEYS = {"home": "KEYCODE_HOME", "voltar": "KEYCODE_BACK", "back": "KEYCODE_BACK", "recentes": "KEYCODE_APP_SWITCH", "recents": "KEYCODE_APP_SWITCH",
        "bloquear": "KEYCODE_POWER", "power": "KEYCODE_POWER", "acordar": "KEYCODE_WAKEUP"}
MEDIA = {"play_pause": "KEYCODE_MEDIA_PLAY_PAUSE", "tocar": "KEYCODE_MEDIA_PLAY_PAUSE", "pausar": "KEYCODE_MEDIA_PLAY_PAUSE",
         "proxima": "KEYCODE_MEDIA_NEXT", "next": "KEYCODE_MEDIA_NEXT", "anterior": "KEYCODE_MEDIA_PREVIOUS", "prev": "KEYCODE_MEDIA_PREVIOUS",
         "parar": "KEYCODE_MEDIA_STOP", "stop": "KEYCODE_MEDIA_STOP"}
VOLUME = {"mais": "KEYCODE_VOLUME_UP", "up": "KEYCODE_VOLUME_UP", "menos": "KEYCODE_VOLUME_DOWN", "down": "KEYCODE_VOLUME_DOWN", "mudo": "KEYCODE_VOLUME_MUTE",
          "mute": "KEYCODE_VOLUME_MUTE"}
# o que a liberação por tempo ("libere o celular por 30 minutos") cobre. Print da tela nunca entra.
GRANT_ACTIONS = frozenset({"open_app", "open_url", "dial", "sms", "alarm", "timer", "key", "media", "volume", "brightness", "wifi"})
READ_ACTIONS = frozenset({"devices", "status", "find_app"})
MAX_GRANT_MINUTES = 240
_grant = {"until": 0.0}
_lock = threading.Lock()


def plain(text: str) -> str:
    base = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(base.replace("-", " ").split())


def quote(text: str) -> str:
    """Aspas simples POSIX para a shell do celular: ``'`` dentro do texto vira ``'\\''``. Nada do texto escapa das aspas."""
    return "'" + str(text).replace("'", "'\\''") + "'"


# ----------------------------------------------------------------------------------------------- adb
def find_adb() -> str | None:
    found = shutil.which("adb")
    if found:
        return found
    home = Path.home()
    local = Path(__import__("os").environ.get("LOCALAPPDATA", str(home)))
    for candidate in (local / "Android" / "Sdk" / "platform-tools" / "adb.exe", home / "platform-tools" / "adb.exe",
                      home / "Downloads" / "platform-tools" / "adb.exe", Path("C:/platform-tools/adb.exe"), Path("C:/adb/adb.exe")):
        if candidate.is_file():
            return str(candidate)
    return None


def _run(cmd: list[str], timeout: float, binary: bool) -> tuple[int, Any, str]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=flags)  # lista de argumentos: nunca shell=True
    out = done.stdout if binary else done.stdout.decode("utf-8", errors="replace")
    return done.returncode, out, done.stderr.decode("utf-8", errors="replace")


class Phone:
    def __init__(self, runner: Runner | None = None, adb: str | None = None):
        self._runner, self._adb = runner or _run, adb

    @property
    def adb(self) -> str | None:
        return self._adb or find_adb()

    def _call(self, args: list[str], serial: str | None = None, timeout: float = 12.0, binary: bool = False) -> tuple[int, Any, str]:
        adb = self.adb
        if adb is None:
            return 127, "", "adb não encontrado"
        cmd = [adb, *(["-s", serial] if serial else []), *args]
        try:
            return self._runner(cmd, timeout, binary)
        except subprocess.TimeoutExpired:
            return 124, "", "o celular não respondeu a tempo"
        except OSError as exc:
            return 126, "", f"não consegui rodar o adb ({type(exc).__name__})"

    def shell(self, serial: str, command: str, timeout: float = 12.0) -> tuple[int, str]:
        rc, out, err = self._call(["shell", command], serial, timeout)
        return rc, (out or "") + (("\n" + err) if err and rc else "")

    def devices(self) -> list[dict[str, str]]:
        rc, out, _ = self._call(["devices", "-l"], timeout=8)
        rows = []
        for line in str(out).splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and SERIAL.match(parts[0]):
                model = next((p.split(":", 1)[1] for p in parts[2:] if p.startswith("model:")), "")
                rows.append({"serial": parts[0], "state": parts[1], "model": model.replace("_", " ")})
        return rows

    def pick(self, serial: str | None = None) -> tuple[str | None, str]:
        """(serial, "") ou (None, motivo). Sem serial, só aceita se houver exatamente um aparelho autorizado."""
        if self.adb is None:
            return None, ("Não achei o adb no PC. Baixe o 'platform-tools' do Android (developer.android.com/tools/releases/platform-tools), "
                          "extraia em C:\\platform-tools e tente de novo.")
        found = self.devices()
        ready = [d for d in found if d["state"] == "device"]
        if serial:
            if not SERIAL.match(serial):
                return None, "Número de série inválido."
            return (serial, "") if any(d["serial"] == serial for d in ready) else (None, "Esse aparelho não está conectado e autorizado.")
        if len(ready) == 1:
            return ready[0]["serial"], ""
        if len(ready) > 1:
            return None, "Mais de um celular conectado: diga qual (serial): " + ", ".join(f"{d['serial']} ({d['model']})" for d in ready)
        if any(d["state"] == "unauthorized" for d in found):
            return None, "O celular está conectado, mas falta tocar em 'Permitir depuração USB' na tela dele."
        return None, ("Nenhum celular conectado. Ative 'Depuração USB' (Opções do desenvolvedor), ligue o cabo e toque em 'Permitir' no celular.")


# ----------------------------------------------------------------------------------------------- liberação por tempo
def grant(minutes: float) -> float:
    """Libera as ações do celular que não mostram nem enviam dados, por N minutos. Só o comando digitado pela pessoa chama isto."""
    seconds = max(1.0, min(float(minutes), MAX_GRANT_MINUTES)) * 60
    with _lock:
        _grant["until"] = time.monotonic() + seconds
    return seconds


def revoke() -> None:
    with _lock:
        _grant["until"] = 0.0


def remaining() -> float:
    with _lock:
        return max(0.0, _grant["until"] - time.monotonic())


def grant_allows(args: dict[str, Any]) -> bool:
    return remaining() > 0 and str(args.get("action", "")).strip().lower() in GRANT_ACTIONS


_GRANT = re.compile(r"\blibe(?:re|rar|ra)\b.{0,25}\b(?:celular|telefone|android)\b(?:.{0,10}?\bpor\s+(\d+(?:[.,]\d+)?)\s*(min\w*|h\b|hora\w*))?")
_REVOKE = re.compile(r"\b(?:revog\w*|tire|tira|cancel\w*)\b.{0,30}\b(?:libera\w*|permiss\w*)\b.{0,15}\b(?:celular|telefone)\b|\bnao libere o celular\b")


def parse_grant(text: str) -> tuple[str, float] | None:
    word = plain(text)
    if len(word) > 160:
        return None
    if _REVOKE.search(word):
        return ("revoke", 0.0)
    match = _GRANT.search(word)
    if match:
        amount = float(match.group(1).replace(",", ".")) if match.group(1) else 30.0
        return ("grant", amount * 60 if (match.group(2) or "").startswith("h") else amount)
    return None


# ----------------------------------------------------------------------------------------------- ações
def _fail(message: str) -> dict[str, Any]:
    return {"ok": False, "message": message}


def foreground_package(phone: Phone, serial: str) -> str:
    rc, out = phone.shell(serial, "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'")
    match = re.search(r"\s([a-zA-Z][\w.]*)/[\w.$]+", out)
    return match.group(1) if match else ""


def installed(phone: Phone, serial: str) -> list[str]:
    third = phone.shell(serial, "pm list packages -3")[1]
    system = phone.shell(serial, "pm list packages")[1]
    seen: list[str] = []
    for line in (third + "\n" + system).splitlines():
        name = line.strip().removeprefix("package:").strip()
        if PACKAGE.match(name) and name not in seen:
            seen.append(name)
    return seen


def resolve_app(phone: Phone, serial: str, name: str) -> tuple[str | None, list[str]]:
    """(pacote, candidatos). Nome conhecido vai direto; senão procura entre os instalados. Ambíguo devolve os candidatos para perguntar."""
    key = plain(name)
    if key in APPS:
        return APPS[key], []
    if PACKAGE.match(name.strip()):
        return name.strip(), []
    tokens = [t for t in re.split(r"\W+", key) if len(t) >= 3]
    if not tokens:
        return None, []
    matches = [p for p in installed(phone, serial) if all(t in p.lower() for t in tokens)]
    if len(matches) == 1:
        return matches[0], []
    return None, matches[:6]


def open_app(phone: Phone, serial: str, name: str) -> dict[str, Any]:
    package, candidates = resolve_app(phone, serial, name)
    if package is None:
        if candidates:
            return _fail("Achei vários apps parecidos: " + ", ".join(candidates) + ". Diga qual deles.")
        return _fail(f"Não achei o app '{name}' no celular. Diga o nome exato ou o pacote.")
    rc, out = phone.shell(serial, f"monkey -p {package} -c android.intent.category.LAUNCHER 1")
    if rc != 0 or "No activities found" in out or "monkey aborted" in out.lower():
        return _fail(f"NÃO consegui abrir {name} ({package}): o app não está instalado ou não tem tela inicial. Não diga que abriu.")
    time.sleep(0.8)
    front = foreground_package(phone, serial)
    if front == package:
        return {"ok": True, "package": package, "confirmed": True, "message": f"{name}: aberto no celular (confirmado: está na tela)."}
    return {"ok": True, "package": package, "confirmed": False,
            "message": f"{name}: mandei abrir no celular, mas não confirmei que está na tela (a tela pode estar bloqueada). Confira o celular."}


def status(phone: Phone, serial: str) -> dict[str, Any]:
    model = phone.shell(serial, "getprop ro.product.model")[1].strip()
    version = phone.shell(serial, "getprop ro.build.version.release")[1].strip()
    battery = phone.shell(serial, "dumpsys battery")[1]
    level = re.search(r"level:\s*(\d+)", battery)
    powered = "AC powered: true" in battery or "USB powered: true" in battery or "Wireless powered: true" in battery
    awake = "Awake" in phone.shell(serial, "dumpsys power | grep -E 'mWakefulness='")[1]
    return {"ok": True, "serial": serial, "model": model, "android": version, "battery": int(level.group(1)) if level else None, "charging": powered,
            "screen_on": awake, "message": f"{model or 'Celular'} (Android {version or '?'}): bateria {level.group(1) + '%' if level else '?'}"
                                          f"{', carregando' if powered else ''}, tela {'ligada' if awake else 'apagada'}."}


def valid_number(raw: str) -> str:
    digits = re.sub(r"[\s().-]", "", str(raw or ""))
    return digits if NUMBER.match(digits) else ""


def run_action(phone: Phone, action: str, p: dict[str, Any], save_dir: Path | None = None) -> dict[str, Any]:
    """Executa uma ação já aprovada. Todos os valores são validados antes de chegarem à shell do celular."""
    action = str(action or "status").strip().lower()
    if action == "devices":
        found = phone.devices()
        return {"ok": True, "devices": found, "adb": bool(phone.adb), "message": (", ".join(f"{d['model'] or d['serial']} ({d['state']})" for d in found)
                                                                              or "Nenhum celular conectado.") if phone.adb else phone.pick()[1]}
    serial, why = phone.pick(str(p.get("serial") or "") or None)
    if serial is None:
        return _fail(why)
    if action == "status":
        return status(phone, serial)
    if action == "find_app":
        package, candidates = resolve_app(phone, serial, str(p.get("app") or ""))
        return {"ok": bool(package), "package": package, "candidates": candidates, "message": package or ("Parecidos: " + ", ".join(candidates) if candidates else "Não achei.")}
    if action == "open_app":
        name = str(p.get("app") or p.get("name") or "").strip()
        return open_app(phone, serial, name) if name else _fail("Diga qual app abrir (app).")
    if action == "open_url":
        url = str(p.get("url") or "").strip()
        from core import privacy

        reason = privacy.url_block_reason(url) if URL.match(url) else "endereço inválido (use http ou https, sem espaços nem aspas)"
        if reason:
            return _fail(f"Não abri o link: {reason}.")
        rc, out = phone.shell(serial, f"am start -a android.intent.action.VIEW -d {quote(url)}")
        return {"ok": rc == 0 and "Error" not in out, "message": "Link aberto no celular." if rc == 0 and "Error" not in out else f"Não consegui abrir o link: {out.strip()[:120]}"}
    if action == "dial":
        number = valid_number(p.get("number") or "")
        if not number:
            return _fail("Número inválido (só dígitos e +).")
        rc, out = phone.shell(serial, f"am start -a android.intent.action.DIAL -d {quote('tel:' + number)}")
        return {"ok": rc == 0, "message": f"Abri o discador com {number}. Toque em ligar no celular." if rc == 0 else "Não consegui abrir o discador."}
    if action == "sms":
        number = valid_number(p.get("number") or "")
        text = " ".join(str(p.get("text") or "").split())[:300]
        if not number or not text:
            return _fail("Preciso do número e do texto da mensagem.")
        rc, out = phone.shell(serial, f"am start -a android.intent.action.SENDTO -d {quote('smsto:' + number)} --es sms_body {quote(text)}")
        return {"ok": rc == 0, "message": "Abri o editor de SMS já preenchido. Toque em enviar no celular." if rc == 0 else "Não consegui abrir o editor de SMS."}
    if action == "alarm":
        try:
            hour, minute = int(p.get("hour")), int(p.get("minute", 0))
        except (TypeError, ValueError):
            return _fail("Diga a hora (hour) e os minutos (minute).")
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return _fail("Hora ou minuto fora do intervalo.")
        label = " ".join(str(p.get("text") or "Rafael").split())[:40]
        rc, _ = phone.shell(serial, f"am start -a android.intent.action.SET_ALARM --ei android.intent.extra.alarm.HOUR {hour} "
                                    f"--ei android.intent.extra.alarm.MINUTES {minute} --es android.intent.extra.alarm.MESSAGE {quote(label)} "
                                    "--ez android.intent.extra.alarm.SKIP_UI true")
        return {"ok": rc == 0, "message": f"Alarme das {hour:02d}:{minute:02d} criado." if rc == 0 else "Não consegui criar o alarme."}
    if action == "timer":
        try:
            seconds = int(p.get("seconds") or int(float(p.get("minutes") or 0) * 60))
        except (TypeError, ValueError):
            return _fail("Diga a duração (seconds ou minutes).")
        if not 1 <= seconds <= 86400:
            return _fail("Duração fora do intervalo (1 s a 24 h).")
        rc, _ = phone.shell(serial, f"am start -a android.intent.action.SET_TIMER --ei android.intent.extra.alarm.LENGTH {seconds} --ez android.intent.extra.alarm.SKIP_UI true")
        return {"ok": rc == 0, "message": f"Timer de {seconds // 60} min {seconds % 60} s iniciado." if rc == 0 else "Não consegui iniciar o timer."}
    table = {"key": KEYS, "media": MEDIA, "volume": VOLUME}.get(action)
    if table is not None:
        word = plain(str(p.get("key") or p.get("level") or p.get("what") or ""))
        code = table.get(word)
        if code is None:
            return _fail(f"{action}: use " + ", ".join(sorted(table)) + ".")
        repeat = max(1, min(int(p.get("times") or 1), 10)) if action == "volume" else 1
        for _ in range(repeat):
            phone.shell(serial, f"input keyevent {code}")
        return {"ok": True, "message": f"Enviei {word} ao celular."}
    if action == "brightness":
        try:
            level = max(0, min(100, int(p.get("level"))))
        except (TypeError, ValueError):
            return _fail("Diga o brilho de 0 a 100 (level).")
        phone.shell(serial, "settings put system screen_brightness_mode 0")
        rc, _ = phone.shell(serial, f"settings put system screen_brightness {round(level * 255 / 100)}")
        return {"ok": rc == 0, "message": f"Brilho em {level}%."}
    if action == "wifi":
        on = str(p.get("state") or p.get("level") or "").lower() in {"on", "ligar", "ligado", "true", "1"}
        rc, _ = phone.shell(serial, f"svc wifi {'enable' if on else 'disable'}")
        return {"ok": rc == 0, "message": f"Wi-Fi do celular {'ligado' if on else 'desligado'}."}
    if action == "screenshot":
        rc, data, err = phone._call(["exec-out", "screencap", "-p"], serial, 20.0, True)
        if rc != 0 or not data or not bytes(data[:8]).startswith(b"\x89PNG"):
            return _fail("Não consegui tirar o print do celular.")
        folder = Path(save_dir) if save_dir else Path.home() / "Documents" / "Rafael_Trabalho" / "saida"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"celular_{datetime.now():%Y%m%d_%H%M%S}.png"
        path.write_bytes(bytes(data))
        return {"ok": True, "path": str(path), "message": f"Print salvo em {path}. Fica só no seu PC."}
    return _fail("Ação: devices, status, open_app, find_app, open_url, dial, sms, alarm, timer, key, media, volume, brightness, wifi ou screenshot.")
