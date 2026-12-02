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
} from "../lyrics/formatLyrics";

const CARD_LANGUAGES = new Set([
  "ja", "it", "fr", "ne", "no", "es", "pt", "de", "ru", "uk", "ko",
]);

type UseLyricsFlashcardCreationOptions = {
  spotifyTrackId: string | undefined;
  stanzas: string[];
  lyricsLanguage: string | null | undefined;
  existingFlashcards?: Flashcard[];
  /** When the selected lyric is sung (ms), so the card can link back to that moment. */
  getStartMs?: (selection: LyricsSelection) => number | null;
};

export function findFlashcardForWord(
  flashcards: Flashcard[],
  word: string,
): Flashcard | undefined {
  return flashcards.find(
    (card) => card.selection_type === "word" && card.front_word === word,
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
      words.add(card.front_word);
    }
  }
  return words;
}

export function useLyricsFlashcardCreation({
  spotifyTrackId,
  stanzas,
  lyricsLanguage,
  existingFlashcards = [],
  getStartMs,
}: UseLyricsFlashcardCreationOptions) {
  const [selection, setSelection] = useState<LyricsSelection | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [previewCard, setPreviewCard] = useState<Flashcard | null>(null);

  const flashcardWords = useMemo(
    () => savedFlashcardWords(existingFlashcards),
    [existingFlashcards],
  );

  const handleWordPress = useCallback(
    (
      word: string,
      stanzaIndex: number,
      lineIndex: number,
      tokenIndex: number,
    ) => {
      const existing = findFlashcardForWord(existingFlashcards, word);
      if (existing) {
        setPreviewCard(existing);
        setSelection(null);
        return;
      }

      setPreviewCard(null);
      setSelection(buildWordSelection(word, stanzaIndex, lineIndex, tokenIndex));
    },
    [existingFlashcards],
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
    handleWordPress,
    handleVersePress,
    handleRangeSelect,
    handleCreateCard,
    closePreview,
  };
}
