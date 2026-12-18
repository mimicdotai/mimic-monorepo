import { router } from "expo-router";
import { useCallback, useMemo, useState } from "react";
import { Alert } from "react-native";

import { ApiError } from "../api/client";
import { fetchLanguagePreference } from "../api/languagePreference";
import {
  generateFlashcard,
  type Flashcard,
} from "../api/flashcards";
import {
  buildGenerateRequest,
  flashcardDraftFromApi,
  setFlashcardDraft,
} from "./draft";
import { getFlashcardErrorMessage } from "./errors";
import { formatTimestamp } from "../spotify/playMoment";
import {
  buildRangeSelection,
  buildVerseSelection,
  buildWordSelection,
  getContextLineFromSelection,
  type LyricsSelection,
  tokenizeLyricLine,
} from "../lyrics/formatLyrics";

const CARD_LANGUAGES = new Set([
  "ja", "it", "fr", "ne", "no", "es", "pt", "de", "ru", "uk", "ko",
  "nl", "pl", "tr", "vi", "sv", "da", "id", "fi", "zh",
]);

type UseLyricsFlashcardCreationOptions = {
  spotifyTrackId: string | undefined;
  stanzas: string[];
  lyricsLanguage: string | null | undefined;
  existingFlashcards?: Flashcard[];
  /** Cards from other songs; their words are marked too and open their card when tapped. */
  knownFlashcards?: Flashcard[];
  /** When the selected lyric is sung (ms), so the card can link back to that moment. */
  getStartMs?: (selection: LyricsSelection) => number | null;
};

/** A word as it is compared between songs: lower-cased, without punctuation around it. */
export function knownWordKey(word: string): string {
  return word.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "").toLowerCase();
}

// Korean writes particles onto the end of a word (낭만 + 을), and a card is titled with the
// word alone. These are the endings a carded word can be sung with.
const KOREAN_PARTICLES = [
  "에서는", "에게서", "으로는", "이라고", "에서", "에게", "한테", "으로", "이랑", "처럼", "까지", "부터",
  "보다", "마다", "라고", "은", "는", "이", "가", "을", "를", "의", "에", "도", "로", "와", "과", "만", "랑", "야",
];

// Nepali, Turkish and Finnish cards are also titled with the word alone (ev for "evde"), and
// their endings cannot be listed. The sung form is found in the card's own lyric line.
const ENDING_LANGUAGES = new Set(["ne", "tr", "fi"]);

/**
 * The forms a word card's word can take in lyrics: itself; in Korean with a particle; and in
 * the other languages with endings, the word of the card's lyric line that begins like it
 * (all but the last letter, which an ending can change: sydän, sydämeni).
 */
function sungForms(card: Flashcard): string[] {
  const front = card.front_word;
  if (card.language === "ko") {
    return [front, ...KOREAN_PARTICLES.map((particle) => front + particle)];
  }
  if (!ENDING_LANGUAGES.has(card.language)) {
    return [front];
  }
  const start = front.slice(0, Math.max(2, front.length - 1)).toLowerCase();
  const sung = tokenizeLyricLine(card.example_lyric)
    .filter((token) => token.tappable && token.text.toLowerCase().startsWith(start))
    .map((token) => token.text);
  return [front, ...sung];
}

export function findFlashcardForWord(
  flashcards: Flashcard[],
  word: string,
): Flashcard | undefined {
  return (
    flashcards.find((card) => card.selection_type === "word" && card.front_word === word) ??
    flashcards.find((card) => card.selection_type === "word" && sungForms(card).includes(word))
  );
}

export function findFlashcardForVerse(
  flashcards: Flashcard[],
  verse: string,
): Flashcard | undefined {
  const normalized = verse.trim();
  return flashcards.find(
    (card) =>
      card.selection_type === "verse" && card.front_word.trim() === normalized,
  );
}

export function savedFlashcardWords(flashcards: Flashcard[]): Set<string> {
  const words = new Set<string>();
  for (const card of flashcards) {
    if (card.selection_type === "word") {
      for (const form of sungForms(card)) {
        words.add(form);
      }
    }
  }
  return words;
}

