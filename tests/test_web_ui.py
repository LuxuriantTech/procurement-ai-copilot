from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_home_is_a_french_semantic_offline_interface() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert '<html lang="fr">' in html
    assert 'class="skip-link"' in html
    assert "<main" in html
    assert '<form id="question-form"' in html
    assert '<label for="question"' in html
    assert 'aria-live="polite"' in html
    assert 'id="loading-state"' in html
    assert 'id="empty-state"' in html
    assert 'id="error-state"' in html
    assert 'id="conflict-state"' in html
    assert "http://" not in html
    assert "https://" not in html


def test_styles_cover_focus_responsive_and_reduced_motion() -> None:
    response = client.get("/static/styles.css")

    assert response.status_code == 200
    css = response.text
    assert ":focus-visible" in css
    assert "@media (max-width:" in css
    assert "prefers-reduced-motion: reduce" in css
    assert "--ink:" in css
    assert "min-height: 44px" in css


def test_frontend_uses_safe_dom_updates_and_real_api_routes() -> None:
    response = client.get("/static/app.js")

    assert response.status_code == 200
    javascript = response.text
    assert 'fetch("/offers")' in javascript
    assert "`/compare/${" in javascript
    assert 'fetch("/ask"' in javascript
    assert ".textContent" in javascript
    assert ".innerHTML" not in javascript


def test_security_headers_apply_to_html_and_api() -> None:
    for path in ("/", "/offers"):
        response = client.get(path)
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "default-src 'self'" in response.headers["content-security-policy"]
