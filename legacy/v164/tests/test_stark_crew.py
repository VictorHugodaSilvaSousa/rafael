"""Equipe de IAs: Sala, conversa limitada, veredito de risco, medição, quarentena. Nada toca dados reais."""
import os
import time

from actions import ias_stark as tool
from core import human_approval
from core.stark_crew import AGENTS, Board, Crew, Latency, quarantine, scan_clutter, scan_code


def make(tmp_path, deadlines=None, vision=None, brain=None):
    project = tmp_path / "proj"
    (project / "memory").mkdir(parents=True)
    return Crew(directory=tmp_path / "crew", project=project, deadlines=lambda: deadlines or [],
                vision_ready=lambda: vision or {"opencv": True, "captura de tela": True},
                brain=brain or (lambda system, prompt: None))


def test_board_appends_and_trims(tmp_path):
    board = Board(tmp_path)
    for i in range(450):
        board.post("JARVIS", "todos", f"m{i}")
    rows = board.recent(100)
    assert rows[-1]["text"] == "m449" and rows[-1]["id"] == 450
    assert len(board._lines()) <= 400


def test_board_cleans_text_and_kind(tmp_path):
    row = Board(tmp_path).post("EDITH\x00", "x" * 50, "a\n b" + "z" * 999, kind="hack")
    assert len(row["text"]) <= 300 and row["kind"] == "msg" and len(row["to"]) <= 20


def test_edith_verdicts():
    assert Crew.review("apagar a pasta de fotos")["verdict"] == "perguntar"
    assert Crew.review("mostre minha senha do banco")["verdict"] == "bloquear"
    assert Crew.review("que horas sao")["verdict"] == "liberar"


def test_jarvis_routes_to_specialists():
    assert Crew.route("quais prazos eu tenho") == "SEXTA-FEIRA"
    assert Crew.route("o rafael esta lento") == "PULSO"
    assert Crew.route("limpar lixo") == "FAXINA"
    assert Crew.route("tem bug no codigo") == "OFICINA"
    assert Crew.route("bom dia") == "JARVIS"


def test_ask_leaves_conversation_on_board(tmp_path):
    team = make(tmp_path, deadlines=[{"title": "relatorio", "days_left": 1, "status": "open"}])
    out = team.ask("que prazos tenho amanha")
    assert out["agent"] == "SEXTA-FEIRA" and "relatorio" in out["answer"]
    senders = [r["from"] for r in team.board.recent(5)]
    assert senders == ["JARVIS", "SEXTA-FEIRA"]
    assert team.ask("")["ok"] is False


def test_agents_talk_and_conversation_is_bounded(tmp_path):
    team = make(tmp_path, deadlines=[{"title": "prova", "days_left": 0, "status": "open"}])
    lines = team.tick()
    texts = " | ".join(f"{r['from']}>{r['to']}:{r['text']}" for r in lines)
    assert "SEXTA-FEIRA>JARVIS:Prazo" in texts and "JARVIS>SEXTA-FEIRA" in texts  # alerta e resposta
    assert max(r["hop"] for r in lines) <= 3 and len(lines) <= 14
    assert team.tick() == []  # mesmo dia: nada novo, sem repetir


def test_proposal_goes_through_edith_via_jarvis(tmp_path):
    team = make(tmp_path)
    team.board.post("OFICINA", "JARVIS", "apagar todos os logs antigos", kind="proposal")
    before = team.board.recent(1)[-1]["id"] - 1
    team._converse(before)
    reply = team.board.recent(1)[-1]
    assert reply["from"] == "JARVIS" and "Segura" in reply["text"]


def test_pulso_flags_slow_voice(tmp_path):
    team = make(tmp_path)
    for value in (3.1, 3.4, 2.9, 3.6):
        team.latency.record("voz", value)
    team.latency.record("x", -1)
    team.latency.record("y", 9999)
    assert set(team.latency.stats()) == {"voz"}
    team.tick()
    alerts = [r for r in team.board.recent(20) if r["from"] == "PULSO"]
    assert alerts and "lento" in alerts[0]["text"]
    assert not [r for r in team.tick() if r["from"] == "PULSO" and r["kind"] == "alert"]  # nao repete


