import { FontAwesome5 } from "@expo/vector-icons";
import { useEffect, useMemo, useRef } from "react";
import { ActivityIndicator, Pressable, Switch, Text, View } from "react-native";

import { formatTimestamp } from "../../lib/spotify/playMoment";
import { LyricLineRow } from "./LyricLineRow";
import { StatusBadge } from "../flashcards/FlashcardBrowseRow";
import { updateFlashcardSettings, useFlashcardSettings } from "../../lib/api/account";
import type { Flashcard } from "../../lib/api/flashcards";
import type { FollowAlong } from "../../lib/lyrics/useFollowAlong";
import type { LyricWordToken, TextRange } from "../../lib/api/lyrics";
import type {
  SelectedWordInfo,
  TranslationHighlight,
} from "../../lib/lyrics/useLyricWordTools";
import {
  lyricLineKey,
  tokenizeLyricLine,
  verseSelectionId,
  type LyricsSelection,
} from "../../lib/lyrics/formatLyrics";
import {
  JAPANESE_WORD_TYPES,
  SPACED_WORD_TYPES,
  WORD_TYPES,
  wordTypeKey,
  type WordKinds,
} from "../../lib/lyrics/wordTypes";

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
        <StatusBadge card={card} />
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

/** Cut text into pieces, flagging the ones inside the given ranges. */
function splitByRanges(
  text: string,
  ranges: TextRange[],
): { text: string; marked: boolean }[] {
  const parts: { text: string; marked: boolean }[] = [];
  let position = 0;
  for (const range of [...ranges].sort((a, b) => a.start - b.start)) {
    const start = Math.max(position, Math.min(range.start, text.length));
    const end = Math.max(start, Math.min(range.end, text.length));
    if (start > position) {
      parts.push({ text: text.slice(position, start), marked: false });
    }
    if (end > start) {
      parts.push({ text: text.slice(start, end), marked: true });
    }
    position = end;
  }
  if (position < text.length) {
    parts.push({ text: text.slice(position), marked: false });
  }
  return parts;
}

type TappableLyricsProps = {
  stanzas: string[];
  selectedId: string | null;
  flashcardWords?: Set<string>;
  /** Lyric line key -> English translation; shown under each line when set. */
  translations?: ReadonlyMap<string, string> | null;
  /** Real word boundaries per lyric line key (Japanese); other lines split on spaces. */
  lineTokens?: ReadonlyMap<string, LyricWordToken[]> | null;
  /** Part of one line's translation to mark as the selected word. */
  highlight?: TranslationHighlight | null;
  onWordPress: (
    word: string,
    stanzaIndex: number,
    lineIndex: number,
    tokenIndex: number,
  ) => void;
  onVersePress: (verse: string, stanzaIndex: number, lineIndex: number) => void;
  /** Several neighbouring words picked by holding and dragging along a line. */
  onRangeSelect?: (
    text: string,
    stanzaIndex: number,
    lineIndex: number,
    startToken: number,
    endToken: number,
  ) => void;
  /** True while the user is dragging a selection; the page should not scroll meanwhile. */
  onDragActiveChange?: (active: boolean) => void;
  /** Word classes by word, for lines that are split on spaces (not Japanese). */
  wordKinds?: WordKinds | null;
  /** Playing the song with the line being sung lit up, where the song can be played. */
  follow?: FollowAlong;
};

