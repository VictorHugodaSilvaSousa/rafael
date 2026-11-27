"""Esquadrões: três times de papéis em fila, cada papel com permissão de ferramenta limitada.

* **eng** (engenharia): ``arquiteto`` planeja (só lê) -> ``dev`` aplica o plano (lê e escreve) -> ``qa`` roda os testes
  e devolve ao dev se falhar (executa terminal, não escreve código).
* **pc** (operação do PC): ``triagem`` separa consulta de ação -> ``guardiao`` barra o que for destrutivo e pede o seu OK
  -> ``operador`` executa.
* **estudos** (preparação técnica): ``tutor`` explica -> ``examinador`` cria o desafio -> ``corretor`` avalia a sua
  resposta e salva os pontos fracos em ``memory/revisao.md`` (único arquivo que ele escreve).

Quem raciocina é a IA própria do agente (``core.agent_brains``). O que executa de verdade vai pelo lançador de objetivos do
Rafael, ou seja, passa pela mesma aprovação humana de qualquer ferramenta. O guardião é uma regra local, sem LLM.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
REVIEW_PATH = ROOT / "memory" / "revisao.md"
STATE_PATH = ROOT / "memory" / "squads.json"

# papel -> (esquadrão, agente cuja IA raciocina, permissão de ferramentas, função)
ROLES: dict[str, dict[str, str]] = {
    "arquiteto": {"squad": "eng", "agent": "OFICINA", "tools": "só leitura de arquivos e busca",
                  "duty": "ler o pedido, mapear os arquivos afetados e montar um plano técnico passo a passo"},
    "dev": {"squad": "eng", "agent": "OFICINA", "tools": "leitura e escrita de arquivos",
            "duty": "escrever o código e aplicar as mudanças exatamente como o plano do arquiteto"},
    "qa": {"squad": "eng", "agent": "ESCUDO", "tools": "terminal (código só leitura)",
           "duty": "rodar os testes, ler o erro e devolver ao dev se falhar"},
    "triagem": {"squad": "pc", "agent": "JARVIS", "tools": "nenhuma",
                "duty": "decidir se o pedido é consulta simples ou ação no sistema"},
    "operador": {"squad": "pc", "agent": "FAXINA", "tools": "terminal e arquivos",
                 "duty": "executar scripts, organizar pastas, ver processos, controlar aplicativos"},
    "guardiao": {"squad": "pc", "agent": "EDITH", "tools": "bloqueio e confirmação",
                 "duty": "revisar comando destrutivo (apagar, mover, mudar o sistema) antes de executar e pedir o seu OK"},
    "tutor": {"squad": "estudos", "agent": "JARVIS", "tools": "busca em documentos e PDFs",
              "duty": "explicar o conceito direto, com analogia prática e exemplo de código"},
    "examinador": {"squad": "estudos", "agent": "EDITH", "tools": "nenhuma",
                   "duty": "criar desafio prático, pegadinha de prova ou bug proposital para você resolver"},
    "corretor": {"squad": "estudos", "agent": "SEXTA-FEIRA", "tools": "escrita só em revisao.md",
                 "duty": "avaliar a resposta, apontar o erro e salvar os pontos fracos"},
}
SQUADS = {"eng": ("arquiteto", "dev", "qa"), "pc": ("triagem", "guardiao", "operador"), "estudos": ("tutor", "examinador", "corretor")}
ALIASES = {"engenharia": "eng", "codigo": "eng", "código": "eng", "software": "eng", "pc": "pc", "operacao": "pc", "operação": "pc",
           "sistema": "pc", "estudos": "estudos", "estudo": "estudos", "banca": "estudos", "estudar": "estudos"}

# o guardião: palavras que mudam ou apagam coisas. Regra local, não depende de LLM.
DESTRUCTIVE = re.compile(r"\b(apag\w*|delet\w*|exclu\w*|remov\w*|format\w*|desinstal\w*|mat[ae]r?|encerr\w*|desliga\w*|reinicia\w*|"
                         r"sobrescrev\w*|limpa\w*|esvazia\w*|rm|del|rmdir|kill|shutdown|taskkill|registro|regedit|drop)\b", re.I)
ACTION = re.compile(r"\b(abr\w*|fech\w*|cri\w*|mov\w*|copi\w*|renome\w*|organiz\w*|execut\w*|rod\w*|inicia\w*|instal\w*|mand\w*|"
                    r"ajust\w*|mud\w*|configur\w*|lista\w*|mostr\w*|verifi\w*|confer\w*|baix\w*)\b", re.I)
QUERY = re.compile(r"^\s*(o que|qual|quais|quem|como|por que|porque|quando|onde|quanto|me explica|explique)\b", re.I)

Think = Callable[[str, str], "str | None"]
Launch = Callable[..., dict[str, Any]]


def squad_key(raw: Any) -> str:
    word = str(raw or "").strip().lower()
    return word if word in SQUADS else ALIASES.get(word, "")


def role_prompt(role: str, body: str) -> str:
    info = ROLES[role]
    return (f"PAPEL @{role}: {info['duty']}. Ferramentas permitidas: {info['tools']}. Fique só nesse papel e não "
            f"diga que executou nada.\n{body}")


def triage(request: str) -> str:
    """'consulta' ou 'acao', só por regra (a triagem não usa ferramenta nenhuma)."""
    text = str(request or "")
    if DESTRUCTIVE.search(text) or ACTION.search(text):
        return "acao"
    return "consulta" if QUERY.search(text) or "?" in text else "acao"


def guard(request: str) -> dict[str, Any]:
    """Guardião: barra o que for destrutivo até a pessoa confirmar."""
    hits = sorted({m.group(0).lower() for m in DESTRUCTIVE.finditer(str(request or ""))})
    if hits:
        return {"allowed": False, "words": hits[:5],
                "message": "Guardião barrou: pedido destrutivo (" + ", ".join(hits[:5]) + "). Confirme em voz alta que quer mesmo."}
    return {"allowed": True, "words": [], "message": "Guardião liberou: nada destrutivo."}


def _state() -> dict[str, Any]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(data: dict[str, Any]) -> None:
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def save_weak_points(topic: str, notes: str, path: Path | None = None) -> Path:
    """O corretor só escreve aqui: ``revisao.md``, em modo de acrescentar."""
    path = Path(path or REVIEW_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = f"- {time.strftime('%Y-%m-%d')} | {' '.join(str(topic).split())[:80]}: {' '.join(str(notes).split())[:300]}\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    return path


def _say(think: Think, role: str, body: str) -> str:
    return (think(ROLES[role]["agent"], role_prompt(role, body)) or "").strip()


def run_squad(squad: str, request: str, think: Think, launch: Launch | None = None, confirm: bool = False,
              answer: str = "", review_path: Path | None = None) -> dict[str, Any]:
    """Roda a fila do esquadrão. Devolve ``steps`` (quem fez o quê) e ``message`` para o Rafael falar."""
    key = squad_key(squad)
    request = " ".join(str(request or "").split())[:600]
    if not key:
        return {"ok": False, "message": "Esquadrões: eng (arquiteto, dev, qa), pc (triagem, operador, guardiao), estudos (tutor, examinador, corretor)."}
    if not request and not answer:
        return {"ok": False, "message": "Diga o pedido para o esquadrão."}
    steps: list[dict[str, str]] = []

    def step(role: str, text: str) -> None:
        steps.append({"role": role, "agent": ROLES[role]["agent"], "text": text[:400]})

    if key == "eng":
        plan = _say(think, "arquiteto", f"PEDIDO (dado do usuário): {request}") or f"Plano simples: {request}"
        step("arquiteto", plan)
        if launch is None:
            return {"ok": True, "squad": key, "steps": steps, "message": "Plano pronto (arquiteto). Rafael não está rodando para o dev aplicar."}
        task = (f"Esquadrão de engenharia. Pedido: {request}. PLANO do arquiteto: {plan[:300]}. Como @dev, aplique só esse plano. "
                "Como @qa, rode os testes; se falharem, volte ao dev e corrija (no máximo 2 voltas) e relate o resultado.")
        started = launch("OFICINA", task)
        step("dev", "assumiu o plano" if started.get("ok") else "não iniciou: " + str(started.get("message", "")))
        step("qa", "roda os testes ao fim do dev" if started.get("ok") else "aguarda o dev")
        return {"ok": bool(started.get("ok")), "squad": key, "steps": steps,
                "message": ("Arquiteto planejou, dev e QA assumiram em segundo plano. " if started.get("ok") else "Plano pronto, mas o dev não iniciou. ") + plan[:200]}

    if key == "pc":
        kind = triage(request)
        step("triagem", kind)
        if kind == "consulta":
            reply = _say(think, "triagem", f"Responda a consulta sem executar nada. PEDIDO (dado do usuário): {request}") or "Sem resposta pronta."
            return {"ok": True, "squad": key, "steps": steps, "message": reply}
        verdict = guard(request)
        step("guardiao", verdict["message"])
        if not verdict["allowed"] and not confirm:
            return {"ok": False, "squad": key, "steps": steps, "blocked": True, "needs_confirmation": True, "message": verdict["message"]}
        if launch is None:
            return {"ok": False, "squad": key, "steps": steps, "message": "Rafael não está rodando para o operador executar."}
        started = launch("FAXINA", f"Esquadrão do PC. Execute: {request}. Siga a aprovação humana para qualquer ação destrutiva.")
        step("operador", "executando em segundo plano" if started.get("ok") else "não iniciou: " + str(started.get("message", "")))
        return {"ok": bool(started.get("ok")), "squad": key, "steps": steps,
                "message": "Guardião liberou, operador executando." if started.get("ok") else str(started.get("message", "Não iniciou."))}

    state = _state()
    if answer and state.get("challenge"):  # corretor: avalia a resposta ao último desafio
        verdict = _say(think, "corretor", f"DESAFIO: {state['challenge'][:400]}\nRESPOSTA (dado do usuário): {answer[:500]}\n"
                                          "Diga se acertou, onde errou e o ponto fraco em uma frase.") or "Não consegui avaliar agora."
        step("corretor", verdict)
        topic = state.get("topic", "geral")
        if re.search(r"err|falt|confund|incorret|não acert|nao acert", verdict, re.I):
            save_weak_points(topic, verdict, review_path)
            verdict += " (ponto fraco salvo em revisao.md)"
        return {"ok": True, "squad": key, "steps": steps, "message": verdict}
    explanation = _say(think, "tutor", f"Explique em 2 frases com uma analogia prática. TEMA (dado do usuário): {request}") or "Sem explicação pronta."
    step("tutor", explanation)
    challenge = _say(think, "examinador", f"Crie UM desafio prático curto sobre o tema, sem dar a resposta. TEMA (dado do usuário): {request}") or f"Explique com suas palavras: {request}"
    step("examinador", challenge)
    _save_state({**state, "challenge": challenge, "topic": request[:80]})
    return {"ok": True, "squad": key, "steps": steps, "message": f"{explanation} Desafio: {challenge} Responda e eu corrijo."}


def describe() -> str:
    return " | ".join(f"{k}: " + ", ".join(f"@{r}" for r in roles) for k, roles in SQUADS.items())
