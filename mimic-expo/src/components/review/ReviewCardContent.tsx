import { updateFlashcardSettings, useFlashcardSettings } from "../../lib/api/account";
import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text, View } from "react-native";

import { gradeTypedAnswer } from "../../lib/flashcards/checkAnswer";
import { useCardMoment, useLineEnd } from "../../lib/lyrics/useLyricTimings";
import { CardLineNote, CardLyricLine } from "../flashcards/CardLyricLine";
import { KanjiBreakdown } from "../flashcards/KanjiBreakdown";
import { LineClipControls } from "../track/LineClipControls";
import type { FlashcardSelectionType, ReviewQueueCard } from "../../lib/api/flashcards";

type ReviewCardContentProps = {
  card: ReviewQueueCard;
  selectionType: FlashcardSelectionType;
  side: "front" | "back";
  onPlayAudio: () => void;
  canPlayAudio: boolean;
  /** Whether the reading is shown before the answer is revealed. */
  showReadingOnQuestion?: boolean;
  /** What the learner typed before turning the card, when they review by typing. */
  typedAnswer?: string;
};

const TYPED_RESULT = {
  correct: { label: "Correct", icon: "check", color: "#1DB954" },
  close: { label: "Almost", icon: "equals", color: "#f5c542" },
  wrong: { label: "Not quite", icon: "times", color: "#ef4444" },
} as const;

/** The typed answer with its verdict, shown above the real answer. */
function TypedAnswerResult({ typed, meaning }: { typed: string; meaning: string }) {
  if (!typed.trim()) {
    return null;
  }
  const result = TYPED_RESULT[gradeTypedAnswer(typed, meaning)];
  return (
    <View
      className="mb-8 w-full flex-row items-center border px-4 py-3"
      style={{ borderColor: result.color }}
      accessibilityLabel={`${result.label}. You typed ${typed}`}
    >
      <FontAwesome5 name={result.icon} size={14} color={result.color} />
      <View className="ml-3 flex-1">
        <Text className="text-[11px] font-bold uppercase tracking-wide" style={{ color: result.color }}>
          {result.label}
        </Text>
        <Text className="mt-0.5 text-[16px] text-white">{typed.trim()}</Text>
      </View>
    </View>
  );
}

