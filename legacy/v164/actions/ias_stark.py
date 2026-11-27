"""Ferramenta da equipe de IAs (JARVIS, EDITH, SEXTA-FEIRA, VISAO, PULSO, FAXINA, OFICINA)."""
from __future__ import annotations

from typing import Any, Callable

from core.stark_crew import AGENTS, crew, format_line, quarantine, scan_clutter


_GOAL_LAUNCHER: Callable[[str, str], dict[str, Any]] | None = None
_ORCHESTRA_LAUNCHER: Callable[[str], dict[str, Any]] | None = None
TASK_VERBS = ("faz", "faca", "cria", "crie", "pesquisa", "pesquise", "organiza", "organize", "limpa", "limpe",
              "abre", "abra", "manda", "envie", "escreve", "escreva", "resolve", "resolva", "procura", "procure",
              "monta", "monte", "confere", "confira", "corrige", "corrija", "prepara", "prepare", "analisa", "analise")


def set_goal_launcher(launcher: Callable[[str, str], dict[str, Any]] | None) -> None:
    """O Rafael registra como transformar o pedido em objetivo em segundo plano (agente, tarefa)."""
    global _GOAL_LAUNCHER
    _GOAL_LAUNCHER = launcher


def set_orchestra_launcher(launcher: Callable[[str], dict[str, Any]] | None) -> None:
    """O Rafael registra como rodar o maestro (pedido) em segundo plano."""
    global _ORCHESTRA_LAUNCHER
    _ORCHESTRA_LAUNCHER = launcher


def looks_like_task(text: str) -> bool:
    """Pedido de trabalho ("pesquisa X", "limpa Y") em vez de pergunta: o agente deve executar, não só opinar."""
    import unicodedata

    plain = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    words = plain.replace(",", " ").replace("?", " ").split()
    return "?" not in str(text) and any(w in TASK_VERBS for w in words[:4])


def _delegate(agent: str, task: str, card: str = "") -> dict[str, Any]:
    if not task.strip():
        return _fail("Diga a tarefa.")
    if _GOAL_LAUNCHER is None:
        return _fail("Rafael não está rodando para executar a tarefa agora.")
    result = _GOAL_LAUNCHER(agent, task, card) if card else _GOAL_LAUNCHER(agent, task)
    if result.get("ok"):
        crew().board.post(agent, "todos", f"Peguei a tarefa: {task[:120]}", kind="decision")
    return result


def _squad_launch(agent: str, task: str) -> dict[str, Any]:
    return _delegate(agent, task) if _GOAL_LAUNCHER is not None else _fail("Rafael não está rodando.")


def agent_key(raw: Any) -> str:
    """"grande sábio", "SABIO", "sexta feira" -> nome oficial da equipe."""
    import unicodedata

    plain = "".join(c for c in unicodedata.normalize("NFD", str(raw or "")) if unicodedata.category(c) != "Mn")
    key = " ".join(plain.upper().replace("-", " ").split())
    return {"SABIO": "GRANDE SABIO", "SEXTA FEIRA": "SEXTA-FEIRA"}.get(key, key)


def _team(goal: str, team: Any) -> dict[str, Any]:
    """JARVIS divide o pedido em cartões do Kanban e os agentes trabalham em paralelo."""
    from core.kanban import kanban, plan_team

    if _GOAL_LAUNCHER is None:
        return _fail("Rafael não está rodando para executar a tarefa agora.")
    try:
        from core.deep_research import default_llm as llm
    except ImportError:
        llm = None
    tasks = plan_team(goal, AGENTS, llm, team.route)
    batch = __import__("uuid").uuid4().hex[:6]
    board, started = kanban(), []
    for item in tasks:
        card = board.add(item["title"], item["agent"], batch)
        result = _delegate(item["agent"], item["title"], card["id"])
        if result.get("ok"):
            board.update(card["id"], "doing")
            started.append(f"{item['agent']}: {item['title']}")
        else:
            board.update(card["id"], "failed", result.get("message", "não iniciou"))
    team.board.post("JARVIS", "todos", f"Divido em {len(tasks)} tarefa(s): " + "; ".join(started)[:240], kind="decision")
    if not started:
        return _fail("Nenhuma tarefa começou (limite de objetivos em paralelo ou Rafael sem cérebro configurado).")
    return {"ok": True, "batch": batch, "tasks": started,
            "message": f"JARVIS dividiu em {len(started)} tarefa(s) em paralelo: " + "; ".join(started)}


