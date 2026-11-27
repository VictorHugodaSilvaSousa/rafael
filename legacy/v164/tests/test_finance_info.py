from actions import finance_info
from actions.finance_info import add_alert, list_alerts


def test_finance_alert_is_saved_and_listed(monkeypatch, tmp_path):
    # Grava num arquivo temporário: nunca nos alertas reais do usuário.
    monkeypatch.setattr(finance_info, "ALERTS_PATH", tmp_path / "finance_alerts.json")
    result = add_alert("TESTE.LOCAL", "above", 10)
    assert result["ok"] is True
    assert result["alert"]["symbol"] == "TESTE.LOCAL"
    listed = list_alerts()
    assert listed["ok"] is True
    assert (tmp_path / "finance_alerts.json").exists()