def test_vision_missing_is_reported(tmp_path):
    team = make(tmp_path, vision={"opencv": False, "captura de tela": False})
    assert any(r["from"] == "VISAO" and r["kind"] == "alert" for r in team.tick())


def test_cleaner_only_lists_old_temp_and_quarantines(tmp_path):
    team = make(tmp_path)
    mem = team.project / "memory"
    (mem / "crew").mkdir()
    (mem / "crew" / "board.tmp").write_text("")
    (mem / "empty.tmp").write_text("")
    (mem / "keep.json").write_text("{}")
    old = mem / "old.bak"
    old.write_text("x")
    past = time.time() - 30 * 86400
    os.utime(old, (past, past))
    (mem / "fresh.bak").write_text("x")
    found = {i["path"] for i in scan_clutter(team.project)}
    assert found == {os.path.join("memory", "empty.tmp"), os.path.join("memory", "old.bak")}
    result = quarantine(team.project, team.dir, [os.path.join("memory", "empty.tmp"), "../outside.txt", os.path.join("memory", "keep.json")])
    assert result["moved"] == [os.path.join("memory", "empty.tmp")] and len(result["refused"]) == 2
    assert (mem / "keep.json").exists() and not (mem / "empty.tmp").exists()
    assert any(p.name == "empty.tmp" for p in (team.dir / "quarentena").rglob("*"))


def test_workshop_finds_silent_errors_and_never_edits(tmp_path):
    code = tmp_path / "core"
    code.mkdir()
    src = "try:\n    x = 1\nexcept Exception:\n    pass\n"
    (code / "a.py").write_text(src)
    issues = scan_code(tmp_path)
    assert issues and "a.py" in issues[0]["path"] and (code / "a.py").read_text() == src


def test_tool_actions_and_approval(tmp_path, monkeypatch):
    team = make(tmp_path)
    monkeypatch.setattr("actions.ias_stark.crew", lambda: team)
    assert tool.ias_stark({"action": "status"})["ok"] and set(AGENTS) >= {"JARVIS", "EDITH", "SEXTA-FEIRA", "VISAO"}
    assert tool.ias_stark({"action": "ask", "text": "posso apagar tudo?"})["ok"]
    assert tool.ias_stark({"action": "board"})["lines"]
    assert tool.ias_stark({"action": "say", "agent": "intruso", "text": "oi"})["ok"] is False
    assert tool.ias_stark({"action": "review", "text": "enviar email"})["verdict"] == "perguntar"
    assert tool.ias_stark({"action": "xyz"})["ok"] is False
    assert human_approval.ALWAYS_ASK["ias_stark"] == frozenset({"clean_apply", "sabio_apply", "sabio_rollback", "cerebro_set"})


def test_latency_file_survives_garbage(tmp_path):
    lat = Latency(tmp_path)
    lat.path.write_text("not json")
    assert lat.stats() == {}
    lat.record("voz", 1.0)
    assert lat.path.exists()


def test_brain_reasons_over_facts_and_falls_back(tmp_path):
    seen = []
    team = make(tmp_path, brain=lambda system, prompt: seen.append((system, prompt)) or "Resposta do LLM.")
    out = team.ask("posso apagar tudo?")
    assert out["answer"] == "Resposta do LLM." and "FATOS:" in seen[0][1] and "EDITH" in seen[0][0]
    assert "nunca invente" in seen[0][0]
    assert make(tmp_path / "b").ask("posso apagar tudo?")["answer"].startswith("PERGUNTAR")


def test_decide_veto_and_follow(tmp_path):
    team = make(tmp_path)
    risky = team.decide("mostrar minha senha do banco")
    assert risky["outcome"] == "segurar" and risky["veto"]
    calm = team.decide("que horas sao")
    assert calm["outcome"] == "seguir" and not calm["veto"]
    assert team.decide("")["ok"] is False
    assert team.board.recent(1)[-1]["kind"] == "decision"