def _sabio(action: str, p: dict[str, Any], team: Any) -> dict[str, Any]:
    """Ações do Grande Sábio. sabio_apply e sabio_rollback só chegam aqui depois da aprovação humana (ALWAYS_ASK)."""
    from core.grande_sabio import sabio

    wise = sabio()
    if action == "sabio_status":
        return {"ok": True, "failures": wise.failures()[:5], "pending": wise.pending(), "message": wise.facts()}
    if action == "sabio_ideas":
        found = wise.improvements()
        return {"ok": True, "ideas": found[:8], "message": f"{len(found)} ponto(s) para melhorar no código."}
    if action == "sabio_fix":
        if not wise.failures() and not p.get("id"):  # sem erro aberto: procura melhorias em vez de falhar
            found = wise.improvements()
            top = "; ".join(f"{i['path']}: {i['issue']}" for i in found[:3]) or "nenhum ponto fraco óbvio"
            return {"ok": True, "ideas": found[:8], "message": f"Sem erro aberto. Melhorias que vejo: {top}."}
        result = wise.propose(str(p.get("id") or "") or None)
    elif action == "sabio_apply":
        result = wise.apply(str(p.get("id") or "") or None)
    else:
        result = wise.rollback(str(p.get("id") or "") or None)
    team.board.post("GRANDE SABIO", "todos", str(result.get("message", ""))[:300], kind="decision" if result.get("ok") else "msg")
    return result


def _fail(message: str) -> dict[str, Any]:
    return {"ok": False, "message": message}


