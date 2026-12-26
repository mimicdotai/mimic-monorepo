import { FontAwesome5 } from "@expo/vector-icons";
import { SENTENCE_SOURCE_ID } from "../../lib/api/practice";
import { router, useFocusEffect } from "expo-router";
import {
  ExpoSpeechRecognitionModule,
  useSpeechRecognitionEvent,
} from "expo-speech-recognition";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Alert,
  ActivityIndicator,
  Image,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { isMastered, newlyMastered } from "../../lib/songs/mastered";
import { refreshWordWidget } from "../../lib/widget/wordOfTheDay";
import { showCardsLeft } from "../../lib/widget/cardsLeft";

import { LanguagePickerModal } from "../../components/home/LanguagePickerModal";
import { PlaylistPickerModal } from "../../components/home/PlaylistPickerModal";
import { LyricsOnlyLabel } from "../../components/track/LyricsOnlyLabel";
import { TrackImage } from "../../components/track/TrackImage";
import { ApiError } from "../../lib/api/client";
import {
  fetchLanguagePreference,
  updateLanguagePreference,
  useStudyLanguage,
} from "../../lib/api/languagePreference";
import {
  fetchLanguages,
  type SupportedLanguage,
} from "../../lib/api/languages";
import {
  deleteGeneratedPlaylist,
  fetchPlaylist,
  fetchPlaylists,
  fetchStarterPlaylist,
  syncPlaylists,
  type Playlist,
  type PlaylistTrack,
  type StarterPlaylist,
} from "../../lib/api/playlists";
import {
  allDailyDecks,
  fetchDailyFlashcards,
  fetchFlashcards,
  fetchReviewStreak,
  type ReviewStreak,
} from "../../lib/api/flashcards";
import { fetchCurrentUser, type User } from "../../lib/api/user";
import { SongsWithoutLyrics } from "../../components/home/SongsWithoutLyrics";
import { isLyricsOnly, musicServiceBadge, useMusicService } from "../../lib/music/service";
import { computeFlashcardStats } from "../../lib/flashcards/browse";
import {
  setPhraseFlashcardStats,
  setVocabularyFlashcardStats,
} from "../../lib/flashcards/stats";
import {
  getSelectedPlaylistId,
  languageCodeToLabel,
  setSelectedPlaylistId,
} from "../../lib/onboarding/preferences";
import { FirstTimeTutorial } from "../../components/tutorial/Tutorial";

/**
 * How much of a song's vocabulary the learner already has cards for: a thin bar and
 * "12 of 85 words", so a song at the right level is easy to spot.
 */
function KnownWords({ known, total }: { known?: number; total?: number }) {
  if (!total) {
    return null;
  }
  const have = Math.min(known ?? 0, total);
  const percent = Math.round((have / total) * 100);
  if (isMastered(known, total)) {
    return (
      <View
        className="mt-1.5 flex-row items-center"
        accessibilityLabel={`Song mastered. You have cards for ${have} of ${total} words`}
      >
        <FontAwesome5 name="star" size={10} color="#1DB954" solid />
        <Text className="ml-1.5 text-[11px] font-bold uppercase tracking-wide text-[#1DB954]">
          Mastered
        </Text>
        <Text className="ml-2 text-[11px] font-bold text-[#777777]">
          {have} of {total} words
        </Text>
      </View>
    );
  }
  return (
    <View
      className="mt-1.5 flex-row items-center"
      accessibilityLabel={`You have cards for ${have} of ${total} words, ${percent} percent`}
    >
      <View className="h-1 w-16 bg-[#222222]">
        <View className="h-1 bg-[#1DB954]" style={{ width: `${percent}%` }} />
      </View>
      <Text className="ml-2 text-[11px] font-bold text-[#777777]">
        {have > 0 ? `${percent}% · ${have} of ${total} words` : `${total} words to learn`}
      </Text>
    </View>
  );
}

