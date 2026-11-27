"""O que está tocando agora (título, artista, estado, posição) lido da sessão de mídia do Windows.

Só leitura e local: pergunta ao Windows (System Media Transport Controls) pelo mesmo dado que aparece no painel de volume.
Funciona com Spotify, navegador, VLC etc. Usa um PowerShell fixo (nenhum texto da pessoa entra no comando) e devolve
vazio se o Windows não tiver sessão de mídia.
"""
from __future__ import annotations

import json
import subprocess
import sys
from typing import Callable

SCRIPT = r"""
$ErrorActionPreference='Stop'
try {
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Await($op,$t){$task=$asTask.MakeGenericMethod($t).Invoke($null,@($op));$task.Wait(-1)|Out-Null;$task.Result}
$m=Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$s=$m.GetCurrentSession()
if($s){
$p=Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
$i=$s.GetPlaybackInfo();$t=$s.GetTimelineProperties()
@{app=[string]$s.SourceAppUserModelId;title=[string]$p.Title;artist=[string]$p.Artist;status=[string]$i.PlaybackStatus;pos=[double]$t.Position.TotalSeconds;end=[double]$t.EndTime.TotalSeconds}|ConvertTo-Json -Compress
}else{'{}'}
}catch{'{}'}
"""

Runner = Callable[[], str]


def _run_powershell() -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", SCRIPT],
                          capture_output=True, text=True, timeout=8, creationflags=flags, encoding="utf-8", errors="ignore")
    return done.stdout


def current(runner: Runner | None = None) -> dict:
    """{playing, title, artist, app, position, duration} ou {} se nada toca. Nunca levanta erro."""
    if runner is None and sys.platform != "win32":
        return {}
    try:
        data = json.loads((runner or _run_powershell)().strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return {}
    if not isinstance(data, dict) or not data.get("title"):
        return {}
    end = float(data.get("end") or 0)
    app = str(data.get("app") or "").lower().replace(".exe", "").split("!")[0].split(".")[-1]
    return {"playing": str(data.get("status")) == "Playing", "title": str(data["title"])[:120], "artist": str(data.get("artist") or "")[:80],
            "app": app, "position": max(0.0, float(data.get("pos") or 0)) if end > 0 else 0.0, "duration": end if end > 0 else 0.0}



CONTROL_SCRIPT = r"""
$ErrorActionPreference='Stop'
try {
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Await($op,$t){$task=$asTask.MakeGenericMethod($t).Invoke($null,@($op));$task.Wait(-1)|Out-Null;$task.Result}
$m=Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$s=$m.GetCurrentSession()
if(-not $s){ '{"ok":false,"how":"nada tocando"}'; return }
$t=$s.GetTimelineProperties(); $pos=$t.Position.TotalSeconds; $end=$t.EndTime.TotalSeconds
$c=$s.GetPlaybackInfo().Controls
$canSeek=($c.IsPlaybackPositionEnabled -and $end -gt 1)
function SeekTo($sec){ $ticks=[long]($sec*10000000); Await ($s.TryChangePlaybackPositionAsync($ticks)) ([bool]) }
$ok=$false; $how=''
switch ('__ACTION__') {
  'seek' { if($canSeek){ $ok=SeekTo ([math]::Max(0,[math]::Min($end-1,$pos+(__DELTA__)))); $how='seek' } else { $how='este player nao permite avancar ou voltar' } }
  'prev' { if($canSeek -and ($pos -gt 3 -or -not $c.IsPreviousEnabled)){ $ok=SeekTo 0; $how='voltou ao inicio' } else { $ok=Await ($s.TrySkipPreviousAsync()) ([bool]); $how='faixa anterior' } }
  'next' { $ok=Await ($s.TrySkipNextAsync()) ([bool]); $how='proxima faixa' }
}
(@{ok=[bool]$ok;how=$how}|ConvertTo-Json -Compress)
}catch{ '{"ok":false,"how":"erro ao falar com o player"}' }
"""

CONTROL_ACTIONS = {"seek_back": ("seek", -10), "seek_fwd": ("seek", 10), "prev": ("prev", 0), "next": ("next", 0)}


def _run_control(script: str) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                          capture_output=True, text=True, timeout=10, creationflags=flags, encoding="utf-8", errors="ignore")
    return done.stdout


def control(action: str, runner: Callable[[str], str] | None = None) -> dict:
    """Volta/avança/pula pelo controle de mídia do Windows (de verdade, não só tecla). {ok, how}. Números validados: nada vira comando."""
    if action not in CONTROL_ACTIONS:
        return {"ok": False, "how": "ação desconhecida"}
    if runner is None and sys.platform != "win32":
        return {"ok": False, "how": "só no Windows"}
    kind, delta = CONTROL_ACTIONS[action]
    script = CONTROL_SCRIPT.replace("__ACTION__", kind).replace("__DELTA__", str(int(max(-300, min(300, delta)))))
    try:
        data = json.loads((runner or _run_control)(script).strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return {"ok": False, "how": "sem resposta do player"}
    return {"ok": bool(data.get("ok")), "how": str(data.get("how") or "")}


def clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"
