from pathlib import Path


def test_database_expert_review():
    from actions.database_expert import database_expert
    r = database_expert({"action":"validate","topic":"DELETE FROM alunos"})
    assert r["ok"]
    assert r["issues"]


def test_resource_telemetry():
    from actions.resource_telemetry import resource_telemetry
    r = resource_telemetry({"action":"status","samples":1})
    assert r["ok"]
    assert "cpu_percent" in r["samples"][0]


def test_academic_excel(tmp_path):
    import pandas as pd
    from actions.academic_workspace import academic_workspace
    p = tmp_path / "notas.xlsx"
    with pd.ExcelWriter(p) as writer:
        pd.DataFrame({"Aluno":["Ana","Bruno"],"Nota":[8.0,6.5]}).to_excel(writer, index=False, sheet_name="Notas")
    r = academic_workspace({"action":"analyze","file_path":str(p)})
    assert r["ok"]
    assert "Notas" in r["sheets"]


def test_usb_scan_without_path():
    from actions.usb_event_security import usb_event_security
    r = usb_event_security({})
    assert r["ok"]


def test_windows_autopilot_requires_confirmation():
    from actions.windows_autopilot import windows_autopilot
    r = windows_autopilot({"action":"click","title":"Chrome","control":"Entrar"})
    assert r["requires_confirmation"]
