import { FontAwesome5 } from "@expo/vector-icons";
import { useEffect, useMemo, useRef } from "react";
import { ActivityIndicator, Pressable, Switch, Text, View } from "react-native";

import { formatTimestamp, useLinePlaying } from "../../lib/spotify/playMoment";
import { LyricLineRow } from "./LyricLineRow";
import { StatusBadge } from "../flashcards/FlashcardBrowseRow";
import { updateFlashcardSettings, useFlashcardSettings } from "../../lib/api/account";
import type { Flashcard } from "../../lib/api/flashcards";
import type { FollowAlong } from "../../lib/lyrics/useFollowAlong";
import { songParts } from "../../lib/lyrics/songParts";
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
  WORD_EASE,
  WORD_EASE_ORDER,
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
  const settings = useFlashcardSettings();
  const romanization = settings.show_card_romanization !== false ? (card.romanization ?? null) : null;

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
      {romanization ? (
        <Text className="mt-1 text-[14px] italic text-[#aaaaaa]">{romanization}</Text>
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
  /** Words that have a card from another song, when those are to be marked too. */
  knownWords?: ReadonlySet<string>;
  /** Lyric line key -> English translation; shown under each line when set. */
  translations?: ReadonlyMap<string, string> | null;
  /** Real word boundaries per lyric line key (Japanese); other lines split on spaces. */
  lineTokens?: ReadonlyMap<string, LyricWordToken[]> | null;
  /** Each line in Latin letters, by line, for languages written in another script. */
  romanizations?: ReadonlyMap<string, string> | null;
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
  /** How easy each word is to look up; only for languages split on spaces. */
  wordEase?: WordKinds | null;
  /** Playing the song with the line being sung lit up, where the song can be played. */
  follow?: FollowAlong;
  /** The play button is shown by the page itself (kept in view above the lyrics). */
  followButtonOutside?: boolean;
  /** A line to open the lyrics at, and the word in it to select (from the dictionary). */
  focus?: { lineId: string; word: string } | null;
  /** The song's title, shown above the first line, and its translation when shown. */
  title?: string | null;
  titleTranslation?: string | null;
};

/** Plays the song with the line being sung lit up, or stops it. */
export function FollowButton({ follow }: { follow: FollowAlong }) {
  return (
    <Pressable
      className={`flex-row items-center justify-center border py-3 active:opacity-70 ${
        follow.playing ? "border-[#1DB954]" : "border-white"
      }`}
      onPress={follow.onToggle}
      accessibilityRole="button"
      accessibilityLabel={
        follow.playing
          ? "Pause the song"
          : follow.paused
            ? "Go on with the song"
            : "Play the song and follow the lyrics"
      }
    >
      <FontAwesome5
        name={follow.playing ? "pause" : "play"}
        size={13}
        color={follow.playing ? "#1DB954" : "#ffffff"}
      />
      <Text
        className={`ml-3 text-[15px] font-bold ${
          follow.playing ? "text-[#1DB954]" : "text-white"
        }`}
        numberOfLines={1}
      >
        {follow.playing ? "Pause" : follow.paused ? "Resume" : "Play and follow along"}
      </Text>
    </Pressable>
  );
}

export function TappableLyrics({
  stanzas,
  selectedId,
  flashcardWords,
  knownWords,
  translations,
  lineTokens,
  romanizations,
  highlight,
  onWordPress,
  onVersePress,
  onRangeSelect,
  onDragActiveChange,
  wordKinds,
  wordEase,
  follow,
  followButtonOutside = false,
  focus,
  title,
  titleTranslation,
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
  // Opened from the dictionary: scroll to the line once it is laid out, and select the word.
  const focusLineId = focus?.lineId ?? null;
  const focusState = useRef({ stanzas, lineTokens, onWordPress, reportActiveLine });
  focusState.current = { stanzas, lineTokens, onWordPress, reportActiveLine };
  useEffect(() => {
    if (!focus) {
      return;
    }
    const match = focus.lineId.match(/^verse:(\d+)-(\d+)$/);
    if (!match) {
      return;
    }
    const stanzaIndex = Number(match[1]);
    const lineIndex = Number(match[2]);
    let tries = 0;
    let scrolled = false;
    let selected = false;
    let lastY: number | null = null;
    const timer = setInterval(() => {
      tries += 1;
      const now = focusState.current;
      // The line moves down as translations and romanisation arrive above it, so the
      // scroll is done again each time it has moved, for the first few seconds.
      const top = stanzaY.current.get(stanzaIndex);
      const offset = lineY.current.get(focus.lineId);
      if (top !== undefined && offset !== undefined) {
        const y = rootY.current + top + offset;
        if (lastY === null || Math.abs(y - lastY) > 4) {
          now.reportActiveLine?.(y, "middle");
          lastY = y;
        }
        scrolled = true;
      }
      if (selected) {
        if (tries >= 24) {
          clearInterval(timer);
        }
        return;
      }
      const line = now.stanzas[stanzaIndex]?.split("\n")[lineIndex] ?? "";
      const serverTokens = now.lineTokens?.get(lyricLineKey(line));
      // Languages the server splits into words are worth a short wait for that split.
      if (scrolled && (serverTokens || tries >= 8)) {
        const wanted = focus.word.toLowerCase();
        const tokens: { text: string; tappable: boolean; base?: string | null }[] =
          serverTokens ?? tokenizeLyricLine(line);
        const exact = tokens.findIndex(
          (token) =>
            token.tappable &&
            (token.base === focus.word ||
              token.text.toLowerCase() === wanted ||
              wordTypeKey(token.text) === wanted),
        );
        const index =
          exact >= 0
            ? exact
            : tokens.findIndex(
                (token) => token.tappable && token.text.toLowerCase().startsWith(wanted),
              );
        if (index >= 0) {
          now.onWordPress(tokens[index].text, stanzaIndex, lineIndex, index);
        }
        selected = true;
      } else if (tries >= 25) {
        clearInterval(timer);
      }
    }, 250);
    return () => clearInterval(timer);
    // Once per opened line.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusLineId, focus?.word]);
  // Which block is the chorus and which are verses, worked out from what repeats.
  const parts = useMemo(() => songParts(stanzas), [stanzas]);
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
  // Chinese words arrive rated; other languages get their ratings in a separate answer.
  const tokenizedWithEase = useMemo(() => {
    for (const tokens of lineTokens?.values() ?? []) {
      if (tokens.some((token) => token.ease)) {
        return true;
      }
    }
    return false;
  }, [lineTokens]);
  const hasWordEase = tokenizedWithEase || (wordEase?.size ?? 0) > 0;
  const showWordEase = hasWordEase && settings.show_word_ease === true;
  const showWordTypes = hasWordTypes && settings.show_word_types && !showWordEase;
  const hasRomanizations = (romanizations?.size ?? 0) > 0;
  const showRomanization = hasRomanizations && settings.show_lyric_romanization === true;

  return (
    <View
      onLayout={(event) => {
        rootY.current = event.nativeEvent.layout.y;
      }}
    >
      {follow?.available && !followButtonOutside ? (
        <View className="mb-5">
          <FollowButton follow={follow} />
        </View>
      ) : null}
      {hasRomanizations ? (
        <View className="mb-5 flex-row items-center justify-between border border-[#333333] px-3 py-2">
          <Text className="text-[13px] font-bold text-white">Show romanisation</Text>
          <Switch
            value={showRomanization}
            onValueChange={(next) => {
              updateFlashcardSettings({ ...settings, show_lyric_romanization: next }).catch(() => {});
            }}
            trackColor={{ false: "#333333", true: "#1DB954" }}
            thumbColor="#ffffff"
            accessibilityLabel="Show romanisation"
          />
        </View>
      ) : null}
      {hasWordTypes ? (
        <View className="mb-5 border border-[#333333] px-3 py-2">
          {/* The same switch as in Settings, here where its effect shows. */}
          <View className="flex-row items-center justify-between">
            <Text className="text-[13px] font-bold text-white">Colour words by type</Text>
            <Switch
              value={settings.show_word_types && !showWordEase}
              onValueChange={(next) => {
                // One set of colours at a time.
                updateFlashcardSettings({
                  ...settings,
                  show_word_types: next,
                  show_word_ease: next ? false : settings.show_word_ease,
                }).catch(() => {});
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
          {hasWordEase ? (
            <View className="mt-1 flex-row items-center justify-between border-t border-[#222222] pt-2">
              <Text className="text-[13px] font-bold text-white">Colour words by how easy they are</Text>
              <Switch
                value={showWordEase}
                onValueChange={(next) => {
                  updateFlashcardSettings({ ...settings, show_word_ease: next }).catch(() => {});
                }}
                trackColor={{ false: "#333333", true: "#1DB954" }}
                thumbColor="#ffffff"
                accessibilityLabel="Colour words by how easy they are"
              />
            </View>
          ) : null}
          {showWordEase ? (
            <View className="mt-1 flex-row flex-wrap" accessibilityLabel="Ease colours">
              {WORD_EASE_ORDER.map((ease) => (
                <View key={ease} className="mr-4 flex-row items-center py-1">
                  <View className="mr-2 h-2.5 w-2.5" style={{ backgroundColor: WORD_EASE[ease].color }} />
                  <Text className="text-[12px] font-bold text-[#cccccc]">{WORD_EASE[ease].label}</Text>
                </View>
              ))}
            </View>
          ) : null}
        </View>
      ) : null}
      {title ? (
        <View className="mb-6" accessibilityRole="header">
          <Text className="text-[26px] font-bold leading-9 text-white">{title}</Text>
          {titleTranslation ? (
            <Text className="mt-1 text-[16px] leading-6 text-[#888888]">{titleTranslation}</Text>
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
          {parts?.[stanzaIndex] ? (
            <Text
              className={`mb-2 text-[11px] font-bold uppercase tracking-widest ${
                parts[stanzaIndex]?.kind === "chorus" ? "text-[#1DB954]" : "text-[#666666]"
              }`}
            >
              {parts[stanzaIndex]?.label}
            </Text>
          ) : null}
          {stanza.split("\n").map((line, lineIndex) => {
            const verseId = verseSelectionId(stanzaIndex, lineIndex);
            const isVerseSelected = selectedId === verseId;
            const selectVerse = () => onVersePress(line, stanzaIndex, lineIndex);
            const lineKey = lyricLineKey(line);
            const serverTokens = lineTokens?.get(lineKey);
            const tokens =
              // Japanese ratings are keyed by each word's dictionary form.
              (serverTokens && wordEase
                ? serverTokens.map((token) =>
                    token.tappable && !token.ease
                      ? { ...token, ease: wordEase.get(token.base) }
                      : token,
                  )
                : serverTokens) ??
              tokenizeLyricLine(line).map((token) =>
                wordKinds && token.tappable
                  ? {
                      ...token,
                      kind: wordKinds.get(wordTypeKey(token.text)),
                      ease: wordEase?.get(wordTypeKey(token.text)),
                    }
                  : token,
              );
            const highlightRanges =
              highlight && highlight.lineId === verseId && highlight.ranges.length > 0
                ? highlight.ranges
                : null;
            const romanization = showRomanization ? (romanizations?.get(lineKey) ?? null) : null;
            // Only when the server placed the word in this very romanisation.
            const romanRanges =
              highlight &&
              highlight.lineId === verseId &&
              romanization &&
              highlight.romanization?.line === romanization
                ? highlight.romanization.ranges
                : null;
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
                  translations || romanization ? "mb-4" : "mb-2"
                } ${isVerseSelected ? "bg-white/20" : ""}`}
                style={
                  (activeLineId ?? focusLineId) === verseId && !isVerseSelected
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
                  knownWords={knownWords}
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
                  showWordEase={showWordEase}
                />
                {romanization ? (
                  <Text
                    className={`px-0.5 text-left text-[14px] italic leading-5 ${
                      isVerseSelected ? "text-[#dddddd]" : "text-[#aaaaaa]"
                    }`}
                    style={{ writingDirection: "ltr" }}
                  >
                    {romanRanges
                      ? splitByRanges(romanization, romanRanges).map((part, index) =>
                          part.marked ? (
                            <Text key={index} className="font-bold text-white underline">
                              {part.text}
                            </Text>
                          ) : (
                            part.text
                          ),
                        )
                      : romanization}
                  </Text>
                ) : null}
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

type LineButtonsProps = {
  /** When the picked lyric is sung (ms), if the track has timed lyrics. */
  startMs?: number | null;
  onPlayFrom?: (startMs: number) => void;
  /** The song, and what pauses it: with both, the button pauses the line while it plays. */
  spotifyTrackId?: string;
  onPause?: () => void;
  /** Read the picked text aloud in a plain voice, without the music. */
  onSay: () => void;
};

/** The sound controls for the picked lyric: hear it in the song, or hear it said plainly. */
export function LineButtons({
  startMs = null,
  onPlayFrom,
  spotifyTrackId,
  onPause,
  onSay,
}: LineButtonsProps) {
  const canPlay = startMs !== null && Boolean(onPlayFrom);
  const isPlaying = useLinePlaying(spotifyTrackId, startMs) && Boolean(onPause);

  return (
    <View className="flex-row">
      {canPlay ? (
        <Pressable
          className="mr-3 flex-1 flex-row items-center justify-center border border-[#1DB954] py-4 active:opacity-80"
          onPress={() => (isPlaying ? onPause?.() : onPlayFrom?.(startMs as number))}
          accessibilityRole="button"
        >
          <FontAwesome5 name={isPlaying ? "pause" : "play"} size={12} color="#1DB954" />
          <Text className="ml-3 text-[16px] font-bold text-[#1DB954]">
            {isPlaying ? "Pause" : `Play line ${formatTimestamp(startMs as number)}`}
          </Text>
        </Pressable>
      ) : null}
      <Pressable
        className={`flex-row items-center justify-center border border-[#1DB954] px-5 py-4 active:opacity-80 ${
          canPlay ? "" : "flex-1"
        }`}
        onPress={onSay}
        accessibilityRole="button"
        accessibilityLabel="Hear it said"
      >
        <FontAwesome5 name="volume-up" size={14} color="#1DB954" />
        <Text className="ml-2 text-[16px] font-bold text-[#1DB954]">Say it</Text>
      </Pressable>
    </View>
  );
}
