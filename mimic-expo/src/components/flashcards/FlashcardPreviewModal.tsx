import { FontAwesome5 } from "@expo/vector-icons";
import { Alert, Modal, Pressable, Text, View } from "react-native";

import { useFlashcardSettings } from "../../lib/api/account";
import type { Flashcard } from "../../lib/api/flashcards";
import { reportSpeechFailure, speakText } from "../../lib/flashcards/audio";
import { useCardMoment, useLineEnd } from "../../lib/lyrics/useLyricTimings";
import { CardLineNote, CardLyricLine } from "./CardLyricLine";
import { LineClipControls } from "../track/LineClipControls";

type FlashcardPreviewModalProps = {
  card: Flashcard | null;
  visible: boolean;
  onClose: () => void;
};

export function FlashcardPreviewModal({
  card,
  visible,
  onClose,
}: FlashcardPreviewModalProps) {
  const startMs = useCardMoment({
    spotifyTrackId: card?.spotify_track_id,
    exampleLyric: card?.example_lyric,
    savedStartMs: card?.source.lyric_snippet_start_ms,
  });

  const endMs = useLineEnd(card?.spotify_track_id, startMs);
  const settings = useFlashcardSettings();

  if (!card) {
    return null;
  }

  // Read aloud with the phone's voice for the card's language.
  const speak = (text: string) => {
    speakText(text, card.language).catch(() => {
      reportSpeechFailure();
    });
  };

  const readingLabel = card.reading ? `(${card.reading})` : "";
  const romanization = settings.show_card_romanization !== false ? (card.romanization ?? null) : null;
  const isPhrase = card.selection_type === "verse";

  return (
    <Modal
      animationType="fade"
      transparent
      visible={visible}
      onRequestClose={onClose}
    >
      <Pressable
        className="flex-1 items-center justify-center bg-black/80 px-6"
        onPress={onClose}
      >
        <Pressable
          className="w-full border border-[#333333] bg-black px-5 py-6"
          onPress={(event) => event.stopPropagation()}
        >
          <View className="mb-4 flex-row items-center justify-between">
            <Text className="text-[11px] font-bold text-[#888888]">FRONT</Text>
            <Pressable
              className="h-11 w-11 items-center justify-center rounded-full border border-[#333333] active:opacity-70"
              onPress={() => speak(card.front_word)}
              accessibilityRole="button"
              accessibilityLabel="Hear the word"
            >
              <FontAwesome5 name="volume-up" size={15} color="#ffffff" />
            </Pressable>
          </View>
          <Text
            className={`text-center font-bold text-white ${
              isPhrase ? "text-[22px] leading-8" : "text-[32px]"
            }`}
          >
            {card.front_word}
          </Text>
          {!isPhrase && readingLabel ? (
            <Text className="mt-2 text-center text-[16px] text-[#888888]">
              {readingLabel}
            </Text>
          ) : null}
          {romanization ? (
            <Text className="mt-1 text-center text-[14px] italic text-[#aaaaaa]">{romanization}</Text>
          ) : null}

          <View className="my-6 h-px bg-[#333333]" />

          <Text className="mb-4 text-[11px] font-bold text-[#888888]">BACK</Text>
          <Text className="text-center text-[24px] font-bold text-white">
            {card.meaning}
          </Text>

          <View className="mt-6 flex-row items-center">
            <CardLyricLine
              className="flex-1 text-[14px] leading-6 text-[#888888]"
              lyric={card.example_lyric}
              frontWord={card.front_word}
              language={card.language}
            />
            {card.example_lyric.trim() ? (
              <Pressable
                className="ml-3 h-11 w-11 items-center justify-center rounded-full border border-[#333333] active:opacity-70"
                onPress={() => speak(card.example_lyric)}
                accessibilityRole="button"
                accessibilityLabel="Hear the line"
              >
                <FontAwesome5 name="volume-up" size={13} color="#ffffff" />
              </Pressable>
            ) : null}
          </View>
          <Text className="mt-2 text-[14px] leading-6 text-[#cccccc]">
            {card.example_translation}
          </Text>
          <CardLineNote notes={card.notes} />

          {startMs != null ? (
            <LineClipControls
              spotifyTrackId={card.spotify_track_id}
              startMs={startMs}
              endMs={endMs}
              spoken={{ text: card.example_lyric, language: card.language }}
            />
          ) : null}

          <Pressable
            className="mt-4 items-center border border-white py-4 active:opacity-80"
            onPress={onClose}
          >
            <Text className="text-[16px] font-bold text-white">Close</Text>
          </Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}
