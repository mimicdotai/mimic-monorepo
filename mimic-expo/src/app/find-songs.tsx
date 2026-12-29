import { FontAwesome5 } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { LyricsOnlyLabel } from "../components/track/LyricsOnlyLabel";
import { TrackImage } from "../components/track/TrackImage";
import { isLyricsOnly, useMusicService } from "../lib/music/service";
import { ApiError } from "../lib/api/client";
import { setSelectedPlaylistId } from "../lib/onboarding/preferences";
import {
  fetchArtistSongs,
  fetchPopularSongs,
  prepareSong,
  removeSavedSong,
  saveSong,
  searchSongs,
  type FoundSong,
  type PrepareStatus,
} from "../lib/api/songs";

const SEARCH_DELAY_MS = 350;

const NOT_READY: Record<Exclude<PrepareStatus, "ready">, string> = {
  no_lyrics: "Mimic could not find lyrics for this song.",
  other_language: "This song is not sung in the language you are learning.",
  unknown_song: "Mimic could not find this song any more. Search for it again.",
  try_again: "The lyrics could not be looked up right now. Try again in a moment.",
};

function leave() {
  if (router.canGoBack()) {
    router.back();
  } else {
    router.replace("/(home)");
  }
}

function SongRow({
  song,
  isOpening,
  isSaved,
  onOpen,
  onOpenArtist,
  onToggleSaved,
}: {
  song: FoundSong;
  isOpening: boolean;
  isSaved: boolean;
  onOpen: () => void;
  /** Opens the artist's songs; left out where the list already is that artist's. */
  onOpenArtist?: (artist: string) => void;
  onToggleSaved: () => void;
}) {
  // In one of the person's own playlists: shown as kept, but it is not Mimic's to remove.
  const isTicked = isSaved || song.in_library;
  const musicService = useMusicService();
  return (
    <View className="mb-4 flex-row items-center">
      <Pressable
        className="flex-1 flex-row items-center active:opacity-80"
        onPress={onOpen}
        accessibilityRole="button"
        accessibilityLabel={`Open ${song.name}`}
      >
        <TrackImage
          spotifyTrackId={song.spotify_track_id}
          className="h-14 w-14"
          imageSize={64}
          fallbackIconSize={18}
        />
        <View className="ml-4 flex-1">
          <Text className="text-[16px] font-bold text-white" numberOfLines={1}>
            {song.name}
          </Text>
          {onOpenArtist && song.artists.length > 0 ? (
            <Pressable
              className="mt-0.5 flex-row items-center self-start active:opacity-60"
              hitSlop={6}
              onPress={() => onOpenArtist(song.artists[0])}
              accessibilityRole="button"
              accessibilityLabel={`Songs by ${song.artists[0]}`}
            >
              <Text className="shrink text-[14px] text-[#888888]" numberOfLines={1}>
                {song.artists.join(", ")}
              </Text>
              <FontAwesome5 name="chevron-right" size={9} color="#666666" style={{ marginLeft: 6 }} />
            </Pressable>
          ) : (
            <Text className="mt-0.5 text-[14px] text-[#888888]" numberOfLines={1}>
              {song.artists.join(", ")}
            </Text>
          )}
          {isLyricsOnly(musicService, song.spotify_track_id, song.has_timings) ? (
            <LyricsOnlyLabel />
          ) : null}
        </View>
        {isOpening ? <ActivityIndicator color="#ffffff" /> : null}
      </Pressable>
      <Pressable
        className="ml-3 h-10 w-10 items-center justify-center rounded-full bg-[#222222] active:opacity-70"
        onPress={onToggleSaved}
        accessibilityRole="button"
        accessibilityState={{ selected: isTicked }}
        accessibilityLabel={
          isSaved
            ? `Remove ${song.name} from your found songs`
            : song.in_library
              ? "In your playlists"
              : `Save ${song.name}`
        }
      >
        <FontAwesome5
          name={isTicked ? "check" : "plus"}
          size={14}
          color={isSaved ? "#1DB954" : isTicked ? "#888888" : "#ffffff"}
        />
      </Pressable>
    </View>
  );
}

