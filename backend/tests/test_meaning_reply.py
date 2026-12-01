from app.services.openai_client import _meaning_from_content


def test_json_reply() -> None:
    assert _meaning_from_content('{"meaning": "A song about leaving home."}') == "A song about leaving home."


def test_fenced_json_reply() -> None:
    assert _meaning_from_content('```json\n{"meaning": "About longing."}\n```') == "About longing."


def test_plain_text_reply_is_used_as_is() -> None:
    assert _meaning_from_content("It is about longing.") == "It is about longing."


def test_empty_or_wrong_shape() -> None:
    assert _meaning_from_content('{"other": 1}') == ""
    assert _meaning_from_content(None) == ""
