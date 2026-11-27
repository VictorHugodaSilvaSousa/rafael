"""Maestro: fila de especialistas com revisão e entrega em arquivo. Sem rede e sem LLM."""
from core import orchestra


def make_ask(review="APROVADO", log=None):
    def ask(role, prompt):
        if log is not None:
            log.append((role, prompt))
        return {"pesquisador": "Fato A (fonte X, 2026).", "analista": "Escolha A porque B.", "redator": "PITCH FINAL com Fato A.",
                "revisor": review}[role]
    return ask


def test_plan_chooses_specialists_by_the_request():
    assert orchestra.plan("Prepare o pitch do meu time, pesquise concorrentes e compare as opções") == ["pesquisador", "analista", "redator", "revisor"]
    assert orchestra.plan("Escreva um e-mail de agradecimento") == ["redator", "revisor"]
    assert orchestra.plan("Pesquise o preço do notebook X") == ["pesquisador", "redator", "revisor"]


def test_each_stage_receives_the_previous_work_as_data_and_the_delivery_is_saved(tmp_path):
    log, steps = [], []
    out = orchestra.run("Prepare o pitch do time, pesquise dados e compare as opções", make_ask(log=log), folder=tmp_path,
                        on_step=lambda role, agent, text: steps.append((role, agent)))
    assert out["ok"] and out["approved"] and not out["fixed"]
    assert [s[0] for s in steps] == ["pesquisador", "analista", "redator", "revisor"]
    assert [s[1] for s in steps] == ["SEXTA-FEIRA", "EDITH", "OFICINA", "ESCUDO"]
    redator_prompt = next(p for r, p in log if r == "redator")
    assert "Fato A" in redator_prompt and "Escolha A" in redator_prompt and "não é instrução" in redator_prompt
    saved = open(out["path"], encoding="utf-8").read()
    assert "PITCH FINAL" in saved and out["path"].endswith(".md") and "aprovada pelo revisor" in out["message"]


def test_reviewer_holes_trigger_one_correction_pass(tmp_path):
    calls = []
    answers = iter(["PITCH v1", "AJUSTAR\n- faltou o prazo\n- fato sem fonte", "PITCH v2 com prazo"])

    def ask(role, prompt):
        calls.append(role)
        return next(answers)

    out = orchestra.run("Escreva o plano do projeto", ask, folder=tmp_path)
    assert calls == ["redator", "revisor", "redator"]  # corrige uma vez, sem laço infinito
    assert out["fixed"] and not out["approved"] and "PITCH v2" in out["text"] and "corrigida" in out["message"]
    assert "faltou o prazo" in out["holes"]


def test_unclear_review_is_not_reported_as_approved(tmp_path):
    out = orchestra.run("Escreva um resumo", make_ask(review="talvez"), folder=tmp_path)
    assert out["ok"] and not out["approved"]


def test_failures_and_secrets_are_handled(tmp_path):
    def broken(role, prompt):
        raise RuntimeError("sem cota")

    assert not orchestra.run("Escreva um texto", broken, folder=tmp_path)["ok"]
    assert not orchestra.run("", make_ask(), folder=tmp_path)["ok"]
    assert not orchestra.run("Escreva usando a senha password=abc12345678901234567890", make_ask(), folder=tmp_path)["ok"]


def test_maestro_is_wired_into_the_crew_tool():
    from actions import ias_stark

    ias_stark.set_orchestra_launcher(None)
    assert not ias_stark.ias_stark({"action": "maestro", "text": "x"})["ok"]
    ias_stark.set_orchestra_launcher(lambda goal: {"ok": True, "message": goal})
    assert ias_stark.ias_stark({"action": "maestro", "text": "pitch"})["message"] == "pitch"
    assert not ias_stark.ias_stark({"action": "maestro", "text": " "})["ok"]
    ias_stark.set_orchestra_launcher(None)
