from pathlib import Path


def test_ifb_monitor_module_imports():
    from actions.site_change_monitor import DEFAULT_URL, _fingerprint
    assert DEFAULT_URL == "https://www.ifb.edu.br/brasilia"
    assert len(_fingerprint([{"title": "x", "url": "https://www.ifb.edu.br/x", "date": "", "summary": ""}])) == 64


def test_ifb_url_rejects_other_hosts():
    from actions.site_change_monitor import _validate_url
    try:
        _validate_url("https://example.com")
    except ValueError:
        return
    raise AssertionError("host externo deveria ser rejeitado")
