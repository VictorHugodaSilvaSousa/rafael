"""Fala offline com a voz do Windows (System.Speech), sem dependência Python.

Um único PowerShell fica aberto lendo uma frase por linha do stdin: o texto nunca entra
na linha de comando (sem injeção) e não há custo de abrir um processo a cada resposta.
``stop()`` corta a fala na hora (o processo é encerrado e reaberto na próxima frase).
"""
from __future__ import annotations

import re
import subprocess
import sys
import threading
import time

_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$all = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq '__CULTURE__' }
$v = $all | Where-Object { '__HINT__' -ne '' -and $_.VoiceInfo.Name -like '*__HINT__*' } | Select-Object -First 1
if (-not $v) { $v = $all | Select-Object -First 1 }
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$s.Rate = __RATE__
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
while (($line = [Console]::In.ReadLine()) -ne $null) {
  if (-not $line.Trim()) { continue }
  if ('__PITCH__' -eq '+0st' -and '__VOLUME__' -eq '100') { $s.Speak($line) }
  else {
    $safe = [System.Security.SecurityElement]::Escape($line)
    $s.SpeakSsml("<speak version='1.0' xml:lang='__CULTURE__' xmlns='http://www.w3.org/2001/10/synthesis'><prosody pitch='__PITCH__' volume='__VOLUME__'>" + $safe + "</prosody></speak>")
  }
}
"""

# Vozes "OneCore" do Windows 10/11 (as mesmas das Configurações de Fala: Maria, Daniel...). Aceitam tom e ritmo
# de verdade e permitem vozes masculinas e femininas. O texto entra só pelo stdin; o áudio vai para um WAV
# temporário tocado pelo próprio PowerShell.
_ONECORE_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.DataReader,Windows.Storage.Streams,ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); [void]$task.Wait(-1); $task.Result }
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -eq '__CULTURE__' -and ('__HINT__' -eq '' -or $_.DisplayName -like '*__HINT__*') } | Select-Object -First 1
if (-not $voice) { $voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -eq '__CULTURE__' } | Select-Object -First 1 }
if ($voice) { $synth.Voice = $voice }
$synth.Options.AudioPitch = __PITCHF__
$synth.Options.SpeakingRate = __RATEF__
$synth.Options.AudioVolume = __VOLF__
$tmp = Join-Path $env:TEMP ('rafael_voice_' + $PID + '.wav')
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
while (($line = [Console]::In.ReadLine()) -ne $null) {
  if (-not $line.Trim()) { continue }
  $stream = Await ($synth.SynthesizeTextToStreamAsync($line)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
  [void](Await ($reader.LoadAsync([uint32]$stream.Size)) ([uint32]))
  $bytes = New-Object byte[] $stream.Size
  $reader.ReadBytes($bytes)
  [System.IO.File]::WriteAllBytes($tmp, $bytes)
  $player = New-Object System.Media.SoundPlayer $tmp
  $player.PlaySync()
  Remove-Item $tmp -ErrorAction SilentlyContinue
}
"""

_RATES = {"slow": -2, "normal": 0, "fast": 2}
MAX_CHARS = 1500


def build_script(culture: str = "pt-BR", pace: str = "normal", pitch: int = 0, volume: int = 100,
                 rate: int | None = None, voice_hint: str = "") -> str:
    """Script do PowerShell com os parâmetros já validados (só números e letras: nada vira comando)."""
    safe_culture = culture if culture.replace("-", "").isalnum() else "pt-BR"
    safe_hint = "".join(c for c in str(voice_hint) if c.isalnum())[:30]
    pitch = max(-10, min(10, int(pitch)))
    volume = max(20, min(100, int(volume)))
    speed = max(-6, min(6, int(rate))) if rate is not None else _RATES.get(pace, 0)
    return (_SCRIPT.replace("__CULTURE__", safe_culture).replace("__RATE__", str(speed)).replace("__HINT__", safe_hint)
            .replace("__PITCH__", f"{pitch:+d}st").replace("__VOLUME__", str(volume)))


def build_onecore_script(culture: str = "pt-BR", pace: str = "normal", pitch: int = 0, volume: int = 100,
                         rate: int | None = None, voice_hint: str = "") -> str:
    """Script OneCore com números validados. pitch em semitons vira fator 0,5 a 1,7; rate -6..6 vira 0,6 a 1,5."""
    safe_culture = culture if culture.replace("-", "").isalnum() else "pt-BR"
    safe_hint = "".join(c for c in str(voice_hint) if c.isalnum())[:30]
    semitones = max(-10, min(10, int(pitch)))
    speed = max(-6, min(6, int(rate))) if rate is not None else _RATES.get(pace, 0)
    pitch_factor = max(0.5, min(1.7, 2 ** (semitones / 12)))
    rate_factor = max(0.6, min(1.5, 1.0 + 0.08 * speed))
    volume_factor = max(0.2, min(1.0, int(volume) / 100))
    return (_ONECORE_SCRIPT.replace("__CULTURE__", safe_culture).replace("__HINT__", safe_hint)
            .replace("__PITCHF__", f"{pitch_factor:.3f}").replace("__RATEF__", f"{rate_factor:.3f}")
            .replace("__VOLF__", f"{volume_factor:.2f}"))


_ONECORE_NAMES: list[str] | None = None


