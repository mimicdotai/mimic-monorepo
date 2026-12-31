import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import {
  TranslateButton,
  TranslationFootnote,
  TranslationNotice,
} from "../../components/track/LyricsTranslationControls";
import { FlashcardPreviewModal } from "../../components/flashcards/FlashcardPreviewModal";
import {
  FollowButton,
  LineButtons,
  TappableLyrics,
  TrackFlashcardsSection,
} from "../../components/track/SongDetailContent";
import { TrackImage } from "../../components/track/TrackImage";
import {
  SongDetailTabs,
  type SongDetailTab,
} from "../../components/track/SongDetailTabs";
import { ApiError } from "../../lib/api/client";
import { fetchFlashcards, type Flashcard } from "../../lib/api/flashcards";
import { useLyricsFlashcardCreation } from "../../lib/flashcards/useLyricsFlashcardCreation";
import { useMarkedWords } from "../../lib/flashcards/useMarkedWords";
import { KnownWordButton } from "../../components/track/KnownWordButton";
import {
  fetchTrackLyrics,
  syncLyrics,
  type Lyrics,
} from "../../lib/api/lyrics";
import {
  lyricLineKey,
  splitLyricsStanzas,
  verseSelectionId,
} from "../../lib/lyrics/formatLyrics";
import { asksForWordInfo } from "../../lib/lyrics/serverWords";
import { useScrollLock } from "../../lib/lyrics/useScrollLock";
import { useLyricTimings } from "../../lib/lyrics/useLyricTimings";
import { AddKeyWordsButton } from "../../components/track/AddKeyWordsButton";
import { useFollowAlong } from "../../lib/lyrics/useFollowAlong";
import { useLineLoop } from "../../lib/spotify/useLineLoop";
import { pausePlayback } from "../../lib/api/tracks";
import { reportSpeechFailure, speakText } from "../../lib/flashcards/audio";
import { cancelClipPause, pauseSpotify, playLineClip } from "../../lib/spotify/playMoment";
import { useLyricWordTools } from "../../lib/lyrics/useLyricWordTools";
import { useLyricsTranslation } from "../../lib/lyrics/useLyricsTranslation";
import { useFlashcardSettings } from "../../lib/api/account";
import { CreateCardButton } from "../../components/track/CreateCardButton";
import { useLyricWordInfo } from "../../lib/lyrics/wordTypes";
import { LyricsCredit } from "../../components/track/LyricsCredit";
import { openInStreaming, streamingServiceOf } from "../../lib/music/openInService";
import { musicServiceBadge, useMusicService } from "../../lib/music/service";

const NO_CARDS: Flashcard[] = [];

