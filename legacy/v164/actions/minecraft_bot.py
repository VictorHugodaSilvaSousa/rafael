"""Bot de Minecraft (mineflayer) que joga junto com o usuário, só em mundo dele.

* ``install``: ``npm install`` de mineflayer em ``~/.rafael/mcbot`` (com aprovação);
* ``start``: entra no mundo como jogador. Só aceita servidor na própria máquina ou na rede
  local (single-player aberto para a rede, servidor próprio). Servidor público é recusado:
  bot em servidor de terceiros costuma violar as regras e dar banimento;
* comandos (``come``, ``follow``, ``mine``, ``attack``, ``give``...) e os mesmos pelo chat do
  jogo (``!vem``, ``!minera ferro 10``), mas só do dono.

A versão do jogo é detectada na conexão (mineflayer cobre 1.8 até a versão que o
``minecraft-data`` instalado conhece; versões mais novas falham com mensagem clara).
"""
from __future__ import annotations

import collections
import ipaddress
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BOT_SOURCE = ROOT / "assets" / "mc_bot" / "bot.js"
BOT_DIR = Path.home() / ".rafael" / "mcbot"
PACKAGES = ("mineflayer@4.39.0", "mineflayer-pathfinder@2.4.5")  # versões conferidas no npm em 2026-11-12
INSTALL_TIMEOUT_S = 600
COMMANDS = {"stop", "come", "follow", "goto", "mine", "attack", "eat", "give", "say", "status", "quit", "collect",
            "companion", "scan"}
MAX_EVENTS = 60

_NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
_VERSION_RE = re.compile(r"^\d{1,2}(\.\d{1,2}){1,2}$")
_BLOCK_RE = re.compile(r"^\w{2,40}$")  # \w aceita acentos: "carvão", "minério"

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_events: collections.deque[dict[str, Any]] = collections.deque(maxlen=MAX_EVENTS)


def _fail(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "message": message, **extra}


def host_allowed(host: str) -> bool:
    """Só a própria máquina ou a rede local (IP literal privado ou 'localhost')."""
    host = (host or "").strip().lower()
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def _node() -> str | None:
    return shutil.which("node")


def _installed() -> bool:
    return (BOT_DIR / "node_modules" / "mineflayer").is_dir() and (BOT_DIR / "node_modules" / "mineflayer-pathfinder").is_dir()


def _running() -> bool:
    return _proc is not None and _proc.poll() is None


def _hints(events: list[dict[str, Any]]) -> list[str]:
    """Traduz falhas conhecidas de conexão em orientação para o usuário."""
    hints: list[str] = []
    text = " ".join(str(e.get("message") or e.get("reason") or "") for e in events if e.get("event") in {"error", "kicked", "end"})
    low = text.lower()
    if "not supported" in low:
        hints.append("Essa versão do Minecraft ainda não é suportada pelo mineflayer (cobre 1.8 até 26.1). Use uma "
                     "versão dentro dessa faixa ou espere a atualização da biblioteca.")
    if any(word in low for word in ("forge", "neoforge", "fml", "mod", "registry", "handshake")):
        hints.append("O mundo exige mods no cliente e o bot entra como cliente puro. Fabric e servidores que aceitam "
                     "cliente puro funcionam; Forge/NeoForge costumam recusar. Alternativa: servidor Fabric/Paper "
                     "com os mods só no servidor, ou use o copiloto de tela.")
    if "econnrefused" in low:
        hints.append("Ninguém atende nessa porta: abra o mundo para a rede local e confira a porta mostrada no chat.")
    return hints


def _read_events(proc: subprocess.Popen) -> None:
    assert proc.stdout is not None
    for line in proc.stdout:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            _events.append(event)