/** Find a song to study without having it in a playlist: search, or pick a popular one. */
export default function FindSongsScreen() {
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ q?: string; artist?: string }>();
  // With an artist, the screen lists that artist's songs and nothing else.
  const artist = (params.artist ?? "").trim();
  const [artistSongs, setArtistSongs] = useState<FoundSong[] | null>(null);
  const [query, setQuery] = useState(params.q ?? "");
  const [popular, setPopular] = useState<FoundSong[] | null>(null);
  // The songs kept from earlier searches, listed above the popular ones.
  const [kept, setKept] = useState<FoundSong[]>([]);
  const [results, setResults] = useState<FoundSong[] | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const [failed, setFailed] = useState(false);
  const [openingId, setOpeningId] = useState<string | null>(null);
  // What the person changed on this screen: song id to "kept" or "taken out".
  const [savedChanges, setSavedChanges] = useState<Map<string, boolean>>(new Map());
  // Songs that turned out to have no usable lyrics are taken off the list.
  const [droppedIds, setDroppedIds] = useState<Set<string>>(new Set());
  const latestSearch = useRef(0);
  // The kinds of music the popular songs can be narrowed to, and the one picked.
  const [kinds, setKinds] = useState<string[]>([]);
  const [kind, setKind] = useState<string | null>(null);
  const latestPopular = useRef(0);

  const loadPopular = useCallback(() => {
    const mine = ++latestPopular.current;
    setFailed(false);
    setPopular(null);
    fetchPopularSongs(kind)
      .then((data) => {
        // The answer for a kind picked earlier is not shown under the one picked now.
        if (mine !== latestPopular.current) {
          return;
        }
        setPopular(data.songs);
        setKept(data.found ?? []);
        setKinds(data.kinds ?? []);
      })
      .catch((error) => {
        if (mine !== latestPopular.current) {
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }
        setPopular([]);
        setFailed(true);
      });
  }, [kind]);

  const loadArtist = useCallback(() => {
    setFailed(false);
    setArtistSongs(null);
    fetchArtistSongs(artist)
      .then((data) => setArtistSongs(data.songs))
      .catch(() => {
        setArtistSongs([]);
        setFailed(true);
      });
  }, [artist]);

  useEffect(() => {
    if (artist) {
      loadArtist();
    } else {
      loadPopular();
    }
  }, [artist, loadArtist, loadPopular]);

  const openArtist = (name: string) =>
    router.push({ pathname: "/find-songs", params: { artist: name } });

  const trimmed = artist ? "" : query.trim();

  useEffect(() => {
    if (!trimmed) {
      setResults(null);
      setIsSearching(false);
      return;
    }
    const mine = ++latestSearch.current;
    setIsSearching(true);
    const timer = setTimeout(() => {
      searchSongs(trimmed)
        .then((data) => {
          // An answer to an earlier search that arrives late is not shown.
          if (mine === latestSearch.current) {
            setResults(data.songs);
            setFailed(false);
          }
        })
        .catch(() => {
          if (mine === latestSearch.current) {
            setResults([]);
            setFailed(true);
          }
        })
        .finally(() => {
          if (mine === latestSearch.current) {
            setIsSearching(false);
          }
        });
    }, SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [trimmed]);

  const open = async (song: FoundSong) => {
    if (openingId) {
      return;
    }
    if (!song.has_lyrics) {
      setOpeningId(song.spotify_track_id);
      try {
        const { status } = await prepareSong(song.spotify_track_id);
        if (status !== "ready") {
          Alert.alert("This song cannot be opened", NOT_READY[status]);
          if (status !== "try_again") {
            setDroppedIds((current) => new Set(current).add(song.spotify_track_id));
          }
          return;
        }
      } catch {
        Alert.alert("This song cannot be opened", NOT_READY.try_again);
        return;
      } finally {
        setOpeningId(null);
      }
    }
    router.push({
      pathname: "/track/[spotifyTrackId]",
      params: {
        spotifyTrackId: song.spotify_track_id,
        trackName: song.name,
        artistName: song.artists.join(", "),
      },
    });
  };

  const isSaved = (song: FoundSong) => savedChanges.get(song.spotify_track_id) ?? song.saved;

  const setSaved = (song: FoundSong, saved: boolean) =>
    setSavedChanges((current) => new Map(current).set(song.spotify_track_id, saved));

  /** The same button keeps a song and takes it out again. */
  const toggleSaved = async (song: FoundSong) => {
    const wasSaved = isSaved(song);
    if (!wasSaved && song.in_library) {
      Alert.alert(
        "Already in your playlists",
        "This song is in one of your own playlists. It can be removed there.",
      );
      return;
    }
    setSaved(song, !wasSaved);
    try {
      if (wasSaved) {
        await removeSavedSong(song.spotify_track_id);
      } else {
        const { playlist_id } = await saveSong(song.spotify_track_id);
        // Home opens on the playlist of found songs, where the song now is.
        await setSelectedPlaylistId(playlist_id);
      }
    } catch {
      setSaved(song, wasSaved);
      Alert.alert(
        wasSaved ? "Could not remove the song" : "Could not save the song",
        "Check your connection and try again.",
      );
    }
  };

  const shown = (artist ? artistSongs : trimmed ? results : popular)?.filter(
    (song) => !droppedIds.has(song.spotify_track_id),
  );
  const isLoading = artist
    ? artistSongs === null
    : trimmed
      ? isSearching && results === null
      : popular === null;
  const keptShown = (artist ? [] : kept).filter((song) => !droppedIds.has(song.spotify_track_id));

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="px-4 pt-2">
        <Pressable
          className="flex-row items-center py-2 active:opacity-70"
          onPress={leave}
          accessibilityRole="button"
        >
          <FontAwesome5 name="chevron-left" size={13} color="#cccccc" />
          <Text className="ml-2 text-[15px] font-bold text-[#cccccc]">Back</Text>
        </Pressable>
        <Text className="mt-3 text-[28px] font-bold leading-9 text-white" numberOfLines={2}>
          {artist || "Find a song"}
        </Text>
        {artist ? (
          <Text className="mt-1 text-[14px] text-[#888888]">
            Songs with lyrics in the language you are learning
          </Text>
        ) : null}
        <View
          className="mt-4 h-11 flex-row items-center border border-[#333333] px-3"
          style={artist ? { display: "none" } : undefined}
        >
          <FontAwesome5 name="search" size={14} color="#666666" />
          <TextInput
            className="ml-2 flex-1 py-0 text-[16px] text-white"
            placeholder="Song or artist"
            placeholderTextColor="#666666"
            value={query}
            onChangeText={setQuery}
            autoCorrect={false}
            autoCapitalize="none"
            returnKeyType="search"
          />
          {isSearching ? <ActivityIndicator color="#888888" size="small" /> : null}
          {query && !isSearching ? (
            <Pressable
              className="h-9 w-9 items-center justify-center active:opacity-70"
              style={{ marginRight: -12 }}
              onPress={() => setQuery("")}
              accessibilityRole="button"
              accessibilityLabel="Clear search"
            >
              <FontAwesome5 name="times" size={14} color="#888888" />
            </Pressable>
          ) : null}
        </View>
      </View>

      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingTop: 20, paddingBottom: insets.bottom + 24 }}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        {!trimmed && keptShown.length > 0 ? (
          <View className="mb-4">
            <Text className="mb-4 text-[17px] font-bold text-white">Your found songs</Text>
            {keptShown.map((song) => (
              <SongRow
                key={song.spotify_track_id}
                song={song}
                isOpening={openingId === song.spotify_track_id}
                isSaved={isSaved(song)}
                onOpen={() => open(song)}
                onOpenArtist={openArtist}
                onToggleSaved={() => toggleSaved(song)}
              />
            ))}
          </View>
        ) : null}
        {!trimmed && !artist ? (
          <Text className="mb-4 text-[17px] font-bold text-white">Popular songs to start with</Text>
        ) : null}
        {!trimmed && !artist && kinds.length > 0 ? (
          <ScrollView
            horizontal
            className="mb-5"
            style={{ marginHorizontal: -16 }}
            contentContainerStyle={{ paddingHorizontal: 16 }}
            showsHorizontalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
          >
            {[null, ...kinds].map((item) => {
              const isPicked = item === kind;
              return (
                <Pressable
                  key={item ?? "all"}
                  className={`mr-2 border px-4 py-2 active:opacity-70 ${
                    isPicked ? "border-white bg-white" : "border-[#333333]"
                  }`}
                  onPress={() => setKind(item)}
                  accessibilityRole="button"
                  accessibilityState={{ selected: isPicked }}
                >
                  <Text
                    className={`text-[14px] font-bold ${isPicked ? "text-black" : "text-white"}`}
                  >
                    {item ?? "All"}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        ) : null}
        {isLoading ? (
          <View className="items-center py-16">
            <ActivityIndicator color="#ffffff" size="large" />
          </View>
        ) : shown && shown.length > 0 ? (
          shown.map((song) => (
            <SongRow
              key={song.spotify_track_id}
              song={song}
              isOpening={openingId === song.spotify_track_id}
              isSaved={isSaved(song)}
              onOpen={() => open(song)}
              onOpenArtist={artist ? undefined : openArtist}
              onToggleSaved={() => toggleSaved(song)}
            />
          ))
        ) : (
          <View className="items-center py-16">
            <Text className="text-center text-[16px] leading-6 text-[#888888]">
              {failed
                ? "Could not load songs. Check your connection."
                : artist
                  ? `Mimic has no songs by ${artist} with lyrics in the language you are learning.`
                  : trimmed
                  ? `No songs found for “${trimmed}” with lyrics in the language you are learning.`
                  : kind
                    ? `Mimic has no ${kind} songs in this language yet. Pick another kind, or search for a song you know.`
                    : "Mimic is still collecting songs in this language. Try again in a minute, or search for a song you know."}
            </Text>
            {failed && !trimmed ? (
              <Pressable
                className="mt-4 border border-white px-6 py-3 active:opacity-80"
                onPress={artist ? loadArtist : loadPopular}
              >
                <Text className="text-[16px] font-bold text-white">Retry</Text>
              </Pressable>
            ) : null}
          </View>
        )}
      </ScrollView>
      <StatusBar style="light" />
    </View>
  );
}