function TrackRow({
  track,
  onPress,
}: {
  track: PlaylistTrack;
  onPress: () => void;
}) {
  const musicService = useMusicService();
  return (
    <Pressable className="mb-4 flex-row items-center active:opacity-80" onPress={onPress}>
      <TrackImage
        spotifyTrackId={track.spotify_track_id}
        className="h-14 w-14"
        imageSize={64}
        fallbackIconSize={18}
      />
      <View className="ml-4 flex-1">
        <Text className="text-[16px] font-bold text-white" numberOfLines={1}>
          {track.name}
        </Text>
        <Text className="mt-0.5 text-[14px] text-[#888888]" numberOfLines={1}>
          {track.artists.join(", ")}
        </Text>
        <KnownWords known={track.words_known} total={track.words_total} />
        {isLyricsOnly(musicService, track.spotify_track_id, track.has_timings) ? (
          <LyricsOnlyLabel />
        ) : null}
      </View>
      <View
        className="h-10 w-10 items-center justify-center rounded-full bg-[#222222]"
      >
        <FontAwesome5
          name="chevron-right"
          size={14}
          color="#ffffff"
        />
      </View>
    </Pressable>
  );
}

/** Speech recognition locale for each study language. */
const SPEECH_LOCALES: Record<string, string> = {
  ja: "ja-JP", it: "it-IT", fr: "fr-FR", ne: "ne-NP", no: "nb-NO", es: "es-ES", pt: "pt-BR",
  de: "de-DE", ru: "ru-RU", uk: "uk-UA", ko: "ko-KR", nl: "nl-NL", pl: "pl-PL", tr: "tr-TR",
  vi: "vi-VN", sv: "sv-SE", da: "da-DK", id: "id-ID", fi: "fi-FI", zh: "zh-CN",
};