def onecore_voice_names() -> list[str]:
    """Vozes OneCore instaladas (consulta única, em cache). Vazio se o Windows não oferece."""
    global _ONECORE_NAMES
    if _ONECORE_NAMES is None:
        names: list[str] = []
        if sys.platform == "win32":
            try:
                out = subprocess.run(  # nosec B603 B607 - comando fixo
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                     "[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime];"
                     "[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ForEach-Object { $_.DisplayName + '|' + $_.Language }"],
                    capture_output=True, text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                names = [line.strip() for line in out.stdout.splitlines() if "|" in line]
            except (OSError, subprocess.SubprocessError):
                names = []
        _ONECORE_NAMES = names
    return _ONECORE_NAMES


_URL = re.compile(r"https?://\S+", re.I)
_PATH = re.compile(r"[A-Za-z]:\\[^\s\"<>|\\]+(?:\\[^\s\"<>|\\]+)*")  # exige ao menos um nome depois da unidade
_PREFIX = re.compile(r"^\s*\[[^\]>]{1,40}>[^\]]{1,40}\]\s*")  # "[JARVIS > PULSO] texto" da Sala
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿←-⇿■-◿⬀-⯿️]")


def _spoken_numbers(text: str) -> str:
    """Números e siglas do jeito que se fala: "10.62s" vira "10,6 segundos", "p90" vira "percentil 90"."""
    text = re.sub(r"\bp(\d{2})\b", r"percentil \1", text, flags=re.I)
    text = re.sub(r"(\d+)[.,](\d)\d*\s*s\b", r"\1,\2 segundos", text)
    text = re.sub(r"(\d+)\s*ms\b", r"\1 milissegundos", text)
    text = re.sub(r"(\d+)\s*s\b", r"\1 segundos", text)
    text = re.sub(r"(\d)\.(\d)", r"\1,\2", text)
    return text


def clean_for_speech(text: str) -> str:
    """Uma linha só, sem markdown, símbolos, links nem códigos, com números falados e tamanho limitado."""
    value = str(text or "")
    value = _PREFIX.sub("", value)
    value = _URL.sub(" link ", value)
    value = _PATH.sub(lambda m: " arquivo " + (re.split(r"[\\/]", m.group(0).rstrip("\\/"))[-1] or "") + " ", value)
    value = _EMOJI.sub(" ", value).replace("->", " para ").replace("=>", " para ")
    value = value.replace("*", " ").replace("`", " ").replace("#", " ").replace("|", ", ")
    value = re.sub(r"[—–]", ",", value)
    value = re.sub(r"(?<=[A-Za-zÀ-ÿ])_(?=[A-Za-zÀ-ÿ])", " ", value)  # code_helper -> code helper
    value = re.sub(r"\bok\s*=\s*false\b", "deu erro", value, flags=re.I)
    value = _spoken_numbers(value)
    value = re.sub(r"([,;:.!?])(\s*\1)+", r"\1", value)
    value = re.sub(r"\s+([,;:.!?])", r"\1", value)  # "Relatório , Organização" -> "Relatório, Organização"
    flat = " ".join(value.split())
    return flat[:MAX_CHARS]


def speakable(text: str, max_chars: int = 220, max_sentences: int = 2) -> str:
    """O que vale falar em voz alta: as primeiras frases, no máximo ``max_chars``. O resto fica no texto da tela."""
    flat = clean_for_speech(text)
    if len(flat) <= max_chars and flat.count(". ") < max_sentences:
        return flat
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", flat):
        if len(" ".join(out + [sentence])) > max_chars:
            if not out:  # primeira frase já passa do limite: corta numa palavra
                out.append(sentence[:max_chars].rsplit(" ", 1)[0].rstrip(",;:") + ".")
            break
        out.append(sentence)
        if len(out) >= max_sentences:
            break
    return " ".join(out)


class LocalVoice:
    def __init__(self, culture: str = "pt-BR", pace: str = "normal", pitch: int = 0, volume: int = 100,
                 rate: int | None = None, voice_hint: str = "", engine: str = "sapi"):
        if sys.platform != "win32":
            raise RuntimeError("Voz local do Windows só existe no Windows.")
        build = build_onecore_script if engine == "onecore" else build_script
        self._script = build(culture, pace, pitch, volume, rate, voice_hint)
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._busy_until = 0.0

    @property
    def speaking(self) -> bool:
        """Estimativa (~2,5 palavras/s + 1 s de folga); o PowerShell não avisa quando acaba."""
        return time.monotonic() < self._busy_until

    def _ensure(self) -> subprocess.Popen:
        if self._process is None or self._process.poll() is not None:
            self._process = subprocess.Popen(  # nosec B603 B607 - script fixo, texto só pelo stdin
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", self._script],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        return self._process

    def say(self, text: str) -> bool:
        line = clean_for_speech(text)
        if not line:
            return False
        with self._lock:
            process = self._ensure()
            try:
                process.stdin.write((line + "\n").encode("utf-8"))
                process.stdin.flush()
                start = max(time.monotonic(), self._busy_until)
                self._busy_until = start + len(line.split()) / 2.5 + 1.0
                return True
            except OSError:
                self._process = None
                return False

    def stop(self) -> None:
        """Corta a fala atual (encerra o processo; a próxima frase reabre)."""
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                self._process.kill()
            self._process = None
            self._busy_until = 0.0
