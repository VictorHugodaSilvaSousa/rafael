import importlib


def test_browser_control_import_does_not_require_playwright():
    module = importlib.import_module("actions.browser_control")
    assert hasattr(module, "browser_control")
    assert hasattr(module, "PLAYWRIGHT_AVAILABLE")


def test_advanced_browser_action_returns_guidance_without_playwright(monkeypatch):
    module = importlib.import_module("actions.browser_control")
    monkeypatch.setattr(module, "PLAYWRIGHT_AVAILABLE", False)
    monkeypatch.setattr(module, "_PLAYWRIGHT_IMPORT_ERROR", ModuleNotFoundError("playwright"))

    result = module.browser_control({"action": "click", "selector": "#login"})

    assert "automação avançada do navegador" in result
    assert "browser_enabled" in result
    assert "Playwright" in result


def test_native_search_does_not_require_playwright(monkeypatch):
    module = importlib.import_module("actions.browser_control")
    opened = []
    monkeypatch.setattr(module, "PLAYWRIGHT_AVAILABLE", False)
    monkeypatch.setattr(module, "_open_native", lambda url, browser: opened.append((url, browser)) or f"Opened in your default browser: {url}")

    result = module.browser_control({"action": "search", "query": "Python leve", "engine": "google"})

    assert result.startswith("Opened in your default browser:")
    assert opened
    assert "Python+leve" in opened[0][0]
