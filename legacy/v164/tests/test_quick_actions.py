from actions.quick_actions import browser_search, power_action


def test_google_search_encodes_query(monkeypatch):
    opened = []
    monkeypatch.setattr("actions.quick_actions.webbrowser.open", lambda url, new=0: opened.append(url) or True)
    result = browser_search("buracos negros", "google")
    assert result["ok"] is True
    assert opened[0] == "https://www.google.com/search?q=buracos+negros"


def test_youtube_search_uses_youtube(monkeypatch):
    opened = []
    monkeypatch.setattr("actions.quick_actions.webbrowser.open", lambda url, new=0: opened.append(url) or True)
    result = browser_search("lo-fi", "youtube")
    assert result["ok"] is True
    assert opened[0].startswith("https://www.youtube.com/results?search_query=lo-fi")


def test_search_rejects_unknown_target():
    assert browser_search("x", "unknown")["ok"] is False


def test_power_requires_confirmation():
    result = power_action("shutdown", confirmed=False)
    assert result["requires_confirmation"] is True


def test_power_status_is_non_destructive():
    result = power_action("status")
    assert result["ok"] is True
    assert "Nenhuma ação" in result["message"]
