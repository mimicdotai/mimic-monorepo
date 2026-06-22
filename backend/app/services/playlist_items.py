from datetime import datetime

from pydantic import BaseModel


class ParsedPlaylistTrack(BaseModel):
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None = None
    duration_ms: int | None = None
    spotify_uri: str | None = None
    position: int
    added_at: datetime | None = None


def _parse_added_at(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def extract_track_from_item(item: dict) -> dict | None:
    track = item.get("item") or item.get("track")
    if track is None or track.get("type") not in (None, "track"):
        return None
    if track.get("id") is None:
        return None
    return track


def parse_playlist_items(raw_items: list[dict]) -> list[ParsedPlaylistTrack]:
    tracks: list[ParsedPlaylistTrack] = []
    position = 0

    for item in raw_items:
        track = extract_track_from_item(item)
        if track is None:
            continue

        artists = [artist["name"] for artist in track.get("artists", []) if artist.get("name")]
        album = track.get("album") or {}
        tracks.append(
            ParsedPlaylistTrack(
                spotify_track_id=track["id"],
                name=track.get("name") or "Unknown track",
                artists=artists,
                album_name=album.get("name"),
                duration_ms=track.get("duration_ms"),
                spotify_uri=track.get("uri"),
                position=position,
                added_at=_parse_added_at(item.get("added_at")),
            )
        )
        position += 1

    return tracks