def _speak_if_asked(result: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    """speak=true: o agente fala a resposta com a voz dele (voz local do Windows, sem rede)."""
    if result.get("ok") and p.get("speak"):
        from core.agent_voices import voices

        result["spoken"] = voices().say(str(result.get("agent", "JARVIS")), str(result.get("answer", "")))
    return result


def ias_stark(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "status").strip().lower()
    if p.get("agent"):
        p = {**p, "agent": agent_key(p.get("agent"))}
    team = crew()
    if action == "status":
        return team.status()
    if action == "board":
        rows = team.board.recent(int(p.get("count") or 15))
        return {"ok": True, "lines": [format_line(r) for r in rows], "message": f"{len(rows)} mensagem(ns) na Sala."}
    if action == "ask":
        return _speak_if_asked(team.ask(str(p.get("text") or "")), p)
    if action == "call":
        agent = str(p.get("agent") or "")
        if agent not in AGENTS:
            return _fail("Envie agent: " + ", ".join(AGENTS))
        return _speak_if_asked(team.talk(agent, str(p.get("text") or "")), p)
    if action == "cerebros":
        from core.agent_brains import brains

        info = brains().status(list(AGENTS))
        return {"ok": True, "cerebros": info, "message": "; ".join(f"{a}: {v['model']} ({v['provider']}, {v['notes']} nota(s))" for a, v in info.items())}
    if action == "cerebro_set":  # aprovação humana exigida (ALWAYS_ASK)
        from core.agent_brains import brains

        agent = str(p.get("agent") or "")
        if agent not in AGENTS:
            return _fail("Envie agent: " + ", ".join(AGENTS))
        return brains().set_brain(agent, p.get("model"), p.get("provider"))
    if action == "skills":
        from core.crew_skills import skills_of

        agent = str(p.get("agent") or "")
        rows = {agent: skills_of(agent)} if agent in AGENTS else {a: skills_of(a) for a in AGENTS}
        return {"ok": True, "skills": {a: [s["name"] for s in v] for a, v in rows.items()},
                "message": "; ".join(f"{a}: " + ", ".join(s["name"] for s in v) for a, v in rows.items())}
    if action == "equipe":
        return _team(str(p.get("text") or ""), team)
    if action == "maestro":
        goal = str(p.get("text") or "").strip()
        if not goal:
            return _fail("Diga o pedido para o maestro.")
        if _ORCHESTRA_LAUNCHER is None:
            return _fail("Rafael não está rodando para o maestro trabalhar agora.")
        return _ORCHESTRA_LAUNCHER(goal)
    if action == "esquadrao":
        from core.squads import run_squad

        return run_squad(str(p.get("squad") or ""), str(p.get("text") or ""), team._think_as, _squad_launch,
                         confirm=bool(p.get("confirm")), answer=str(p.get("answer") or ""))
    if action == "quadro":
        from core.kanban import kanban

        board = kanban().summary()
        return {"ok": True, "quadro": board, "message": " | ".join(f"{k}: {len(v)}" for k, v in board.items())}
    if action in {"sabio_fix", "sabio_apply", "sabio_rollback", "sabio_status", "sabio_ideas"}:
        return _sabio(action, p, team)
    if action == "delegate":
        agent = str(p.get("agent") or "JARVIS")
        if agent not in AGENTS:
            return _fail("Envie agent: " + ", ".join(AGENTS))
        return _delegate(agent, str(p.get("text") or ""))
    if action == "review":
        text = str(p.get("text") or "").strip()
        return {"ok": True, **team.review(text)} if text else _fail("Envie em text a ação que quer avaliar.")
    if action == "tick":
        rows = team.tick()
        return {"ok": True, "lines": [format_line(r) for r in rows], "message": f"{len(rows)} mensagem(ns) nova(s)."}
    if action == "say":
        sender = str(p.get("agent") or "JARVIS").upper()
        text = str(p.get("text") or "").strip()
        if sender not in AGENTS or not text:
            return _fail("Envie agent (um da equipe) e text.")
        team.board.post(sender, str(p.get("to") or "todos").upper(), text)
        return {"ok": True, "message": "Mensagem postada na Sala."}
    if action == "clean_scan":
        found = scan_clutter(team.project)
        return {"ok": True, "files": found, "message": f"{len(found)} arquivo(s) candidatos. Nada foi movido."}
    if action == "clean_apply":
        # aprovação humana exigida por core/human_approval (ALWAYS_ASK); aqui só move para a quarentena
        paths = [str(item["path"]) for item in scan_clutter(team.project)]
        result = quarantine(team.project, team.dir, paths)
        team.board.post("FAXINA", "todos", f"Movi {len(result['moved'])} arquivo(s) para a quarentena ({result['where']}).")
        return {"ok": True, **result, "message": f"{len(result['moved'])} movido(s) para a quarentena; nada foi apagado."}
    if action == "decide":
        return team.decide(str(p.get("text") or ""))
    if action == "feedback":
        try:
            return team.feedback(int(p.get("id")), bool(p.get("accepted", True)))
        except (TypeError, ValueError):
            return _fail("Envie id (número da mensagem na Sala) e accepted (true/false).")
    if action == "room":
        import os

        path = team.write_room()
        try:
            os.startfile(str(path))  # abre só o HTML local gerado por mim, sem rede
        except (OSError, AttributeError):
            return {"ok": True, "path": str(path), "message": f"Sala gravada em {path}; abra no navegador."}
        return {"ok": True, "path": str(path), "message": "Sala das IAs aberta no navegador."}
    if action == "latency":
        return {"ok": True, "stats": team.latency.stats(), "message": "Tempos medidos (segundos)."}
    return _fail("Ação inválida. Veja a descrição de ias_stark.")


DECLARATION = {
    "name": "ias_stark",
    "description": "Equipe de IAs auxiliares: JARVIS (coordena), EDITH (risco e decisão), SEXTA-FEIRA (prazos), VISAO "
                   "(tela e câmera), PULSO (tempo de resposta), FAXINA (limpeza), OFICINA (melhorias no software). "
                   "ask = pergunta para a equipe (text), JARVIS escolhe o especialista. review = EDITH avalia uma "
                   "ação (text). board = últimas conversas na Sala (count). tick = roda todas agora. latency = "
                   "tempos medidos. clean_scan = arquivos velhos; clean_apply = move para a quarentena (pede "
                   "aprovação). call = fala direto com um agente (agent, text, speak=true para ele responder com a voz "
                   "dele). say = posta na Sala (agent, to, text). decide = debate da equipe com votos e veto (text). "
                   "feedback = diz se um agente acertou (id da mensagem, accepted). room = abre a Sala no navegador. esquadrao = fila de papéis (squad eng/pc/estudos, text). maestro = entrega pronta e revisada: pesquisa, análise, texto e revisão (text).",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | ask | call | review | decide | feedback | room | board | tick | latency | clean_scan | clean_apply | say"},
        "text": {"type": "STRING", "description": "Pedido, ação a avaliar ou mensagem"},
        "agent": {"type": "STRING", "description": "say: quem fala (JARVIS, EDITH...)"},
        "to": {"type": "STRING", "description": "say: para quem (nome ou todos)"},
        "count": {"type": "INTEGER", "description": "board: quantas mensagens"},
        "speak": {"type": "BOOLEAN", "description": "ask/call: o agente responde falando, com a voz dele"},
        "id": {"type": "INTEGER", "description": "feedback: id da mensagem na Sala"},
        "accepted": {"type": "BOOLEAN", "description": "feedback: true se o agente acertou"},
        "squad": {"type": "STRING", "description": "esquadrao: eng | pc | estudos"},
        "answer": {"type": "STRING", "description": "esquadrao estudos: sua resposta ao desafio"}},
        "required": ["action"]},
}


