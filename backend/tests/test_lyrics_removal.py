from app.services.lyrics_removal import is_removed

ENTRIES = [
    {"artist": "Example Artist", "title": "One Song", "note": "test"},
    {"artist": "Whole Catalogue", "note": "test"},
]


def test_a_named_song_is_removed_whatever_its_decoration_or_case() -> None:
    assert is_removed("One Song", "Example Artist", ENTRIES)
    assert is_removed("one song (Remastered 2011)", "EXAMPLE ARTIST", ENTRIES)
    assert not is_removed("Another Song", "Example Artist", ENTRIES)
    assert not is_removed("One Song", "Someone Else", ENTRIES)


def test_an_entry_without_a_title_covers_the_whole_artist() -> None:
    assert is_removed("Anything", "Whole Catalogue", ENTRIES)
    assert is_removed(None, "whole catalogue", ENTRIES)


def test_nothing_is_removed_by_default_or_without_an_artist() -> None:
    assert not is_removed("One Song", "Example Artist")
    assert not is_removed("One Song", None, ENTRIES)
    assert not is_removed("One Song", "Example Artist", [{"title": "One Song"}])