export default function TrackDetailScreen() {
  const insets = useSafeAreaInsets();
  const flashcardSettings = useFlashcardSettings();
  const showLyricsHelp = flashcardSettings.show_lyrics_help;
  const params = useLocalSearchParams<{
    spotifyTrackId: string;
    trackName?: string;
    artistName?: string;
    /** From the dictionary: the lyric line to open at and the word to select in it. */
    focusLine?: string;
    focusWord?: string;
  }>();

  const spotifyTrackId = params.spotifyTrackId;
  const musicService = useMusicService();

  const [lyrics, setLyrics] = useState<Lyrics | null>(null);
  const [activeTab, setActiveTab] = useState<SongDetailTab>("lyrics");
  const [trackFlashcards, setTrackFlashcards] = useState<Flashcard[]>([]);
  // Cards saved from other songs, for marking words the learner already has.
  const [otherFlashcards, setOtherFlashcards] = useState<Flashcard[]>([]);
  const [isBookmarked, setIsBookmarked] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isFlashcardsLoading, setIsFlashcardsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [flashcardsError, setFlashcardsError] = useState<string | null>(null);
  const [flashcardsPreviewCard, setFlashcardsPreviewCard] =
    useState<Flashcard | null>(null);

  const loadLyrics = useCallback(async () => {
    if (!spotifyTrackId) {
      setLoadError("Missing track id.");
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setLoadError(null);

    try {
      let data = await fetchTrackLyrics(spotifyTrackId);

      if (!data.lyrics_body) {
        await syncLyrics();
        data = await fetchTrackLyrics(spotifyTrackId);
      }

      setLyrics(data);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load song details.");
    } finally {
      setIsLoading(false);
    }
  }, [spotifyTrackId]);

  const loadTrackFlashcards = useCallback(async () => {
    if (!spotifyTrackId) {
      return;
    }

    setIsFlashcardsLoading(true);
    setFlashcardsError(null);

    try {
      const response = await fetchFlashcards({ includeSuspended: true });
      const cardsForTrack = response.flashcards.filter(
        (card) => card.spotify_track_id === spotifyTrackId,
      );

      setTrackFlashcards(cardsForTrack);
      setOtherFlashcards(
        response.flashcards.filter((card) => card.spotify_track_id !== spotifyTrackId),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setFlashcardsError("Could not load flashcards.");
    } finally {
      setIsFlashcardsLoading(false);
    }
  }, [spotifyTrackId]);

  useEffect(() => {
    loadLyrics();
  }, [loadLyrics]);

  useEffect(() => {
    if (activeTab === "flashcards" || activeTab === "lyrics") {
      loadTrackFlashcards();
    }
  }, [activeTab, loadTrackFlashcards]);

  useFocusEffect(
    useCallback(() => {
      if (activeTab === "flashcards" || activeTab === "lyrics") {
        loadTrackFlashcards();
      }
    }, [activeTab, loadTrackFlashcards]),
  );

  const trackName = lyrics?.track_name ?? params.trackName ?? "Song";
  const artistName = lyrics?.artist_name ?? params.artistName ?? "Artist";

  const stanzas = useMemo(
    () => (lyrics?.lyrics_body ? splitLyricsStanzas(lyrics.lyrics_body) : []),
    [lyrics?.lyrics_body],
  );

  const focus = useMemo(() => {
    const wanted = params.focusLine ? lyricLineKey(params.focusLine) : "";
    if (!wanted) {
      return null;
    }
    for (let stanzaIndex = 0; stanzaIndex < stanzas.length; stanzaIndex += 1) {
      const lineIndex = stanzas[stanzaIndex]
        .split("\n")
        .findIndex((line) => lyricLineKey(line) === wanted);
      if (lineIndex >= 0) {
        return {
          lineId: verseSelectionId(stanzaIndex, lineIndex),
          word: params.focusWord ?? "",
        };
      }
    }
    return null;
  }, [params.focusLine, params.focusWord, stanzas]);

  // Dragging across words must not scroll the page underneath.
  const scrollLock = useScrollLock();
  const timings = useLyricTimings(spotifyTrackId, stanzas);
  const lineLoop = useLineLoop(spotifyTrackId);
  const { follow, onLyricsLayout } = useFollowAlong({
    spotifyTrackId,
    lineStarts: timings.lineStarts,
    scrollRef: scrollLock.scrollRef,
    onBeforePlay: lineLoop.stopLoop,
  });
  const markedWords = useMarkedWords(lyrics?.lyrics_language);
  const {
    selection,
    isGenerating,
    previewCard,
    flashcardWords,
    knownWords,
    handleWordPress,
    handleVersePress,
    handleRangeSelect,
    handleCreateCard,
    closePreview,
  } = useLyricsFlashcardCreation({
    spotifyTrackId,
    stanzas,
    getStartMs: timings.startMsFor,
    lyricsLanguage: lyrics?.lyrics_language,
    existingFlashcards: trackFlashcards,
    knownFlashcards: flashcardSettings.highlight_known_words ? otherFlashcards : NO_CARDS,
    markedWords: markedWords.marked,
  });

  const handleOpenLyricsForFlashcard = useCallback(() => {
    if (!spotifyTrackId) {
      return;
    }

    router.push({
      pathname: "/track/lyrics/[spotifyTrackId]",
      params: {
        spotifyTrackId,
        trackName,
        artistName,
      },
    });
  }, [artistName, spotifyTrackId, trackName]);

  const activePreviewCard = previewCard ?? flashcardsPreviewCard;

  const hasLyricLines =
    activeTab === "lyrics" && !isLoading && !loadError && stanzas.length > 0;
  const canTranslate = lyrics?.translation_available !== false;
  const translation = useLyricsTranslation({
    spotifyTrackId,
    active: hasLyricLines && canTranslate,
  });
  const wordTools = useLyricWordTools({
    spotifyTrackId,
    stanzas,
    language: lyrics?.lyrics_language,
    selection,
    translations: translation.translations,
  });
  // Chinese words carry their class and rating already; other languages ask for theirs.
  const { kinds: wordKinds, ease: wordEase } = useLyricWordInfo(
    spotifyTrackId,
    stanzas.length > 0 && asksForWordInfo(lyrics?.lyrics_language),
  );
  // What the picked text means: a word's looked-up meaning, or a line's translation.
  const selectedMeaning = !selection
    ? null
    : wordTools.wordInfo?.selectionId === selection.id && wordTools.wordInfo.meaning
      ? wordTools.wordInfo.meaning
      : selection.translation;


  // The streaming app the song lives in, for opening it there.
  const streaming = musicServiceBadge(streamingServiceOf(musicService, spotifyTrackId ?? ""));
  const handleOpenInStreaming = async () => {
    if (!spotifyTrackId) {
      return;
    }
    if (follow.playing) {
      follow.onToggle(); // not two players at once
    }
    const words = {
      name: trackName === "Song" ? null : trackName,
      artist: artistName === "Artist" ? null : artistName,
    };
    if (!(await openInStreaming(musicService, spotifyTrackId, words))) {
      Alert.alert(
        `Could not open ${streaming.name}`,
        "This song could not be found there, or the app could not be opened.",
      );
    }
  };

  // Why the song has no Play button, when it has none, so that it does not look like a fault.
  // Nothing is said while the timings are still on their way.
  const noPlayAlong: "service" | "untimed" | null = follow.available
    ? null
    : !timings.playable
      ? "service"
      : timings.loaded
        ? "untimed"
        : null;

  // Play and the streaming-app button. The row scrolls away with the page, and is
  // held at the top only while the song plays or is paused, so it can be paused and taken
  // up again from any line.
  const showSongButtons =
    activeTab === "lyrics" && !isLoading && !loadError && stanzas.length > 0 && Boolean(spotifyTrackId);
  const songButtonsPinned =
    showSongButtons && follow.available && (follow.playing || follow.paused);
  const tabs = <SongDetailTabs activeTab={activeTab} onTabChange={setActiveTab} />;
  const songButtons = (
    <View className="flex-row items-stretch">
      {follow.available ? (
        <View className="mr-3 flex-1">
          <FollowButton follow={follow} />
        </View>
      ) : null}
      <Pressable
        className={`flex-row items-center justify-center border border-[#333333] active:opacity-70 ${
          follow.available ? "w-12" : "flex-1 py-3"
        }`}
        onPress={handleOpenInStreaming}
        accessibilityRole="button"
        accessibilityLabel={`Open the song in ${streaming.name}`}
      >
        <FontAwesome5 name={streaming.icon} size={follow.available ? 20 : 16} color="#ffffff" brand />
        {follow.available ? null : (
          <Text className="ml-3 text-[15px] font-bold text-white">
            Open in {streaming.name}
          </Text>
        )}
      </Pressable>
    </View>
  );

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center justify-between px-4 py-4">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => router.back()}
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>

        {spotifyTrackId ? (
          <TrackImage
            spotifyTrackId={spotifyTrackId}
            className="mx-3 h-10 w-10"
            imageSize={64}
            fallbackIconSize={14}
          />
        ) : null}

        <Text
          className="flex-1 text-center text-[18px] font-bold text-white"
          numberOfLines={1}
        >
          {trackName}
        </Text>

        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => setIsBookmarked((value) => !value)}
        >
          <FontAwesome5
            name="bookmark"
            size={18}
            color={isBookmarked ? "#1DB954" : "#ffffff"}
            solid={isBookmarked}
          />
        </Pressable>
      </View>

      {/* The tabs scroll away with the page; they only sit here while there is no page to scroll. */}
      {isLoading || loadError ? <View className="px-4">{tabs}</View> : null}

      {songButtonsPinned ? <View className="px-4 pb-3">{songButtons}</View> : null}

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : loadError ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">
            {loadError}
          </Text>
          <Pressable
            className="border border-white px-6 py-3 active:opacity-80"
            onPress={loadLyrics}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : (
        <ScrollView
          className="flex-1 px-4"
          contentContainerClassName="pb-6"
          showsVerticalScrollIndicator={false}
          ref={scrollLock.scrollRef}
          scrollEnabled={scrollLock.scrollEnabled}
        >
          <View className="mb-6">{tabs}</View>
          {activeTab === "lyrics" ? (
            stanzas.length > 0 ? (
              <View onLayout={onLyricsLayout}>
                {showLyricsHelp ? (
                  <Text className="mb-6 text-[16px] leading-7 text-[#888888]">
                    Tap a word to select it. Press and hold, then drag, to select
                    several words, or hold without moving to select the whole
                    line. Green words already have a saved card. Use
                    the translate button below to show English under every line.
                  </Text>
                ) : null}

                {showSongButtons && !songButtonsPinned ? (
                  <View className="mb-3">
                    {songButtons}
                    {noPlayAlong ? (
                      <Text className="mt-2 text-[13px] leading-5 text-[#888888]">
                        {noPlayAlong === "untimed"
                          ? "Lyrics only: these lyrics come without timings, so this song cannot be played along here."
                          : `Lyrics only: Mimic cannot play this song with ${musicServiceBadge(musicService).name}, so there is no play-along.`}
                        {" Reading, translating and making cards all still work."}
                      </Text>
                    ) : null}
                  </View>
                ) : null}
                {spotifyTrackId ? (
                  <AddKeyWordsButton
                    spotifyTrackId={spotifyTrackId}
                    onAdded={() => void loadTrackFlashcards()}
                  />
                ) : null}
                <TappableLyrics
                  stanzas={stanzas}
                  selectedId={selection?.id ?? null}
                  flashcardWords={flashcardWords}
                  knownWords={knownWords}
                  translations={translation.translations}
                  lineTokens={wordTools.lineTokens}
                  romanizations={wordTools.romanizations}
                  wordKinds={wordKinds}
                wordEase={wordEase}
                  highlight={wordTools.highlight}
                  onWordPress={handleWordPress}
                  onVersePress={handleVersePress}
                  onRangeSelect={handleRangeSelect}
                  onDragActiveChange={scrollLock.setScrollLocked}
                  follow={follow}
                  followButtonOutside
                  focus={focus}
                  title={trackName === "Song" ? null : trackName}
                  titleTranslation={translation.titleTranslation}
                />
                <LyricsCredit hasTranslation={Boolean(translation.translations)} />

                {translation.translations ? (
                  <TranslationFootnote partial={translation.partial} />
                ) : null}
              </View>
            ) : (
              <Text className="text-[16px] leading-7 text-[#888888]">
                Lyrics are not available for this track yet.
              </Text>
            )
          ) : null}

          {activeTab === "flashcards" ? (
            <TrackFlashcardsSection
              flashcards={trackFlashcards}
              isLoading={isFlashcardsLoading}
              loadError={flashcardsError}
              onRetry={loadTrackFlashcards}
              onCreateCard={handleOpenLyricsForFlashcard}
              onCardPress={setFlashcardsPreviewCard}
            />
          ) : null}
        </ScrollView>
      )}

      {activeTab === "lyrics" && isGenerating ? (
        <View className="absolute inset-0 z-10 items-center justify-center bg-black/80">
          <ActivityIndicator color="#ffffff" size="large" />
          <Text className="mt-4 text-[16px] text-white">Generating card…</Text>
          <Text className="mt-2 text-[14px] text-[#888888]">
            Mimic is filling in meaning and reading
          </Text>
        </View>
      ) : null}

      {activeTab === "lyrics" ? (
        <TranslationNotice message={translation.notice} />
      ) : null}

      {/* The song controls for the picked line stay on screen, above the card button. */}
      {activeTab === "lyrics" && selection && flashcardSettings.show_line_buttons !== false ? (
        <View className="px-4 pb-2 pt-3">
          <LineButtons
            startMs={timings.startMsFor(selection)}
            spotifyTrackId={spotifyTrackId}
            onPause={() => {
              lineLoop.stopLoop();
              void pauseSpotify();
            }}
            onPlayFrom={(ms) => {
              if (spotifyTrackId) {
                lineLoop.stopLoop();
                void playLineClip(spotifyTrackId, ms, timings.endMsFor(ms), {
                  text: selection.text,
                  language: lyrics?.lyrics_language,
                });
              }
            }}
            onSay={() => {
              // The plain voice is heard on its own: the song stops first.
              lineLoop.stopLoop();
              cancelClipPause();
              pausePlayback().catch(() => {});
              speakText(selection.text, lyrics?.lyrics_language).catch(() => {
                reportSpeechFailure();
              });
            }}
          />
        </View>
      ) : null}

      {activeTab === "lyrics" ? (
        <View
          className={`flex-row items-center gap-3 px-4 pt-4 ${
            activeTab === "lyrics" && selection && flashcardSettings.show_line_buttons !== false
              ? ""
              : "border-t border-[#222222]"
          }`}
          style={{ paddingBottom: Math.max(insets.bottom, 16) }}
        >
          <CreateCardButton
            selectedText={selection?.text ?? null}
            meaning={selectedMeaning}
            isGenerating={isGenerating}
            onPress={handleCreateCard}
          />

          {selection?.id.startsWith("word:") ? (
            <KnownWordButton
              word={selection.text}
              isMarked={markedWords.isMarked(selection.text)}
              onPress={() => markedWords.toggle(selection.text, wordTools.selectedBaseForm)}
            />
          ) : null}

          {canTranslate ? (
            <TranslateButton
              status={translation.status}
              disabled={!hasLyricLines}
              onPress={translation.toggle}
            />
          ) : null}
        </View>
      ) : null}

      <FlashcardPreviewModal
        card={activePreviewCard}
        visible={activePreviewCard !== null}
        onClose={() => {
          closePreview();
          setFlashcardsPreviewCard(null);
        }}
      />

      <StatusBar style="light" />
    </View>
  );
}