def _install() -> dict[str, Any]:
    npm = shutil.which("npm")
    if not _node() or not npm:
        return _fail("Node.js (22 ou mais novo) não está instalado. Instale em nodejs.org e tente de novo.")
    BOT_DIR.mkdir(parents=True, exist_ok=True)
    if not (BOT_DIR / "package.json").is_file():
        (BOT_DIR / "package.json").write_text(json.dumps({"name": "rafael-mcbot", "private": True}), encoding="utf-8")
    try:
        done = subprocess.run([npm, "install", *PACKAGES, "--no-audit", "--no-fund"], cwd=BOT_DIR, capture_output=True,
                              text=True, timeout=INSTALL_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _fail(f"Instalação falhou: {type(exc).__name__}")
    if done.returncode != 0:
        return _fail("npm install falhou.", detail=(done.stderr or done.stdout)[-400:])
    return {"ok": True, "message": "Bot instalado (mineflayer). Abra o mundo para a rede local e use start."}


def _start(p: dict[str, Any]) -> dict[str, Any]:
    global _proc
    if not _node():
        return _fail("Node.js não encontrado.")
    if not _installed():
        return _fail("Bot não instalado. Peça install primeiro.")
    host = str(p.get("host") or "127.0.0.1").strip()
    if not host_allowed(host):
        return _fail("Só entro em mundo seu: use 127.0.0.1 ou o IP da sua rede local. Servidor público não.")
    try:
        port = int(p.get("port") or 25565)
    except (TypeError, ValueError):
        return _fail("Porta inválida.")
    owner = str(p.get("owner") or "").strip()
    name = str(p.get("name") or "Rafael").strip()
    version = str(p.get("version") or "").strip()
    if not 1 <= port <= 65535:
        return _fail("Porta inválida.")
    if not _NAME_RE.match(owner):
        return _fail("Diga seu nome de jogador no Minecraft (owner): só você manda no bot.")
    if not _NAME_RE.match(name):
        return _fail("Nome do bot inválido (3 a 16 letras, números ou _).")
    if version and not _VERSION_RE.match(version):
        return _fail("Versão inválida. Exemplo: 1.21.4. Deixe vazio para detectar sozinho.")
    with _lock:
        if _running():
            return _fail("O bot já está no jogo. Use stop antes.")
        shutil.copyfile(BOT_SOURCE, BOT_DIR / "bot.js")
        env = {**os.environ, "RAFAEL_MC_HOST": host, "RAFAEL_MC_PORT": str(port), "RAFAEL_MC_NAME": name,
               "RAFAEL_MC_OWNER": owner, "RAFAEL_MC_VERSION": version}
        _events.clear()
        try:
            _proc = subprocess.Popen([_node() or "node", "bot.js"], cwd=BOT_DIR, env=env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        except OSError as exc:
            return _fail(f"Não consegui iniciar o bot: {exc}")
        threading.Thread(target=_read_events, args=(_proc,), daemon=True, name="rafael-mcbot-events").start()
    return {"ok": True, "message": f"Bot entrando em {host}:{port}. Veja os eventos com events em alguns segundos."}


def _send(cmd: str, args: dict[str, Any]) -> dict[str, Any]:
    if cmd not in COMMANDS:
        return _fail(f"Comando desconhecido. Opções: {', '.join(sorted(COMMANDS))}.")
    if not _running() or _proc is None or _proc.stdin is None:
        return _fail("O bot não está no jogo. Use start.")
    clean: dict[str, Any] = {}
    if cmd == "goto":
        try:
            clean = {axis: int(args[axis]) for axis in ("x", "y", "z")}
        except (KeyError, TypeError, ValueError):
            return _fail("goto precisa de x, y e z (números).")
    elif cmd == "mine":
        block = str(args.get("block") or "").strip().lower()
        if not _BLOCK_RE.match(block):
            return _fail("Diga o bloco em inglês do jogo, ex: iron_ore, oak_log, diamond_ore.")
        clean = {"block": block, "count": max(1, min(int(args.get("count") or 8), 64))}
    elif cmd == "give":
        item = str(args.get("item") or "").strip().lower()
        if not _BLOCK_RE.match(item):
            return _fail("Diga o item (nome do jogo em inglês).")
        clean = {"item": item, "count": max(0, min(int(args.get("count") or 0), 2304))}
    elif cmd == "collect":
        clean = {"radius": max(4, min(int(args.get("radius") or 16), 32))}
    elif cmd == "say":
        clean = {"text": str(args.get("text") or "")[:200]}
    try:
        _proc.stdin.write(json.dumps({"cmd": cmd, "args": clean}) + "\n")
        _proc.stdin.flush()
    except OSError:
        return _fail("O bot saiu do jogo.")
    return {"ok": True, "message": f"Comando {cmd} enviado. Confirme o resultado com events/status."}


def _stop() -> dict[str, Any]:
    global _proc
    with _lock:
        if not _running() or _proc is None:
            _proc = None
            return {"ok": True, "message": "O bot não estava no jogo."}
        try:
            if _proc.stdin:
                _proc.stdin.write(json.dumps({"cmd": "quit", "args": {}}) + "\n")
                _proc.stdin.flush()
            _proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            _proc.kill()
        _proc = None
    return {"ok": True, "message": "Bot saiu do jogo."}


def minecraft_bot(parameters: dict | None = None, player=None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "info").strip().lower()
    if action == "info":
        return {"ok": True, "node": bool(_node()), "installed": _installed(), "running": _running(),
                "recent_events": list(_events)[-5:]}
    if action == "install":
        return _install()
    if action == "start":
        return _start(p)
    if action == "events":
        events = list(_events)[-15:]
        return {"ok": True, "running": _running(), "events": events, "hints": _hints(events)}
    if action == "stop":
        return _stop()
    if action in COMMANDS:
        try:
            return _send(action, p)
        except (TypeError, ValueError):
            return _fail("Número inválido nos parâmetros.")
    return _fail("Ação inválida. Veja a descrição de minecraft_bot.")


DECLARATION = {
    "name": "minecraft_bot",
    "description": "Bot que joga Minecraft junto com o usuário, só em mundo dele (127.0.0.1 ou rede local; single-player "
                   "precisa estar aberto para a rede). Qualquer versão suportada, detectada sozinha. Fluxo: info, "
                   "install (1ª vez), start (owner = nome do jogador no Minecraft, port = porta mostrada ao abrir para "
                   "a rede, version opcional), depois comandos: come (vir até o jogador), follow, goto (x,y,z), mine "
                   "(block em inglês como iron_ore, count), attack (defender de monstros), eat, give (item, count), say "
                   "(text), collect (pega itens soltos), companion (jogar junto: segue, luta, come, pega drops), scan (o que há ao redor), status, stop (para a tarefa), quit. events mostra o que o bot reportou. Só diga que o bot "
                   "fez algo quando events/status confirmar. No chat do jogo o dono usa !vem, !segue, !minera, !ataca, "
                   "!da, !come, !pega, !companheiro, !olha, !para, !status.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "info | install | start | events | come | follow | goto | mine | "
                                                    "attack | eat | give | say | collect | companion | scan | status | stop | quit"},
        "host": {"type": "STRING", "description": "127.0.0.1 ou IP da rede local"},
        "port": {"type": "INTEGER", "description": "Porta do mundo (start)"},
        "owner": {"type": "STRING", "description": "Nome do jogador dono (start)"},
        "name": {"type": "STRING", "description": "Nome do bot no jogo (padrão Rafael)"},
        "version": {"type": "STRING", "description": "Versão do Minecraft, ex 1.21.4 (vazio = detectar)"},
        "block": {"type": "STRING", "description": "Bloco para minerar"},
        "item": {"type": "STRING", "description": "Item para dar ao jogador"},
        "count": {"type": "INTEGER", "description": "Quantidade"},
        "x": {"type": "INTEGER"}, "y": {"type": "INTEGER"}, "z": {"type": "INTEGER"},
        "text": {"type": "STRING", "description": "Texto para falar no chat do jogo"}},
        "required": ["action"]},
}