export default function HomeScreen() {
  const insets = useSafeAreaInsets();
  const musicService = useMusicService();
  const [user, setUser] = useState<User | null>(null);
  const [languages, setLanguages] = useState<SupportedLanguage[]>([]);
  const [selectedLanguageCode, setSelectedLanguageCode] = useState<string | null>(
    null,
  );
  const [playlists, setPlaylists] = useState<Playlist[]>([]);
  const [selectedPlaylistId, setSelectedPlaylistIdState] = useState<
    string | null
  >(null);
  const [tracks, setTracks] = useState<PlaylistTrack[]>([]);
  const [appliedLanguageFilter, setAppliedLanguageFilter] = useState<
    string | null
  >(null);
  const [filteredTrackCounts, setFilteredTrackCounts] = useState<
    Record<string, number>
  >({});
  const [isLoadingPlaylistCounts, setIsLoadingPlaylistCounts] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [isListening, setIsListening] = useState(false);

  useSpeechRecognitionEvent("start", () => setIsListening(true));
  useSpeechRecognitionEvent("end", () => setIsListening(false));
  useSpeechRecognitionEvent("result", (event) => {
    const heard = event.results[0]?.transcript;
    if (heard) {
      setSearchQuery(heard);
    }
  });
  useSpeechRecognitionEvent("error", (event) => {
    setIsListening(false);
    // Silence and a cancelled search are not worth a pop-up.
    if (event.error !== "no-speech" && event.error !== "aborted") {
      Alert.alert("Voice search did not work", "Try again, or type the song instead.");
    }
  });
  // Bookmark filter: only songs the user has made flashcards from.
  const [showSaved, setShowSaved] = useState(false);
  const [savedTracks, setSavedTracks] = useState<PlaylistTrack[]>([]);
  const [streak, setStreak] = useState<ReviewStreak | null>(null);
  const [reviewsToday, setReviewsToday] = useState(0);
  const [leftToday, setLeftToday] = useState(0);

  // Refreshed whenever the screen comes back into view, e.g. after a review session.
  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      fetchReviewStreak()
        .then((data) => {
          if (!cancelled) {
            setStreak(data);
          }
        })
        .catch(() => {});
      // Today's reviews are counted for the language being studied only.
      fetchDailyFlashcards(selectedLanguageCode ?? undefined)
        .then((data) => {
          // The home-screen widget shows the same count; coming back from a review lands here.
          void showCardsLeft(data, selectedLanguageCode);
          if (!cancelled) {
            const decks = allDailyDecks(data);
            // Counted in cards where the server says so: a card answered five times is one.
            const done = decks.reduce(
              (sum, deck) => sum + (deck.cards_done_today ?? deck.reviewed_today),
              0,
            );
            const all = decks.reduce(
              (sum, deck) =>
                sum +
                (deck.cards_today ??
                  (deck.cards_done_today ?? deck.reviewed_today) + deck.remaining_today),
              0,
            );
            setReviewsToday(done);
            setLeftToday(Math.max(0, all - done));
          }
        })
        .catch(() => {});
      fetchFlashcards(selectedLanguageCode ? { language: selectedLanguageCode } : {})
        .then((data) => {
          if (cancelled) {
            return;
          }
          const bySong = new Map<string, PlaylistTrack>();
          for (const card of data.flashcards) {
            // A card made in the sentence builder has no song to list.
            if (card.spotify_track_id !== SENTENCE_SOURCE_ID && !bySong.has(card.spotify_track_id)) {
              bySong.set(card.spotify_track_id, {
                id: `saved-${card.spotify_track_id}`,
                spotify_track_id: card.spotify_track_id,
                name: card.source.track_name || "Unknown song",
                artists: card.source.artist_name ? [card.source.artist_name] : [],
                album_name: null,
                duration_ms: null,
                spotify_uri: null,
                position: bySong.size,
                added_at: null,
                lyrics_language: card.language,
              });
            }
          }
          setSavedTracks(Array.from(bySong.values()));
          // The bottom bar shows how many cards of each deck are completed.
          const active = data.flashcards.filter((card) => !card.is_suspended);
          setVocabularyFlashcardStats(
            computeFlashcardStats(active.filter((card) => card.selection_type === "word")),
          );
          setPhraseFlashcardStats(
            computeFlashcardStats(active.filter((card) => card.selection_type === "verse")),
          );
        })
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, [selectedLanguageCode]),
  );
  const [isLoading, setIsLoading] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [languageModalVisible, setLanguageModalVisible] = useState(false);
  const [playlistModalVisible, setPlaylistModalVisible] = useState(false);

  const selectedLanguage = useMemo(
    () => languages.find((language) => language.code === selectedLanguageCode),
    [languages, selectedLanguageCode],
  );

  const filteredTracks = useMemo(() => {
    const source = showSaved ? savedTracks : tracks;
    const query = searchQuery.trim().toLowerCase();
    if (!query) {
      return source;
    }

    return source.filter(
      (track) =>
        track.name.toLowerCase().includes(query) ||
        track.artists.some((artist) => artist.toLowerCase().includes(query)) ||
        track.album_name?.toLowerCase().includes(query),
    );
  }, [savedTracks, searchQuery, showSaved, tracks]);

  const loadPlaylistTracks = useCallback(async (playlistId: string) => {
    const detail = await fetchPlaylist(playlistId);
    setTracks(detail.tracks);
    // A song that has just reached "mastered" is celebrated once.
    void newlyMastered(detail.tracks).then((songs) => {
      if (songs.length > 0) {
        Alert.alert(
          songs.length === 1 ? "Song mastered!" : `${songs.length} songs mastered!`,
          `You now have cards for nearly every word of ${songs
            .map((song) => `“${song.name}”`)
            .join(", ")}. Keep reviewing them and the song is yours.`,
        );
      }
    });
    setAppliedLanguageFilter(detail.preferred_language);
    setFilteredTrackCounts((current) => ({
      ...current,
      [playlistId]: detail.track_count,
    }));
    await setSelectedPlaylistId(playlistId);
    setSelectedPlaylistIdState(playlistId);
    return detail.track_count;
  }, []);

  const loadFilteredPlaylistCounts = useCallback(async (playlistList: Playlist[]) => {
    setIsLoadingPlaylistCounts(true);

    try {
      const details = await Promise.all(
        playlistList.map((playlist) => fetchPlaylist(playlist.id)),
      );

      setFilteredTrackCounts(
        Object.fromEntries(
          details.map((detail) => [detail.id, detail.track_count]),
        ),
      );

      const firstDetail = details[0];
      if (firstDetail?.preferred_language) {
        setAppliedLanguageFilter(firstDetail.preferred_language);
      }
    } catch {
      // Counts are optional in the picker — ignore failures here.
    } finally {
      setIsLoadingPlaylistCounts(false);
    }
  }, []);

  /**
   * After the study language changes: show a playlist that has songs in it. The playlist in
   * view stays if it has some; otherwise the language's starter playlist or the user's
   * playlist with the most songs is chosen; with none at all, the starter playlist is offered.
   */
  const showPlaylistForLanguage = useCallback(
    async (
      playlistList: Playlist[],
      currentPlaylistId: string | null,
      // On launch the starter screen is not opened by itself; Home says what is missing.
      { offerStarter = true }: { offerStarter?: boolean } = {},
    ) => {
      setFilteredTrackCounts({});
      if (playlistList.length === 0) {
        setTracks([]);
        return;
      }

      // Each playlist as the server filters it for the new language.
      const details = await Promise.all(
        playlistList.map((playlist) => fetchPlaylist(playlist.id)),
      );
      setFilteredTrackCounts(
        Object.fromEntries(details.map((detail) => [detail.id, detail.track_count])),
      );
      const withSongs = details.filter((detail) => detail.track_count > 0);

      let chosen = withSongs.find((detail) => detail.id === currentPlaylistId) ?? null;
      let starter: StarterPlaylist | null = null;
      if (!chosen) {
        starter = await fetchStarterPlaylist().catch(() => null);
        chosen =
          withSongs.find(
            (detail) => starter?.available && detail.spotify_id === starter.spotify_id,
          ) ??
          [...withSongs].sort((first, second) => second.track_count - first.track_count)[0] ??
          null;
      }

      if (chosen) {
        setTracks(chosen.tracks);
        setAppliedLanguageFilter(chosen.preferred_language);
        await setSelectedPlaylistId(chosen.id);
        setSelectedPlaylistIdState(chosen.id);
        return;
      }

      // Nothing to study in this language yet.
      // A playlist is still shown as chosen, so the page never opens with none.
      const current =
        details.find((detail) => detail.id === currentPlaylistId) ?? details[0];
      setTracks([]);
      setAppliedLanguageFilter(current?.preferred_language ?? null);
      if (current) {
        await setSelectedPlaylistId(current.id);
        setSelectedPlaylistIdState(current.id);
      }
      const alreadyFollowed = playlistList.some(
        (playlist) => playlist.spotify_id === starter?.spotify_id,
      );
      if (offerStarter && starter?.available && !alreadyFollowed) {
        router.push("/starter-playlist");
      }
    },
    [],
  );

  const loadHomeData = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);

    try {
      const [currentUser, languageList, languagePreference, savedPlaylistId] =
        await Promise.all([
          fetchCurrentUser(),
          fetchLanguages(),
          fetchLanguagePreference(),
          getSelectedPlaylistId(),
        ]);

      setUser(currentUser);
      setLanguages(languageList);

      const activeLanguage =
        languagePreference.language ?? currentUser.preferred_language;

      if (!activeLanguage) {
        router.replace("/language");
        return;
      }

      setSelectedLanguageCode(activeLanguage);
      // Keep the home-screen widget's words up to date; it never holds up the page.
      void refreshWordWidget(activeLanguage);

      let playlistList = await fetchPlaylists();

      if (playlistList.length === 0) {
        setIsSyncing(true);
        await syncPlaylists();
        playlistList = await fetchPlaylists();
        setIsSyncing(false);
      }

      setPlaylists(playlistList);

      // The playlist last opened may belong to another account (signed in with a different
      // music service since) or may be gone: then one is picked instead of showing an error.
      const lastOpened =
        savedPlaylistId && playlistList.some((playlist) => playlist.id === savedPlaylistId)
          ? savedPlaylistId
          : null;
      const songs = lastOpened
        ? await loadPlaylistTracks(lastOpened).catch(() => 0)
        : 0;
      if (songs === 0) {
        if (playlistList.length > 0) {
          // Nothing to show from the last one: open the playlist with songs in this language.
          await showPlaylistForLanguage(playlistList, lastOpened, { offerStarter: false });
        } else {
          setTracks([]);
        }
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load your home feed. Pull to retry.");
    } finally {
      setIsLoading(false);
      setIsSyncing(false);
      homeLoaded.current = true;
    }
  }, [loadPlaylistTracks, showPlaylistForLanguage]);

  useEffect(() => {
    loadHomeData();
  }, [loadHomeData]);

  // Pulled down: the songs shown are fetched again, then a sync with the music service is
  // offered. The sync is asked about because it can take a while.
  const [isRefreshing, setIsRefreshing] = useState(false);
  const refreshSongs = useCallback(async () => {
    const playlistList = await fetchPlaylists();
    setPlaylists(playlistList);
    const shown = shownPlaylistId.current;
    if (shown && playlistList.some((playlist) => playlist.id === shown)) {
      await loadPlaylistTracks(shown);
    }
  }, [loadPlaylistTracks]);
  const handleRefresh = useCallback(async () => {
    setIsRefreshing(true);
    try {
      await refreshSongs();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }
    } finally {
      setIsRefreshing(false);
    }
    Alert.alert("Sync your playlists?", "This fetches your playlists from your music service again.", [
      { text: "Not now", style: "cancel" },
      {
        text: "Sync",
        onPress: () => {
          setIsSyncing(true);
          syncPlaylists()
            .then(refreshSongs)
            .catch(() => Alert.alert("Could not sync", "Please try again in a moment."))
            .finally(() => setIsSyncing(false));
        },
      },
    ]);
  }, [refreshSongs]);

  // What the playlists held when they were last shown, to notice a song saved elsewhere.
  const shownPlaylists = useRef("");
  const homeLoaded = useRef(false);
  const shownPlaylistId = useRef<string | null>(null);
  useEffect(() => {
    shownPlaylistId.current = selectedPlaylistId;
  }, [selectedPlaylistId]);
  useEffect(() => {
    shownPlaylists.current = playlists
      .map((playlist) => `${playlist.id}:${playlist.track_count}`)
      .join(",");
  }, [playlists]);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      if (!homeLoaded.current) {
        return; // the first load is still running
      }
      fetchPlaylists()
        .then(async (latest) => {
          const now = latest.map((playlist) => `${playlist.id}:${playlist.track_count}`).join(",");
          const chosen = await getSelectedPlaylistId();
          // Saving a found song chooses the playlist of found songs, to show it here.
          const choseAnother = chosen !== shownPlaylistId.current;
          if (cancelled || (now === shownPlaylists.current && !choseAnother)) {
            return;
          }
          setPlaylists(latest);
          const stillThere = chosen && latest.some((playlist) => playlist.id === chosen);
          if (stillThere) {
            await loadPlaylistTracks(chosen);
          } else if (latest.length > 0) {
            await showPlaylistForLanguage(latest, null, { offerStarter: false });
          } else {
            setTracks([]);
            setSelectedPlaylistIdState(null);
          }
        })
        .catch(() => {});
      return () => {
        cancelled = true;
      };
    }, [loadPlaylistTracks, showPlaylistForLanguage]),
  );

  const handleLanguageSelect = useCallback(
    async (code: string) => {
      try {
        await updateLanguagePreference(code);
        setSelectedLanguageCode(code);
        await showPlaylistForLanguage(playlists, selectedPlaylistId);
      } catch {
        setLoadError("Could not update language preference.");
      }
    },
    [playlists, selectedPlaylistId, showPlaylistForLanguage],
  );

  // Coming back to Home: follow a language switched in Settings, and pick up a playlist
  // that was just followed from the starter screen.
  const studyLanguage = useStudyLanguage();
  const homeState = useRef({ playlists, selectedPlaylistId, selectedLanguageCode, isLoading });
  homeState.current = { playlists, selectedPlaylistId, selectedLanguageCode, isLoading };
  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      const state = homeState.current;
      if (state.isLoading) {
        return;
      }
      (async () => {
        const [storedPlaylistId, latestPlaylists] = await Promise.all([
          getSelectedPlaylistId(),
          fetchPlaylists(),
        ]);
        if (cancelled) {
          return;
        }
        const languageChanged =
          studyLanguage !== null && studyLanguage !== state.selectedLanguageCode;
        const playlistsChanged = latestPlaylists.length !== state.playlists.length;
        if (playlistsChanged) {
          setPlaylists(latestPlaylists);
        }
        if (languageChanged) {
          setSelectedLanguageCode(studyLanguage);
          await showPlaylistForLanguage(latestPlaylists, storedPlaylistId);
        } else if (
          storedPlaylistId &&
          storedPlaylistId !== state.selectedPlaylistId &&
          latestPlaylists.some((playlist) => playlist.id === storedPlaylistId)
        ) {
          await loadPlaylistTracks(storedPlaylistId);
        } else if (playlistsChanged) {
          await loadFilteredPlaylistCounts(latestPlaylists);
        }
      })().catch(() => {});
      return () => {
        cancelled = true;
      };
    }, [loadFilteredPlaylistCounts, loadPlaylistTracks, showPlaylistForLanguage, studyLanguage]),
  );

  const handleOpenPlaylistModal = useCallback(() => {
    setPlaylistModalVisible(true);

    if (playlists.length > 0 && Object.keys(filteredTrackCounts).length === 0) {
      loadFilteredPlaylistCounts(playlists);
    }
  }, [filteredTrackCounts, loadFilteredPlaylistCounts, playlists]);

  const handleDeletePlaylist = useCallback(
    (playlist: Playlist) => {
      Alert.alert(
        "Delete playlist?",
        `"${playlist.name}" is removed from Mimic. Cards you made from its songs stay.`,
        [
          { text: "Cancel", style: "cancel" },
          {
            text: "Delete",
            style: "destructive",
            onPress: () => {
              setPlaylistModalVisible(false);
              deleteGeneratedPlaylist(playlist.id)
                .then(() => loadHomeData())
                .catch(() => Alert.alert("Could not delete", "Please try again."));
            },
          },
        ],
      );
    },
    [loadHomeData],
  );

  const handlePlaylistSelect = useCallback(
    async (playlistId: string) => {
      try {
        await loadPlaylistTracks(playlistId);
      } catch {
        setLoadError("Could not load playlist tracks.");
      }
    },
    [loadPlaylistTracks],
  );

  // Today's work across every deck: the cards reviewed, out of those and the ones still left.
  const dailyGoal = reviewsToday + leftToday;
  const dailyProgress = reviewsToday;
  const streakDays = streak?.current_streak ?? 0;

  const handleRewardPress = useCallback(() => {
    router.push("/rewards");
  }, []);
  const selectedPlaylistName =
    playlists.find((playlist) => playlist.id === selectedPlaylistId)?.name ?? null;

  const emptyTracksMessage = useMemo(() => {
    if (searchQuery.trim()) {
      return "No tracks match your search.";
    }

    if (showSaved) {
      return "No saved songs yet. Songs you make flashcards from show up here.";
    }

    if (!selectedLanguageCode) {
      return "Choose a learning language to see songs.";
    }

    if (playlists.length === 0) {
      return "No playlists found yet.";
    }

    const languageName =
      selectedLanguage?.name ?? languageCodeToLabel(selectedLanguageCode);

    // How many songs the playlist holds in all, with or without lyrics.
    const imported =
      playlists.find((playlist) => playlist.id === selectedPlaylistId)?.track_count ?? 0;
    if (imported === 0) {
      return "This playlist has no songs yet. If you just signed in, they are still being brought in: come back in a minute.";
    }

    return `This playlist has ${imported} ${imported === 1 ? "song" : "songs"}, but none with ${languageName} lyrics yet.`;
  }, [
    playlists,
    selectedPlaylistId,
    playlists.length,
    searchQuery,
    selectedLanguage?.name,
    selectedLanguageCode,
    showSaved,
  ]);

  const handleVoiceSearch = async () => {
    if (isListening) {
      ExpoSpeechRecognitionModule.stop();
      return;
    }
    if (!ExpoSpeechRecognitionModule.isRecognitionAvailable()) {
      Alert.alert("Voice search is not available", "This phone has no speech recognition set up.");
      return;
    }
    const permission = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
    if (!permission.granted) {
      Alert.alert(
        "Microphone is off",
        "Allow the microphone for Mimic in your phone's settings to search by voice.",
      );
      return;
    }
    // Song titles are mostly in the language being studied, so listen in that language.
    ExpoSpeechRecognitionModule.start({
      lang: SPEECH_LOCALES[selectedLanguageCode ?? ""] ?? "en-US",
      interimResults: true,
      continuous: false,
    });
  };

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="px-4 pt-4">
        <View className="flex-row items-center justify-between">
          {/* A long name shrinks and is cut off rather than pushing the other buttons away. */}
          <View className="mr-2 flex-1 flex-row items-center border border-[#333333] px-3 py-2">
            <Text className="mr-2 flex-1 text-[15px] font-bold text-white" numberOfLines={1}>
              {user?.display_name ?? "Username"}
            </Text>
            <FontAwesome5 name={musicServiceBadge(musicService).icon} size={16} color="#1DB954" />
          </View>

          <View className="flex-row items-center gap-2">
            <Pressable
              className="flex-row items-center border border-[#333333] px-3 py-2 active:opacity-80"
              onPress={() => setLanguageModalVisible(true)}
            >
              {selectedLanguage?.flag_url ? (
                <Image
                  source={{ uri: selectedLanguage.flag_url }}
                  className="mr-2 h-4 w-5"
                  resizeMode="cover"
                />
              ) : null}
              <Text className="mr-1 text-[14px] font-bold text-white">
                {selectedLanguageCode
                  ? languageCodeToLabel(selectedLanguageCode)
                  : "—"}
              </Text>
              <FontAwesome5 name="chevron-down" size={12} color="#ffffff" />
            </Pressable>

            <Pressable
              className="flex-row items-center border border-[#333333] px-3 py-2 active:opacity-80"
              onPress={handleRewardPress}
              accessibilityRole="button"
              accessibilityLabel={`${streakDays} day streak`}
            >
              <FontAwesome5
                name="fire"
                size={14}
                color={streak?.reviewed_today ? "#ff8a3d" : "#ffffff"}
              />
              <Text className="ml-1 text-[14px] font-bold text-white">{streakDays}</Text>
              <Text className="ml-2 text-[14px] text-[#888888]">Reward</Text>
            </Pressable>
          </View>
        </View>

        <View className="mt-3 h-9 flex-row items-center border border-[#333333] px-3">
          <FontAwesome5 name="search" size={13} color="#666666" />
          <TextInput
            className="ml-2 flex-1 py-0 text-[14px] text-white"
            placeholder={isListening ? "Listening…" : "Search songs or lyrics"}
            placeholderTextColor="#666666"
            value={searchQuery}
            onChangeText={setSearchQuery}
          />
          <Pressable
            className="h-9 w-9 items-center justify-center active:opacity-70"
            style={{ marginRight: -12 }}
            onPress={handleVoiceSearch}
            accessibilityRole="button"
            accessibilityLabel={isListening ? "Stop listening" : "Search by voice"}
          >
            <FontAwesome5
              name="microphone"
              size={14}
              color={isListening ? "#1DB954" : "#888888"}
            />
          </Pressable>
        </View>

        <View className="mt-3 flex-row items-center gap-3">
          <Pressable
            className="flex-1 flex-row items-center border border-[#333333] px-4 py-3 active:opacity-80"
            onPress={handleOpenPlaylistModal}
          >
            <FontAwesome5
              name="list"
              size={14}
              color={selectedPlaylistName ? "#1DB954" : "#ffffff"}
            />
            <Text
              className={`ml-2 flex-1 text-[14px] font-bold ${
                selectedPlaylistName ? "text-[#1DB954]" : "text-white"
              }`}
              numberOfLines={1}
            >
              {selectedPlaylistName ?? "Choose playlist"}
            </Text>
          </Pressable>
          <Pressable
            className={`border p-3 active:opacity-80 ${
              showSaved ? "border-[#1DB954]" : "border-[#333333]"
            }`}
            onPress={() => setShowSaved((current) => !current)}
            accessibilityRole="button"
            accessibilityState={{ selected: showSaved }}
            accessibilityLabel="Songs with saved cards"
          >
            <FontAwesome5
              name="bookmark"
              size={16}
              solid={showSaved}
              color={showSaved ? "#1DB954" : "#ffffff"}
            />
          </Pressable>
        </View>
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
          {isSyncing ? (
            <Text className="mt-4 text-[14px] text-[#888888]">
              Syncing your playlists…
            </Text>
          ) : null}
        </View>
      ) : loadError ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">
            {loadError}
          </Text>
          <Pressable
            className="border border-white px-6 py-3 active:opacity-80"
            onPress={loadHomeData}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : (
        <ScrollView
          // The space above the first song is inside the list, so songs scroll right up to
          // the playlist row instead of disappearing behind an empty strip below it.
          className="flex-1 px-4"
          contentContainerClassName="pb-4 pt-4"
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={isRefreshing}
              onRefresh={handleRefresh}
              tintColor="#ffffff"
              colors={["#1DB954"]}
              progressBackgroundColor="#111111"
            />
          }
        >
          {filteredTracks.length === 0 ? (
            <View className="items-center py-16">
              <Text className="text-center text-[16px] text-[#888888]">
                {emptyTracksMessage}
              </Text>
              {appliedLanguageFilter && !showSaved && tracks.length === 0 && !searchQuery.trim() ? (
                <Text className="mt-3 text-center text-[14px] text-[#666666]">
                  Filtered by {languageCodeToLabel(appliedLanguageFilter)} lyrics
                </Text>
              ) : null}
              {selectedPlaylistId && !showSaved && tracks.length === 0 && !searchQuery.trim() ? (
                <SongsWithoutLyrics playlistId={selectedPlaylistId} onSongsFound={setTracks} />
              ) : null}
            </View>
          ) : (
            filteredTracks.map((track, index) => (
              <TrackRow
                key={track.id}
                track={track}
                onPress={() =>
                  router.push({
                    pathname: "/track/[spotifyTrackId]",
                    params: {
                      spotifyTrackId: track.spotify_track_id,
                      trackName: track.name,
                      artistName: track.artists.join(", "),
                    },
                  })
                }
              />
            ))
          )}
          {/* Any song can be studied, not only the ones in a playlist. */}
          {showSaved ? null : (
            <Pressable
              className="mt-2 flex-row items-center justify-center border border-[#333333] py-3 active:opacity-80"
              onPress={() =>
                router.push({
                  pathname: "/find-songs",
                  params: searchQuery.trim() ? { q: searchQuery.trim() } : {},
                })
              }
              accessibilityRole="button"
            >
              <FontAwesome5 name="search" size={13} color="#ffffff" />
              <Text className="ml-2 text-[14px] font-bold text-white" numberOfLines={1}>
                {searchQuery.trim()
                  ? `Search all songs for “${searchQuery.trim()}”`
                  : filteredTracks.length === 0
                    ? "Find a song to start with"
                    : "Find more songs"}
              </Text>
            </Pressable>
          )}
        </ScrollView>
      )}

      {/* No gap above: the song list runs straight under the box instead of ending in a dark strip. */}
      <View className="px-3 pb-1">
        {/* White behind the button, so no dark line shows between it and the border. */}
        <View className="border border-white bg-white">
          <View className="h-[22px] justify-center bg-black">
            <View
              className="absolute bottom-0 left-0 top-0 bg-[#1DB954]"
              style={{ width: `${dailyGoal > 0 ? (dailyProgress / dailyGoal) * 100 : 0}%` }}
            />
            <Text className="text-center text-[13px] font-bold text-white">
              {dailyGoal > 0 ? `${dailyProgress}/${dailyGoal}` : "No cards today"}
            </Text>
          </View>
          <Pressable
            className="flex-row items-center justify-center bg-white py-3.5 active:opacity-90"
            onPress={() => router.push("/review/daily")}
            accessibilityRole="button"
          >
            <Text className="mr-3 text-[19px] font-bold text-black">Daily Flashcards</Text>
            <FontAwesome5 name="layer-group" size={18} color="#000000" />
          </Pressable>
        </View>
      </View>

      <LanguagePickerModal
        visible={languageModalVisible}
        languages={languages}
        selectedCode={selectedLanguageCode}
        onClose={() => setLanguageModalVisible(false)}
        onSelect={handleLanguageSelect}
      />

      <PlaylistPickerModal
        visible={playlistModalVisible}
        playlists={playlists}
        selectedPlaylistId={selectedPlaylistId}
        filteredTrackCounts={filteredTrackCounts}
        languageLabel={
          selectedLanguageCode ? languageCodeToLabel(selectedLanguageCode) : null
        }
        isLoading={false}
        isLoadingCounts={isLoadingPlaylistCounts}
        onClose={() => setPlaylistModalVisible(false)}
        onSelect={handlePlaylistSelect}
        onCreate={() => router.push("/generate-playlist")}
        onDelete={handleDeletePlaylist}
      />

      <FirstTimeTutorial id="home" ready={!isLoading && !loadError} />
      <StatusBar style="light" />
    </View>
  );
}
