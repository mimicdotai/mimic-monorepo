from app.routers.site import render_privacy_page


def test_page_without_support_email_points_to_in_app_feedback() -> None:
    page = render_privacy_page(None)
    assert "Privacy Policy" in page
    assert "Settings → Feedback" in page
    assert "mailto:" not in page
    assert "__" not in page


def test_page_with_support_email_links_and_escapes_it() -> None:
    page = render_privacy_page(' help@example.com"><b> ')
    assert 'mailto:help@example.com&quot;&gt;&lt;b&gt;' in page
    assert "<b>" not in page
    assert 'id="delete"' in page