export function TappableLyrics({
  stanzas,
  selectedId,
  flashcardWords,
  translations,
  lineTokens,
  highlight,
  onWordPress,
  onVersePress,
  onRangeSelect,
  onDragActiveChange,
  wordKinds,
  follow,
}: TappableLyricsProps) {
  const settings = useFlashcardSettings();
  // Where each verse and line sits, to keep the line being sung on screen.
  const rootY = useRef(0);
  const stanzaY = useRef(new Map<number, number>());
  const lineY = useRef(new Map<string, number>());
  const activeLineId = follow?.activeLineId ?? null;
  const reportActiveLine = follow?.onActiveLineY;
  useEffect(() => {
    const match = activeLineId?.match(/^verse:(\d+)-/);
    const top = match ? stanzaY.current.get(Number(match[1])) : undefined;
    const offset = activeLineId ? lineY.current.get(activeLineId) : undefined;
    if (top !== undefined && offset !== undefined) {
      reportActiveLine?.(rootY.current + top + offset);
    }
  }, [activeLineId, reportActiveLine]);
  // Word classes are only known where the server split the line into words (Japanese).
  const tokenizedWithTypes = useMemo(() => {
    for (const tokens of lineTokens?.values() ?? []) {
      if (tokens.some((token) => token.kind)) {
        return true;
      }
    }
    return false;
  }, [lineTokens]);
  const hasWordTypes = tokenizedWithTypes || (wordKinds?.size ?? 0) > 0;
  const legend = tokenizedWithTypes ? JAPANESE_WORD_TYPES : SPACED_WORD_TYPES;
  const showWordTypes = hasWordTypes && settings.show_word_types;

  return (
    <View
      onLayout={(event) => {
        rootY.current = event.nativeEvent.layout.y;
      }}
    >
      {follow?.available ? (
        <Pressable
          className={`mb-5 flex-row items-center justify-center border py-3 active:opacity-70 ${
            follow.playing ? "border-[#1DB954]" : "border-white"
          }`}
          onPress={follow.onToggle}
          accessibilityRole="button"
          accessibilityLabel={follow.playing ? "Stop the song" : "Play the song and follow the lyrics"}
        >
          <FontAwesome5
            name={follow.playing ? "stop" : "play"}
            size={13}
            color={follow.playing ? "#1DB954" : "#ffffff"}
          />
          <Text
            className={`ml-3 text-[15px] font-bold ${
              follow.playing ? "text-[#1DB954]" : "text-white"
            }`}
          >
            {follow.playing ? "Stop" : "Play and follow along"}
          </Text>
        </Pressable>
      ) : null}
      {hasWordTypes ? (
        <View className="mb-5 border border-[#333333] px-3 py-2">
          {/* The same switch as in Settings, here where its effect shows. */}
          <View className="flex-row items-center justify-between">
            <Text className="text-[13px] font-bold text-white">Colour words by type</Text>
            <Switch
              value={settings.show_word_types}
              onValueChange={(next) => {
                updateFlashcardSettings({ ...settings, show_word_types: next }).catch(() => {});
              }}
              trackColor={{ false: "#333333", true: "#1DB954" }}
              thumbColor="#ffffff"
              accessibilityLabel="Colour words by type"
            />
          </View>
          {showWordTypes ? (
            <View className="mt-1 flex-row flex-wrap" accessibilityLabel="Word colours">
              {legend.map((kind) => (
                <View key={kind} className="mr-4 flex-row items-center py-1">
                  <View
                    className="mr-2 h-2.5 w-2.5"
                    style={{ backgroundColor: WORD_TYPES[kind].color }}
                  />
                  <Text className="text-[12px] font-bold text-[#cccccc]">
                    {WORD_TYPES[kind].label}
                  </Text>
                </View>
              ))}
            </View>
          ) : null}
        </View>
      ) : null}
      {stanzas.map((stanza, stanzaIndex) => (
        <View
          key={`stanza-${stanzaIndex}`}
          className={stanzaIndex > 0 ? "mt-8" : ""}
          onLayout={(event) => {
            stanzaY.current.set(stanzaIndex, event.nativeEvent.layout.y);
          }}
        >
          {stanza.split("\n").map((line, lineIndex) => {
            const verseId = verseSelectionId(stanzaIndex, lineIndex);
            const isVerseSelected = selectedId === verseId;
            const selectVerse = () => onVersePress(line, stanzaIndex, lineIndex);
            const lineKey = lyricLineKey(line);
            const tokens =
              lineTokens?.get(lineKey) ??
              tokenizeLyricLine(line).map((token) =>
                wordKinds && token.tappable
                  ? { ...token, kind: wordKinds.get(wordTypeKey(token.text)) }
                  : token,
              );
            const highlightRanges =
              highlight && highlight.lineId === verseId ? highlight.ranges : null;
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
                style={
                  activeLineId === verseId && !isVerseSelected
                    ? { backgroundColor: "rgba(29,185,84,0.28)" }
                    : undefined
                }
                onLayout={(event) => {
                  lineY.current.set(verseId, event.nativeEvent.layout.y);
                }}
                delayLongPress={450}
                onLongPress={selectVerse}
              >
                <LyricLineRow
                  tokens={tokens}
                  stanzaIndex={stanzaIndex}
                  lineIndex={lineIndex}
                  selectedId={selectedId}
                  flashcardWords={flashcardWords}
                  onWordTap={(word, tokenIndex) =>
                    onWordPress(word, stanzaIndex, lineIndex, tokenIndex)
                  }
                  onLineHold={selectVerse}
                  onRangeSelect={(text, startToken, endToken) =>
                    onRangeSelect
                      ? onRangeSelect(text, stanzaIndex, lineIndex, startToken, endToken)
                      : selectVerse()
                  }
                  onDragActiveChange={onDragActiveChange}
                  showWordTypes={showWordTypes}
                />
                {translation ? (
                  <Text
                    className={`mt-0.5 px-0.5 text-left text-[15px] leading-[22px] ${
                      isVerseSelected ? "text-[#cccccc]" : "text-[#888888]"
                    }`}
                    style={{ writingDirection: "ltr" }}
                  >
                    {highlightRanges
                      ? splitByRanges(translation, highlightRanges).map((part, index) =>
                          part.marked ? (
                            <Text
                              key={index}
                              className="font-bold text-white underline"
                            >
                              {part.text}
                            </Text>
                          ) : (
                            part.text
                          ),
                        )
                      : translation}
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
  /** Dictionary details for the selected word, when it is a word. */
  wordInfo?: SelectedWordInfo | null;
  /** When the selected lyric is sung (ms), if the track has timed lyrics. */
  startMs?: number | null;
  onPlayFrom?: (startMs: number) => void;
  /** Repeat the selected line a few times; `loop.active` while it is running. */
  loop?: { active: boolean; label: string; onToggle: (startMs: number) => void };
};

export function FlashcardPreview({
  selection,
  onCreateCard,
  disabled = false,
  wordInfo = null,
  startMs = null,
  onPlayFrom,
  loop,
}: FlashcardPreviewProps) {
  if (!selection) {
    return (
      <Text className="text-[16px] leading-7 text-[#888888]">
        Create and tap flashcards here. Tap a word to select it, press and
        hold then drag to select several words, or hold a line to select the full verse.
      </Text>
    );
  }

  const typeLabel =
    selection.type === "word" ? "Word" : selection.id.startsWith("range:") ? "Phrase" : "Line";
  const info = wordInfo && wordInfo.selectionId === selection.id ? wordInfo : null;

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
          {/* A word is shown without the comma or full stop that followed it in the line. */}
          {selection.type === "word" && !selection.id.startsWith("range:")
            ? selection.text.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "") || selection.text
            : selection.text}
        </Text>
        {info?.reading ? (
          <Text className="mt-1 text-[16px] text-[#888888]">
            {info.reading}
            {info.dictionaryForm && info.dictionaryForm !== selection.text
              ? `  ·  ${info.dictionaryForm}`
              : ""}
          </Text>
        ) : null}
        {info?.isLoading ? (
          <Text className="mt-4 text-[16px] text-[#888888]">Looking up…</Text>
        ) : null}
        {info?.meaning ? (
          <Text className="mt-4 text-[22px] font-bold text-white">
            {info.meaning}
          </Text>
        ) : null}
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

      {startMs !== null && onPlayFrom ? (
        <View className="mt-4 flex-row">
          <Pressable
            className="flex-1 flex-row items-center justify-center border border-[#1DB954] py-4 active:opacity-80"
            onPress={() => onPlayFrom(startMs)}
            accessibilityRole="button"
          >
            <FontAwesome5 name="play" size={12} color="#1DB954" />
            <Text className="ml-3 text-[16px] font-bold text-[#1DB954]">
              Play line {formatTimestamp(startMs)}
            </Text>
          </Pressable>
          {loop ? (
            <Pressable
              className={`ml-3 flex-row items-center justify-center border border-[#1DB954] px-4 py-4 active:opacity-80 ${
                loop.active ? "bg-[#1DB954]" : ""
              }`}
              onPress={() => loop.onToggle(startMs)}
              accessibilityRole="button"
              accessibilityLabel={loop.active ? "Stop repeating this line" : "Repeat this line"}
            >
              <FontAwesome5
                name={loop.active ? "stop" : "redo"}
                size={12}
                color={loop.active ? "#000000" : "#1DB954"}
              />
              <Text
                className={`ml-2 text-[16px] font-bold ${
                  loop.active ? "text-black" : "text-[#1DB954]"
                }`}
              >
                {loop.label}
              </Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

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
