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

import { FlashcardPreviewModal } from "../../../components/flashcards/FlashcardPreviewModal";
import {
  FlashcardPreview,
  TappableLyrics,
} from "../../../components/track/SongDetailContent";
import { TrackImage } from "../../../components/track/TrackImage";
import { ApiError } from "../../../lib/api/client";
import { fetchFlashcards, type Flashcard } from "../../../lib/api/flashcards";
import { useLyricsFlashcardCreation } from "../../../lib/flashcards/useLyricsFlashcardCreation";
import {
  fetchTrackLyrics,
  syncLyrics,
  type Lyrics,
} from "../../../lib/api/lyrics";
import { splitLyricsStanzas } from "../../../lib/lyrics/formatLyrics";

export default function TrackLyricsScreen() {
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{
    spotifyTrackId: string;
    trackName?: string;
    artistName?: string;
  }>();

  const spotifyTrackId = params.spotifyTrackId;

  const [lyrics, setLyrics] = useState<Lyrics | null>(null);
  const [trackFlashcards, setTrackFlashcards] = useState<Flashcard[]>([]);
  const [isBookmarked, setIsBookmarked] = useState(false);
  const [showTranslation, setShowTranslation] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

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

      setLoadError("Could not load lyrics.");
    } finally {
      setIsLoading(false);
    }
  }, [spotifyTrackId]);

  const loadTrackFlashcards = useCallback(async () => {
    if (!spotifyTrackId) {
      return;
    }

    try {
      const response = await fetchFlashcards({ includeSuspended: true });
      setTrackFlashcards(
        response.flashcards.filter(
          (card) => card.spotify_track_id === spotifyTrackId,
        ),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/");
      }
    }
  }, [spotifyTrackId]);

  useEffect(() => {
    loadLyrics();
  }, [loadLyrics]);

  useFocusEffect(
    useCallback(() => {
      loadTrackFlashcards();
    }, [loadTrackFlashcards]),
  );

  const trackName = lyrics?.track_name ?? params.trackName ?? "Song";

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
          contentContainerClassName="pb-6 pt-2"
          showsVerticalScrollIndicator={false}
        >
          <Text className="mb-6 text-[16px] leading-7 text-[#888888]">
            Create and tap flashcards here. Tap a word to select it, or press
            and hold a line to select the full verse. Green words already have a
            saved card.
          </Text>

          {stanzas.length > 0 ? (
            <View>
              <TappableLyrics
                stanzas={stanzas}
                selectedId={selection?.id ?? null}
                flashcardWords={flashcardWords}
                onWordPress={handleWordPress}
                onVersePress={handleVersePress}
              />
              {showTranslation ? (
                <Text className="mt-8 text-[14px] leading-6 text-[#888888]">
                  Line-by-line translations will appear here once the
                  translation API is connected.
                </Text>
              ) : null}
            </View>
          ) : (
            <Text className="text-[16px] leading-7 text-[#888888]">
              Lyrics are not available for this track yet.
            </Text>
          )}

          {selection ? (
            <View className="mt-8">
              <FlashcardPreview
                selection={selection}
                onCreateCard={handleCreateCard}
                disabled={isGenerating}
              />
            </View>
          ) : null}
        </ScrollView>
      )}

      {isGenerating ? (
        <View className="absolute inset-0 z-10 items-center justify-center bg-black/80">
          <ActivityIndicator color="#ffffff" size="large" />
          <Text className="mt-4 text-[16px] text-white">Generating card…</Text>
          <Text className="mt-2 text-[14px] text-[#888888]">
            Mimic is filling in meaning, reading, and audio
          </Text>
        </View>
      ) : null}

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

        <Pressable
          className={`h-[52px] w-[52px] items-center justify-center border active:opacity-80 ${
            showTranslation ? "border-[#1DB954] bg-[#1DB954]/10" : "border-white"
          }`}
          onPress={() => setShowTranslation((value) => !value)}
        >
          <FontAwesome5
            name="language"
            size={18}
            color={showTranslation ? "#1DB954" : "#ffffff"}
          />
        </Pressable>
      </View>

      <FlashcardPreviewModal
        card={previewCard}
        visible={previewCard !== null}
        onClose={closePreview}
      />

      <StatusBar style="light" />
    </View>
  );
}