export function useLyricsFlashcardCreation({
  spotifyTrackId,
  stanzas,
  lyricsLanguage,
  existingFlashcards = [],
  knownFlashcards = [],
  getStartMs,
}: UseLyricsFlashcardCreationOptions) {
  const [selection, setSelection] = useState<LyricsSelection | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [previewCard, setPreviewCard] = useState<Flashcard | null>(null);

  const flashcardWords = useMemo(
    () => savedFlashcardWords(existingFlashcards),
    [existingFlashcards],
  );
  // Word cards of the same language saved from other songs, by the word as compared.
  const knownCards = useMemo(() => {
    const language = (lyricsLanguage ?? "").trim().toLowerCase();
    const cards = new Map<string, Flashcard>();
    for (const card of knownFlashcards) {
      if (card.selection_type !== "word" || (language && card.language !== language)) {
        continue;
      }
      for (const form of sungForms(card)) {
        const key = knownWordKey(form);
        if (key && !cards.has(key)) {
          cards.set(key, card);
        }
      }
    }
    return cards;
  }, [knownFlashcards, lyricsLanguage]);
  const knownWords = useMemo(() => new Set(knownCards.keys()), [knownCards]);

  const handleWordPress = useCallback(
    (
      word: string,
      stanzaIndex: number,
      lineIndex: number,
      tokenIndex: number,
    ) => {
      const existing =
        findFlashcardForWord(existingFlashcards, word) ?? knownCards.get(knownWordKey(word));
      if (existing) {
        setPreviewCard(existing);
        setSelection(null);
        return;
      }

      setPreviewCard(null);
      setSelection(buildWordSelection(word, stanzaIndex, lineIndex, tokenIndex));
    },
    [existingFlashcards, knownCards],
  );

  const handleVersePress = useCallback(
    (verse: string, stanzaIndex: number, lineIndex: number) => {
      const existing = findFlashcardForVerse(existingFlashcards, verse);
      if (existing) {
        setPreviewCard(existing);
        setSelection(null);
        return;
      }

      setPreviewCard(null);
      setSelection(buildVerseSelection(verse, stanzaIndex, lineIndex));
    },
    [existingFlashcards],
  );

  const handleRangeSelect = useCallback(
    (
      text: string,
      stanzaIndex: number,
      lineIndex: number,
      startToken: number,
      endToken: number,
    ) => {
      setPreviewCard(null);
      setSelection(buildRangeSelection(text, stanzaIndex, lineIndex, startToken, endToken));
    },
    [],
  );

  const handleCreateCard = useCallback(async () => {
    if (!selection || !spotifyTrackId || isGenerating) {
      if (!selection) {
        Alert.alert(
          "Select lyrics",
          "Tap a word or press and hold a line to select lyrics first.",
        );
      }
      return;
    }

    setIsGenerating(true);

    try {
      const languagePreference = await fetchLanguagePreference();
      const contextLine = getContextLineFromSelection(selection, stanzas);
      // A card belongs to the language of its song, so it lands in that language's stack
      // even if another language happens to be selected.
      const songLanguage = (lyricsLanguage ?? "").trim().toLowerCase();
      const language =
        (CARD_LANGUAGES.has(songLanguage) ? songLanguage : null) ??
        languagePreference.language ??
        undefined;

      const response = await generateFlashcard(
        buildGenerateRequest({
          spotifyTrackId,
          selection,
          contextLine,
          language,
        }),
      );

      const draft = flashcardDraftFromApi(response.draft, selection.type, language ?? null);
      const startMs = getStartMs?.(selection) ?? null;
      if (startMs !== null) {
        draft.lyricSnippetStartMs = startMs;
        draft.lyricSnippetLabel = formatTimestamp(startMs);
      }
      setFlashcardDraft(draft);

      router.push("/track/card/edit");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      Alert.alert("Generation failed", getFlashcardErrorMessage(error, "generate"));
    } finally {
      setIsGenerating(false);
    }
  }, [
    getStartMs,
    isGenerating,
    lyricsLanguage,
    selection,
    spotifyTrackId,
    stanzas,
  ]);

  const closePreview = useCallback(() => {
    setPreviewCard(null);
  }, []);

  return {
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
  };
}
