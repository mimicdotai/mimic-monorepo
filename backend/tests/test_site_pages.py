

def test_home_and_terms_pages_link_to_the_privacy_policy():
    from app.routers.site import render_home_page, render_terms_page

    home = render_home_page("support@example.com")
    assert 'href="/privacy"' in home and "support@example.com" in home and "YouTube" in home
    terms = render_terms_page(None)
    assert "Terms of Service" in terms and 'href="/privacy"' in terms and "__" not in terms
