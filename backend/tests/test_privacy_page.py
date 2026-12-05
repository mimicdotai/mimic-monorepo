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


def test_copyright_page_gives_rights_holders_a_way_to_reach_us() -> None:
    from app.routers.site import render_copyright_page

    with_email = render_copyright_page("rights@example.com")
    assert "mailto:rights@example.com" in with_email
    assert 'id="takedown"' in with_email
    assert "LRCLIB" in with_email and "CC BY-SA" in with_email
    without = render_copyright_page(None)
    assert "Google Play listing" in without
    assert "__" not in with_email and "__" not in without