def chamar_agente(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    """Atalho direto para falar com um agente (JARVIS, EDITH...), sem passar pelo use_skill: o agente responde com a voz dele."""
    p = parameters or {}
    text = str(p.get("text") or "")
    if agent_key(p.get("agent")) == "GRANDE SABIO":  # conserta/aplica de verdade; aplicar já passou pela aprovação humana
        from core.grande_sabio import APPLY_WORDS, FIX_WORDS

        action = "sabio_apply" if APPLY_WORDS.search(text) else "sabio_fix" if FIX_WORDS.search(text) else ""
        if action:
            result = ias_stark({"action": action}, player)
            result["instruction"] = "Diga o resultado do Grande Sábio em uma frase curta, sem inventar nada."
            return result
    if _GOAL_LAUNCHER is not None and looks_like_task(text):  # pedido de trabalho: executa em segundo plano
        mode = "equipe" if agent_key(p.get("agent")) == "JARVIS" else "delegate"  # JARVIS coordena: divide entre os agentes
        done = ias_stark({"action": mode, "agent": p.get("agent"), "text": text}, player)
        if done.get("ok"):
            done["instruction"] = "O agente assumiu a tarefa e avisa com a própria voz ao terminar. Diga no máximo quatro palavras."
            return done
    result = ias_stark({"action": "call", "agent": p.get("agent"), "text": p.get("text"), "speak": True}, player)
    if result.get("ok"):
        result["instruction"] = "O agente já respondeu falando. Não repita a resposta; diga no máximo quatro palavras."
    return result


CALL_DECLARATION = {
    "name": "chamar_agente",
    "description": "Chama um agente pelo nome (JARVIS, EDITH, SEXTA-FEIRA, VISAO, PULSO, FAXINA, OFICINA, ESCUDO, GRANDE SABIO); ele responde falando.",
    "parameters": {"type": "OBJECT", "properties": {"agent": {"type": "STRING"}, "text": {"type": "STRING"}},
                   "required": ["agent"]},
}
