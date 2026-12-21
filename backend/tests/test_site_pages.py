

def test_home_and_terms_pages_link_to_the_privacy_policy():
    from app.routers.site import render_home_page, render_terms_page

    home = render_home_page("support@example.com")
    assert 'href="/privacy"' in home and "support@example.com" in home and "YouTube" in home
    terms = render_terms_page(None)
    assert "Terms of Service" in terms and 'href="/privacy"' in terms and "__" not in terms


def test_home_page_carries_the_search_console_code_when_set():
    from app.routers.site import render_home_page

    assert "google-site-verification" not in render_home_page(None)
    plain = render_home_page(None, "abcDEF123_-xyz456")
    assert '<meta name="google-site-verification" content="abcDEF123_-xyz456">' in plain
    # The whole tag pasted instead of the code alone works too.
    pasted = render_home_page(None, '<meta name="google-site-verification" content="abcDEF123_-xyz456" />')
    assert 'content="abcDEF123_-xyz456"' in pasted
    assert "google-site-verification" not in render_home_page(None, '"><script>')


def test_public_pages_answer_a_head_request():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.routers import site

    app = FastAPI()
    app.include_router(site.router)
    client = TestClient(app)
    for path in ("/", "/privacy", "/terms", "/copyright", "/robots.txt"):
        assert client.head(path).status_code == 200, path
        assert client.get(path).status_code == 200, path
