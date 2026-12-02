import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text, View } from "react-native";

import { useCardMoment, useLineEnd } from "../../lib/lyrics/useLyricTimings";
import { formatTimestamp, pauseSpotify, playLineClip } from "../../lib/spotify/playMoment";
import type { FlashcardSelectionType, ReviewQueueCard } from "../../lib/api/flashcards";

type ReviewCardContentProps = {
  card: ReviewQueueCard;
  selectionType: FlashcardSelectionType;
  side: "front" | "back";
  onPlayAudio: () => void;
  canPlayAudio: boolean;
  /** Whether the reading is shown before the answer is revealed. */
  showReadingOnQuestion?: boolean;
};

export function ReviewCardContent({
  card,
  selectionType,
  side,
  onPlayAudio,
  canPlayAudio,
  showReadingOnQuestion = true,
}: ReviewCardContentProps) {
  const readingLabel = card.reading ? `(${card.reading})` : "";
  const isWord = selectionType === "word";
  const startMs = useCardMoment({
    spotifyTrackId: card.source?.spotify_track_id,
    exampleLyric: card.example_lyric,
    savedStartMs: card.source?.lyric_snippet_start_ms,
  });
  const endMs = useLineEnd(card.source?.spotify_track_id, startMs);
  const playInSong =
    startMs !== null && card.source?.spotify_track_id ? (
      <Pressable
        className="mt-6 flex-row items-center justify-center self-center border border-[#1DB954] px-5 py-3 active:opacity-80"
        onPress={() => void playLineClip(card.source.spotify_track_id, startMs, endMs)}
        accessibilityRole="button"
      >
        <FontAwesome5 name="play" size={11} color="#1DB954" />
        <Text className="ml-3 text-[14px] font-bold text-[#1DB954]">
          Play line from {formatTimestamp(startMs)}
        </Text>
      </Pressable>
    ) : null;
  const pauseButton = playInSong ? (
    <Pressable
      className="mt-3 flex-row items-center justify-center self-center border border-[#555555] px-5 py-3 active:opacity-80"
      onPress={() => void pauseSpotify()}
      accessibilityRole="button"
    >
      <FontAwesome5 name="pause" size={11} color="#cccccc" />
      <Text className="ml-3 text-[14px] font-bold text-[#cccccc]">Pause Spotify</Text>
    </Pressable>
  ) : null;

  if (side === "front") {
    return (
      <View className="items-center px-2">
        <Pressable
          className="mb-8 h-16 w-16 items-center justify-center rounded-full border border-[#333333] active:opacity-80 disabled:opacity-40"
          disabled={!canPlayAudio}
          onPress={onPlayAudio}
        >
          <FontAwesome5 name="volume-up" size={20} color="#ffffff" />
        </Pressable>

        <Text className="mb-2 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
          Question
        </Text>

        <Text
          className={`text-center font-bold text-white ${
            isWord ? "text-[40px]" : "text-[24px] leading-9"
          }`}
        >
          {card.front_word}
        </Text>

        {isWord && readingLabel && showReadingOnQuestion ? (
          <Text className="mt-3 text-[18px] text-[#888888]">{readingLabel}</Text>
        ) : null}

        <View className="mt-10 w-full border-t border-[#333333] pt-8">
          <Text className="mb-2 text-center text-[11px] font-bold uppercase tracking-wide text-[#888888]">
            From lyrics
          </Text>
          <Text className="text-center text-[18px] leading-8 text-white">
            {card.example_lyric}
          </Text>
          {playInSong}
          {pauseButton}
        </View>
      </View>
    );
  }

  return (
    <View className="items-center px-2">
      <Pressable
        className="mb-8 h-16 w-16 items-center justify-center rounded-full border border-[#333333] active:opacity-80 disabled:opacity-40"
        disabled={!canPlayAudio}
        onPress={onPlayAudio}
      >
        <FontAwesome5 name="volume-up" size={20} color="#ffffff" />
      </Pressable>

      <Text className="mb-2 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
        Answer
      </Text>

      {/* Long dictionary meanings get smaller type so the card stays readable. */}
      <Text
        className={`text-center font-bold text-white ${
          card.meaning.length > 70
            ? "text-[20px] leading-7"
            : card.meaning.length > 30
              ? "text-[26px] leading-9"
              : "text-[36px]"
        }`}
      >
        {card.meaning}
      </Text>

      <Text className="mt-4 text-center text-[22px] font-bold text-white">
        {card.front_word}
      </Text>
      {isWord && readingLabel ? (
        <Text className="mt-2 text-center text-[16px] text-[#888888]">{readingLabel}</Text>
      ) : null}

      <View className="mt-10 w-full border-t border-[#333333] pt-8">
        <Text className="text-center text-[18px] leading-8 text-white">
          {card.example_lyric}
        </Text>
        <Text className="mt-4 text-center text-[16px] leading-7 text-[#cccccc]">
          {card.example_translation}
        </Text>
        {playInSong}
        {pauseButton}
      </View>
    </View>
  );
}