export function ReviewCardContent({
  card,
  selectionType,
  side,
  onPlayAudio,
  canPlayAudio,
  showReadingOnQuestion = true,
  typedAnswer,
}: ReviewCardContentProps) {
  const readingLabel = card.reading ? `(${card.reading})` : "";
  const settings = useFlashcardSettings();
  const romanization = settings.show_card_romanization !== false ? (card.romanization ?? null) : null;
  const isWord = selectionType === "word";
  // Reversed: the question is the meaning and the learner recalls the word.
  const reversed = settings.reverse_cards === true;
  const showLyric = settings.show_card_lyric === true;
  // Saved with the other card settings, so it holds for every card until it is switched back.
  const setShowLyric = (next: boolean) => {
    updateFlashcardSettings({ ...settings, show_card_lyric: next }).catch(() => {});
  };
  const startMs = useCardMoment({
    spotifyTrackId: card.source?.spotify_track_id,
    exampleLyric: card.example_lyric,
    savedStartMs: card.source?.lyric_snippet_start_ms,
  });
  const endMs = useLineEnd(card.source?.spotify_track_id, startMs);
  const playInSong =
    startMs !== null && card.source?.spotify_track_id ? (
      <LineClipControls
        spotifyTrackId={card.source.spotify_track_id}
        startMs={startMs}
        endMs={endMs}
        spoken={{ text: card.example_lyric, language: card.language }}
      />
    ) : null;

  const lyricLabel = card.source?.spotify_track_id === "mimic.sentence" ? "Example" : "From lyrics";

  if (side === "front" && reversed) {
    // Nothing here may give the word away: no reading, no lyric line, no audio.
    return (
      <View className="items-center px-2">
        <View className="mb-8 h-16 w-16 items-center justify-center rounded-full border border-[#222222] opacity-40">
          <FontAwesome5 name="volume-mute" size={20} color="#888888" />
        </View>

        <Text className="mb-2 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
          {isWord ? "What is the word for" : "How do you say"}
        </Text>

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

        {isWord && card.example_translation ? (
          <View className="mt-10 w-full border-t border-[#333333] pt-8">
            <Text className="mb-2 text-center text-[11px] font-bold uppercase tracking-wide text-[#888888]">
              As in
            </Text>
            <Text className="text-center text-[16px] leading-7 text-[#cccccc]">
              {card.example_translation}
            </Text>
          </View>
        ) : null}
      </View>
    );
  }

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
          selectable
          className={`text-center font-bold text-white ${
            isWord ? "text-[40px]" : "text-[24px] leading-9"
          }`}
        >
          {card.front_word}
        </Text>

        {isWord && readingLabel && showReadingOnQuestion ? (
          <Text className="mt-3 text-[18px] text-[#888888]">{readingLabel}</Text>
        ) : null}
        {romanization && showReadingOnQuestion ? (
          <Text selectable className="mt-1 text-center text-[14px] italic text-[#aaaaaa]">{romanization}</Text>
        ) : null}

        <View className="mt-10 w-full border-t border-[#333333] pt-8">
          {showLyric ? (
            <>
              <View className="mb-2 flex-row items-center justify-center">
                <Text className="text-[11px] font-bold uppercase tracking-wide text-[#888888]">
                  {lyricLabel}
                </Text>
                <Pressable
                  accessibilityLabel="Hide the lyric line on questions"
                  className="ml-3 flex-row items-center border border-[#333333] px-2 py-1 active:opacity-70"
                  hitSlop={10}
                  onPress={() => setShowLyric(false)}
                >
                  <FontAwesome5 name="eye-slash" size={10} color="#888888" />
                  <Text className="ml-1.5 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
                    Remove
                  </Text>
                </Pressable>
              </View>
              <CardLyricLine
                className="text-center text-[18px] leading-8 text-white"
                lyric={card.example_lyric}
                frontWord={card.front_word}
                language={card.language}
              />
            </>
          ) : (
            <Pressable
              accessibilityLabel="Show the lyric line on questions"
              className="flex-row items-center justify-center self-center border border-[#333333] px-3 py-2 active:opacity-70"
              hitSlop={8}
              onPress={() => setShowLyric(true)}
            >
              <FontAwesome5 name="eye" size={11} color="#888888" />
              <Text className="ml-2 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
                {lyricLabel === "Example" ? "Show example" : "Show lyric line"}
              </Text>
            </Pressable>
          )}
          {playInSong}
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

      {typedAnswer !== undefined ? (
        <TypedAnswerResult
          typed={typedAnswer}
          // Reversed, the word is the answer; it may be typed in its own script, as its
          // reading or in Latin letters.
          meaning={
            reversed
              ? [card.front_word, card.reading, card.romanization].filter(Boolean).join(", ")
              : card.meaning
          }
        />
      ) : null}

      <Text className="mb-2 text-[11px] font-bold uppercase tracking-wide text-[#888888]">
        Answer
      </Text>

      {reversed ? (
        <>
          <Text
            selectable
            className={`text-center font-bold text-white ${
              isWord ? "text-[40px]" : "text-[24px] leading-9"
            }`}
          >
            {card.front_word}
          </Text>
          {isWord && readingLabel ? (
            <Text selectable className="mt-3 text-center text-[18px] text-[#888888]">{readingLabel}</Text>
          ) : null}
          {romanization ? (
            <Text selectable className="mt-1 text-center text-[14px] italic text-[#aaaaaa]">{romanization}</Text>
          ) : null}
          <Text className="mt-4 text-center text-[20px] font-bold leading-7 text-white">
            {card.meaning}
          </Text>
        </>
      ) : (
        <>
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

          <Text selectable className="mt-4 text-center text-[22px] font-bold text-white">
            {card.front_word}
          </Text>
          {isWord && readingLabel ? (
            <Text selectable className="mt-2 text-center text-[16px] text-[#888888]">{readingLabel}</Text>
          ) : null}
          {romanization ? (
            <Text selectable className="mt-1 text-center text-[14px] italic text-[#aaaaaa]">{romanization}</Text>
          ) : null}
        </>
      )}

      <View className="mt-10 w-full border-t border-[#333333] pt-8">
        <CardLyricLine
          className="text-center text-[18px] leading-8 text-white"
          lyric={card.example_lyric}
          frontWord={card.front_word}
          language={card.language}
        />
        <Text className="mt-4 text-center text-[16px] leading-7 text-[#cccccc]">
          {card.example_translation}
        </Text>
        <CardLineNote notes={card.notes} />
        {playInSong}
      </View>
      {isWord ? <KanjiBreakdown word={card.front_word} language={card.language} /> : null}
    </View>
  );
}
