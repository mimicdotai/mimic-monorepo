import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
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
  FlashcardPreview,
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
import { fetchTrackMeaning, type TrackMeaning } from "../../lib/api/tracks";
import { useLyricsFlashcardCreation } from "../../lib/flashcards/useLyricsFlashcardCreation";
import {
  fetchTrackLyrics,
  syncLyrics,
  type Lyrics,
} from "../../lib/api/lyrics";
import { splitLyricsStanzas } from "../../lib/lyrics/formatLyrics";
import { useLyricWordTools } from "../../lib/lyrics/useLyricWordTools";
import { useLyricsTranslation } from "../../lib/lyrics/useLyricsTranslation";

function getTrackMeaningErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 404) {
      return "Lyrics are not available for this track yet.";
    }
    if (error.status === 503) {
      return "Meaning generation is not available right now.";
    }
    if (error.status === 504) {
      return "Meaning generation timed out. Please try again.";
    }
  }

  return "Could not load song meaning.";
}

export default function TrackDetailScreen() {
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{
    spotifyTrackId: string;
    trackName?: string;
    artistName?: string;
  }>();

  const spotifyTrackId = params.spotifyTrackId;

  const [lyrics, setLyrics] = useState<Lyrics | null>(null);
  const [activeTab, setActiveTab] = useState<SongDetailTab>("meaning");
  const [trackFlashcards, setTrackFlashcards] = useState<Flashcard[]>([]);
  const [isBookmarked, setIsBookmarked] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isFlashcardsLoading, setIsFlashcardsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [flashcardsError, setFlashcardsError] = useState<string | null>(null);
  const [flashcardsPreviewCard, setFlashcardsPreviewCard] =
    useState<Flashcard | null>(null);
  const [trackMeaning, setTrackMeaning] = useState<TrackMeaning | null>(null);
  const [isMeaningLoading, setIsMeaningLoading] = useState(false);
  const [meaningError, setMeaningError] = useState<string | null>(null);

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
        router.replace("/");
        return;
      }

      setLoadError("Could not load song details.");
    } finally {
      setIsLoading(false);
    }
  }, [spotifyTrackId]);

  const loadTrackMeaning = useCallback(async () => {
    if (!spotifyTrackId) {
      return;
    }

    setIsMeaningLoading(true);
    setMeaningError(null);

    try {
      const meaning = await fetchTrackMeaning(spotifyTrackId);
      setTrackMeaning(meaning);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/");
        return;
      }

      setTrackMeaning(null);
      setMeaningError(getTrackMeaningErrorMessage(error));
    } finally {
      setIsMeaningLoading(false);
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
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/");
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
    setTrackMeaning(null);
    setMeaningError(null);
  }, [spotifyTrackId]);

  useEffect(() => {
    if (
      activeTab === "meaning" &&
      spotifyTrackId &&
      trackMeaning?.spotify_track_id !== spotifyTrackId &&
      !isMeaningLoading
    ) {
      loadTrackMeaning();
    }
  }, [
    activeTab,
    spotifyTrackId,
    trackMeaning?.spotify_track_id,
    isMeaningLoading,
    loadTrackMeaning,
  ]);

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

  const {
    selection,
    isGenerating,
    previewCard,
    flashcardWords,
    handleWordPress,
    handleVersePress,
    handleCreateCard,
    closePreview,
  } = useLyricsFlashcardCreation({
    spotifyTrackId,
    stanzas,
    lyricsLanguage: lyrics?.lyrics_language,
    existingFlashcards: trackFlashcards,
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
  const translation = useLyricsTranslation({
    spotifyTrackId,
    active: hasLyricLines,
  });
  const wordTools = useLyricWordTools({
    spotifyTrackId,
    stanzas,
    language: lyrics?.lyrics_language,
    selection,
    translations: translation.translations,
  });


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

      <View className="px-4">
        <SongDetailTabs activeTab={activeTab} onTabChange={setActiveTab} />
      </View>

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
          className="flex-1 px-4 pt-6"
          contentContainerClassName="pb-6"
          showsVerticalScrollIndicator={false}
        >
          {activeTab === "meaning" ? (
            isMeaningLoading ? (
              <View className="items-center py-12">
                <ActivityIndicator color="#ffffff" size="large" />
                <Text className="mt-4 text-[16px] text-white">Loading meaning…</Text>
                <Text className="mt-2 text-center text-[14px] text-[#888888]">
                  Mimic may explore the lyrics the first time you open this tab
                </Text>
              </View>
            ) : meaningError ? (
              <View className="items-center py-8">
                <Text className="mb-4 text-center text-[16px] text-[#888888]">
                  {meaningError}
                </Text>
                <Pressable
                  className="border border-white px-6 py-3 active:opacity-80"
                  onPress={loadTrackMeaning}
                >
                  <Text className="text-[16px] font-bold text-white">Retry</Text>
                </Pressable>
              </View>
            ) : (
              <Text className="text-[16px] leading-7 text-white">
                {trackMeaning?.meaning}
              </Text>
            )
          ) : null}

          {activeTab === "lyrics" ? (
            stanzas.length > 0 ? (
              <View>
                <Text className="mb-6 text-[16px] leading-7 text-[#888888]">
                  Tap a word to select it, or press and hold a line to select
                  the whole line. Green words already have a saved card. Use
                  the translate button below to show English under every line.
                </Text>

                <TappableLyrics
                  stanzas={stanzas}
                  selectedId={selection?.id ?? null}
                  flashcardWords={flashcardWords}
                  translations={translation.translations}
                  lineTokens={wordTools.lineTokens}
                  highlight={wordTools.highlight}
                  onWordPress={handleWordPress}
                  onVersePress={handleVersePress}
                />

                {translation.translations ? (
                  <TranslationFootnote partial={translation.partial} />
                ) : null}

                {selection ? (
                  <View className="mt-8">
                    <FlashcardPreview
                      selection={selection}
                      onCreateCard={handleCreateCard}
                      disabled={isGenerating}
                      wordInfo={wordTools.wordInfo}
                    />
                  </View>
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

      {activeTab === "lyrics" ? (
        <View
          className="flex-row items-center gap-3 border-t border-[#222222] px-4 pt-4"
          style={{ paddingBottom: Math.max(insets.bottom, 16) }}
        >
          <Pressable
            className="flex-1 items-center border border-white py-4 active:opacity-80 disabled:opacity-50"
            disabled={isGenerating}
            onPress={handleCreateCard}
          >
            {isGenerating ? (
              <ActivityIndicator color="#ffffff" />
            ) : (
              <Text className="text-[16px] font-bold text-white">
                Create Flash card
              </Text>
            )}
          </Pressable>

          <TranslateButton
            status={translation.status}
            disabled={!hasLyricLines}
            onPress={translation.toggle}
          />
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