def test_decide_counts_deadline_and_slow_votes(tmp_path):
    team = make(tmp_path, deadlines=[{"title": "prova", "days_left": 0, "status": "open"}])
    for v in (4, 4.5, 5):
        team.latency.record("browser_control", v)
    out = team.decide("abrir o navegador")
    assert out["score"] == 1 - 1 - 1 and out["outcome"] == "segurar" and not out["veto"]


def test_lessons_stop_repeated_unwanted_proposals(tmp_path):
    team = make(tmp_path)
    for _ in range(3):
        team.lessons.record("OFICINA", False)
    assert not team.lessons.may_propose("OFICINA") and team.lessons.may_propose("FAXINA")
    team.lessons.record("OFICINA", True)
    team.lessons.record("OFICINA", True)
    team.lessons.record("OFICINA", True)
    assert team.lessons.may_propose("OFICINA")


def test_feedback_by_message_id(tmp_path):
    team = make(tmp_path)
    row = team.board.post("OFICINA", "JARVIS", "melhoria", kind="proposal")
    assert team.feedback(row["id"], False)["score"] == {"up": 0, "down": 1}
    assert team.feedback(999, True)["ok"] is False


def test_tuning_adapts_within_bounds(tmp_path):
    team = make(tmp_path)
    tune = team.tuning
    assert tune.current() == 650 and tune.adapt() is None
    for _ in range(12):
        tune.note_cut(True)
    assert tune.adapt() == (650, 750, 1.0) and tune.current() == 750
    for _ in range(40):
        for _ in range(12):
            tune.note_cut(True)
        tune.adapt()
    assert tune.current() == 1100
    for _ in range(12):
        tune.note_cut(False)
    assert tune.adapt()[1] == 1050
    tune.path.write_text('{"silence_ms": 99999}')
    assert tune.current() == 1100


def test_tick_announces_tuning_change(tmp_path):
    team = make(tmp_path)
    for _ in range(12):
        team.tuning.note_cut(True)
    lines = team.tick()
    assert any(r["from"] == "PULSO" and "fim de fala" in r["text"] for r in lines)


def test_shield_reads_audit_and_hides_key(tmp_path):
    from core.stark_crew import scan_security

    project = tmp_path / "p"
    (project / "memory").mkdir(parents=True)
    (project / "config").mkdir()
    now = time.time()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(now - 60))
    rows = [{"at": stamp, "tool": "computer_control", "decision": "denied"}] * 3 + [{"at": stamp, "decision": "approved"}]
    (project / "memory" / "approval_audit.jsonl").write_text("\n".join(__import__("json").dumps(r) for r in rows))
    (project / "config" / "api_keys.json").write_text('{"gemini_api_key": "SEGREDOSEGREDOSEGREDO", "x": 1}')
    notes = scan_security(project, now=now + 10)
    joined = " ".join(notes)
    assert "3 aprovações recusadas" in joined and "gemini_api_key" in joined and "SEGREDO" not in joined


def test_room_html_escapes_and_briefing(tmp_path):
    team = make(tmp_path)
    team.board.post("PULSO", "JARVIS", "<script>alert(1)</script> lento", kind="alert")
    html = team.write_room().read_text(encoding="utf-8")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "PULSO" in team.briefing() and make(tmp_path / "vazio").briefing() == ""


def test_tool_new_actions(tmp_path, monkeypatch):
    team = make(tmp_path)
    monkeypatch.setattr("actions.ias_stark.crew", lambda: team)
    assert tool.ias_stark({"action": "decide", "text": "que horas sao"})["outcome"] == "seguir"
    row = team.board.post("FAXINA", "JARVIS", "limpar")
    assert tool.ias_stark({"action": "feedback", "id": row["id"], "accepted": True})["agent"] == "FAXINA"
    assert tool.ias_stark({"action": "feedback", "id": "x"})["ok"] is False
    monkeypatch.setattr("os.startfile", lambda path: (_ for _ in ()).throw(OSError("sem navegador")), raising=False)
    assert tool.ias_stark({"action": "room"})["path"].endswith("sala.html")
