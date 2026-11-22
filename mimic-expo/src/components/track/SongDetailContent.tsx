import { ActivityIndicator, Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";
import {
  lyricLineKey,
  tokenizeLyricLine,
  verseSelectionId,
  wordSelectionId,
  type LyricsSelection,
} from "../../lib/lyrics/formatLyrics";

type ReadOnlyLyricsProps = {
  stanzas: string[];
};

export function ReadOnlyLyrics({ stanzas }: ReadOnlyLyricsProps) {
  return (
    <View>
      {stanzas.map((stanza, stanzaIndex) => (
        <View key={`stanza-${stanzaIndex}`} className={stanzaIndex > 0 ? "mt-8" : ""}>
          {stanza.split("\n").map((line, lineIndex) => (
            <Text
              key={`line-${stanzaIndex}-${lineIndex}`}
              className="mb-2 text-[18px] leading-8 text-white"
            >
              {line}
            </Text>
          ))}
        </View>
      ))}
    </View>
  );
}

type FlashcardCreateSectionProps = {
  onCreateCard: () => void;
};

export function FlashcardCreateSection({ onCreateCard }: FlashcardCreateSectionProps) {
  return (
    <Pressable
      className="items-center border border-white py-4 active:opacity-80"
      onPress={onCreateCard}
    >
      <Text className="text-[16px] font-bold text-white">Create flashcard</Text>
    </Pressable>
  );
}

type TrackFlashcardsSectionProps = {
  flashcards: Flashcard[];
  isLoading: boolean;
  loadError: string | null;
  onRetry: () => void;
  onCreateCard: () => void;
  onCardPress?: (card: Flashcard) => void;
};

function TrackFlashcardItem({
  card,
  onPress,
}: {
  card: Flashcard;
  onPress?: () => void;
}) {
  const typeLabel = card.selection_type === "word" ? "Word" : "Line";
  const readingLabel = card.reading ? `(${card.reading})` : "";

  const content = (
    <>
      <View className="flex-row items-start justify-between">
        <Text className="text-[11px] font-bold uppercase tracking-wide text-[#888888]">
          {typeLabel}
        </Text>
        <View className="h-7 min-w-[40px] items-center justify-center rounded-full border border-dashed border-[#1DB954] px-2">
          <Text className="text-[11px] font-bold text-[#1DB954]">
            {card.reps_completed}/{card.reps_total}
          </Text>
        </View>
      </View>

      <Text className="mt-3 text-[24px] font-bold text-white">{card.front_word}</Text>
      {readingLabel ? (
        <Text className="mt-1 text-[15px] text-[#888888]">{readingLabel}</Text>
      ) : null}

      <Text className="mt-3 text-[18px] font-bold text-white">{card.meaning}</Text>

      <Text className="mt-3 text-[14px] leading-6 text-[#888888]" numberOfLines={2}>
        {card.example_lyric}
      </Text>

      {card.is_suspended ? (
        <Text className="mt-3 text-[12px] font-bold uppercase tracking-wide text-[#888888]">
          Suspended
        </Text>
      ) : null}
    </>
  );

  if (onPress) {
    return (
      <Pressable
        className="border border-[#333333] px-4 py-4 active:opacity-80"
        onPress={onPress}
      >
        {content}
      </Pressable>
    );
  }

  return <View className="border border-[#333333] px-4 py-4">{content}</View>;
}

export function TrackFlashcardsSection({
  flashcards,
  isLoading,
  loadError,
  onRetry,
  onCreateCard,
  onCardPress,
}: TrackFlashcardsSectionProps) {
  if (isLoading) {
    return (
      <View className="items-center py-12">
        <ActivityIndicator color="#ffffff" />
      </View>
    );
  }

  if (loadError) {
    return (
      <View className="items-center py-8">
        <Text className="mb-4 text-center text-[16px] text-[#888888]">{loadError}</Text>
        <Pressable
          className="border border-white px-6 py-3 active:opacity-80"
          onPress={onRetry}
        >
          <Text className="text-[16px] font-bold text-white">Retry</Text>
        </Pressable>
      </View>
    );
  }

  return (
    <View>
      {flashcards.length === 0 ? (
        <Text className="text-[16px] leading-7 text-[#888888]">
          No flashcards for this song yet. Create one from the lyrics.
        </Text>
      ) : (
        <View className="gap-3">
          {flashcards.map((card) => (
            <TrackFlashcardItem
              key={card.id}
              card={card}
              onPress={onCardPress ? () => onCardPress(card) : undefined}
            />
          ))}
        </View>
      )}

      <View className="mt-6">
        <FlashcardCreateSection onCreateCard={onCreateCard} />
      </View>
    </View>
  );
}

type TappableLyricsProps = {
  stanzas: string[];
  selectedId: string | null;
  flashcardWords?: Set<string>;
  /** Lyric line key -> English translation; shown under each line when set. */
  translations?: ReadonlyMap<string, string> | null;
  onWordPress: (
    word: string,
    stanzaIndex: number,
    lineIndex: number,
    tokenIndex: number,
  ) => void;
  onVersePress: (verse: string, stanzaIndex: number, lineIndex: number) => void;
};

export function TappableLyrics({
  stanzas,
  selectedId,
  flashcardWords,
  translations,
  onWordPress,
  onVersePress,
}: TappableLyricsProps) {
  return (
    <View>
      {stanzas.map((stanza, stanzaIndex) => (
        <View key={`stanza-${stanzaIndex}`} className={stanzaIndex > 0 ? "mt-8" : ""}>
          {stanza.split("\n").map((line, lineIndex) => {
            const verseId = verseSelectionId(stanzaIndex, lineIndex);
            const isVerseSelected = selectedId === verseId;
            const tokens = tokenizeLyricLine(line);
            const selectVerse = () => onVersePress(line, stanzaIndex, lineIndex);
            const lineKey = lyricLineKey(line);
            const candidate = translations?.get(lineKey);
            // A translation identical to the line adds nothing.
            const translation =
              candidate && candidate.toLowerCase() !== lineKey.toLowerCase()
                ? candidate
                : null;

            return (
              <Pressable
                key={`line-${stanzaIndex}-${lineIndex}`}
                accessibilityLabel={
                  translation ? `${line}. Translation: ${translation}` : undefined
                }
                className={`rounded-sm px-0.5 active:opacity-90 ${
                  translations ? "mb-4" : "mb-2"
                } ${isVerseSelected ? "bg-white/20" : ""}`}
                delayLongPress={450}
                onLongPress={selectVerse}
              >
                <View className="flex-row flex-wrap items-center">
                  {tokens.map((token, tokenIndex) => {
                    const tokenId = wordSelectionId(
                      token.text,
                      stanzaIndex,
                      lineIndex,
                      tokenIndex,
                    );
                    const isWordSelected = selectedId === tokenId;
                    const hasFlashcard =
                      token.tappable &&
                      flashcardWords?.has(token.text) === true &&
                      !isWordSelected;

                    if (!token.tappable) {
                      return (
                        <Text
                          key={tokenId}
                          className="text-[18px] leading-8 text-white"
                        >
                          {token.text}
                        </Text>
                      );
                    }

                    return (
                      <Pressable
                        key={tokenId}
                        className={`rounded-sm px-0.5 active:opacity-80 ${
                          isWordSelected
                            ? "bg-white/20"
                            : hasFlashcard
                              ? "border-b border-[#1DB954]"
                              : ""
                        }`}
                        delayLongPress={450}
                        onPress={() =>
                          onWordPress(
                            token.text,
                            stanzaIndex,
                            lineIndex,
                            tokenIndex,
                          )
                        }
                        onLongPress={selectVerse}
                      >
                        <Text
                          className={`text-[18px] leading-8 ${
                            hasFlashcard ? "text-[#1DB954]" : "text-white"
                          }`}
                        >
                          {token.text}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
                {translation ? (
                  <Text
                    className={`mt-0.5 px-0.5 text-left text-[15px] leading-[22px] ${
                      isVerseSelected ? "text-[#cccccc]" : "text-[#888888]"
                    }`}
                    style={{ writingDirection: "ltr" }}
                  >
                    {translation}
                  </Text>
                ) : null}
              </Pressable>
            );
          })}
        </View>
      ))}
    </View>
  );
}

type FlashcardPreviewProps = {
  selection: LyricsSelection | null;
  onCreateCard: () => void;
  disabled?: boolean;
};

export function FlashcardPreview({
  selection,
  onCreateCard,
  disabled = false,
}: FlashcardPreviewProps) {
  if (!selection) {
    return (
      <Text className="text-[16px] leading-7 text-[#888888]">
        Create and tap flashcards here. Tap a word to select it, or press and
        hold a line to select the full verse.
      </Text>
    );
  }

  const typeLabel = selection.type === "word" ? "Word" : "Line";

  return (
    <View>
      <View className="border border-white px-5 py-6">
        <Text className="text-[13px] font-bold uppercase tracking-wide text-[#888888]">
          {typeLabel}
        </Text>
        <Text
          className={`font-bold text-white ${
            selection.type === "word" ? "text-[32px]" : "text-[22px] leading-8"
          }`}
        >
          {selection.text}
        </Text>
        {selection.translation ? (
          <Text className="mt-4 text-[22px] font-bold text-white">
            {selection.translation}
          </Text>
        ) : null}
        {selection.description ? (
          <Text className="mt-4 text-[16px] leading-7 text-[#cccccc]">
            {selection.description}
          </Text>
        ) : null}
      </View>

      <Pressable
        className="mt-4 items-center border border-white py-4 active:opacity-80 disabled:opacity-50"
        disabled={disabled}
        onPress={onCreateCard}
      >
        <Text className="text-[16px] font-bold text-white">Create card</Text>
      </Pressable>
    </View>
  );
}
