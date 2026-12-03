import { useEffect, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";

import {
  fetchPlaylist,
  type PlaylistTrack,
  type TrackWithoutLyrics,
} from "../../lib/api/playlists";

const POLL_MS = 6000;
const MAX_POLLS = 25;

const REASONS: Record<TrackWithoutLyrics["reason"], string> = {
  pending: "Looking for lyrics…",
  not_found: "No lyrics found",
  instrumental: "No words in this song",
  other_language: "Lyrics are in another language",
};

type Props = {
  playlistId: string;
  /** Called when lyrics arrive and the playlist has songs to show after all. */
  onSongsFound: (tracks: PlaylistTrack[]) => void;
};

/**
 * Under an empty playlist: the songs it holds that cannot be shown, each with the reason.
 * While lyrics are still being looked up it checks again every few seconds.
 */
export function SongsWithoutLyrics({ playlistId, onSongsFound }: Props) {
  const [songs, setSongs] = useState<TrackWithoutLyrics[]>([]);
  const [pending, setPending] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let polls = 0;

    const check = async () => {
      try {
        const detail = await fetchPlaylist(playlistId);
        if (cancelled) {
          return;
        }
        if (detail.tracks.length > 0) {
          onSongsFound(detail.tracks);
          return;
        }
        setSongs(detail.tracks_without_lyrics ?? []);
        setPending(detail.lyrics_pending ?? 0);
        polls += 1;
        if ((detail.lyrics_pending ?? 0) > 0 && polls < MAX_POLLS) {
          timer = setTimeout(check, POLL_MS);
        }
      } catch {
        // The message above already says the playlist is empty; nothing more to add.
      }
    };

    setSongs([]);
    setPending(0);
    void check();

    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
    // onSongsFound is the screen's state setter wrapper; re-running on its identity would
    // restart the polling on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playlistId]);

  if (songs.length === 0) {
    return null;
  }

  return (
    <View className="mt-8 w-full">
      <View className="mb-2 flex-row items-center">
        <Text className="text-[11px] font-bold uppercase tracking-wide text-[#888888]">
          Songs in this playlist
        </Text>
        {pending > 0 ? <ActivityIndicator className="ml-2" size="small" color="#888888" /> : null}
      </View>
      {songs.map((song, index) => (
        <View key={`${song.name}-${index}`} className="border-t border-[#222222] py-3">
          <Text className="text-[15px] text-white" numberOfLines={1}>
            {song.name}
          </Text>
          <Text className="mt-0.5 text-[13px] text-[#888888]" numberOfLines={1}>
            {[song.artists.join(", "), REASONS[song.reason] ?? REASONS.not_found]
              .filter(Boolean)
              .join(" · ")}
          </Text>
        </View>
      ))}
    </View>
  );
}
