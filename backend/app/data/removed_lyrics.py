"""Lyrics taken down at a rights holder's request.

When a valid request arrives, add an entry here and deploy. From then on Mimic stores and
shows no lyrics for the matching songs, and what it had stored is cleared when the server
starts. Matching ignores case, accents and punctuation.

Each entry names an artist; with a title it covers that one song, without one it covers
everything by the artist. Keep a note of who asked and when.

Example:
    {"artist": "Example Artist", "title": "Example Song", "note": "Requested by X, 2026-12-05"},
    {"artist": "Another Artist", "note": "All songs, requested by Y, 2026-12-05"},
"""

REMOVED_LYRICS: list[dict[str, str]] = []
