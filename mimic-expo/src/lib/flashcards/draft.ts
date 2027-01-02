import { flashcardStatusLabel, type FlashcardStatus } from "./browse";
import { isCardKnown } from "./knownCards";
import type { FlashcardDraftResponse, Flashcard } from "../api/flashcards";
import type { LyricsSelection } from "../lyrics/formatLyrics";

export type FlashcardDraft = {
  id?: string;
  spotifyTrackId: string;
  trackName: string;
  artistName: string;
  selectionType: "word" | "verse";
  language: string | null;
  frontWord: string;
  reading: string;
  /** The front in Latin letters as the server gave it, and the front and reading it is for. */
  romanization?: string | null;
  romanizedFrom?: string;
  meaning: string;
  exampleLyric: string;
  exampleTranslation: string;
  notes: string;
  lyricSnippetStartMs: number | null;
  lyricSnippetLabel: string | null;
  audioWordUrl: string | null;
  audioExampleUrl: string | null;
  audioSnippetUrl: string | null;
  status: FlashcardStatus;
  /** The user's own deck the card goes in; null or missing for the built-in deck. */
  deckId?: string | null;
  /** A saved card marked "I know it": kept out of reviews. */
  isKnown?: boolean;
  /**
   * For a card being made from one word of a song: the word as it is sung, and its dictionary
   * form where the lyrics gave one. "I know it" marks these, whatever the card is titled.
   */
  pickedWord?: string;
  pickedBaseForm?: string;
  /** The language the song's marks are kept under, where it is not the card's own. */
  pickedLanguage?: string;
};

let pendingDraft: FlashcardDraft | null = null;

export function setFlashcardDraft(draft: FlashcardDraft): void {
  pendingDraft = draft;
}

export function getFlashcardDraft(): FlashcardDraft | null {
  return pendingDraft;
}

export function clearFlashcardDraft(): void {
  pendingDraft = null;
}

export function flashcardDraftFromApi(
  draft: FlashcardDraftResponse,
  selectionType: "word" | "verse",
  language: string | null,
): FlashcardDraft {
  return {
    spotifyTrackId: draft.source.spotify_track_id,
    trackName: draft.source.track_name,
    artistName: draft.source.artist_name,
    selectionType,
    language,
    frontWord: draft.front_word,
    // The server sends no reading for languages that do not need one.
    reading: draft.reading ?? "",
    romanization: draft.romanization ?? null,
    romanizedFrom: `${draft.front_word}|${draft.reading ?? ""}`,
    meaning: draft.meaning ?? "",
    exampleLyric: draft.example_lyric,
    exampleTranslation: draft.example_translation,
    notes: draft.notes ?? "",
    lyricSnippetStartMs: draft.source.lyric_snippet_start_ms,
    lyricSnippetLabel: draft.source.lyric_snippet_label,
    audioWordUrl: draft.audio.word_url,
    audioExampleUrl: draft.audio.example_url,
    audioSnippetUrl: draft.audio.snippet_url,
    status: "New",
  };
}

export function flashcardToDraft(card: Flashcard): FlashcardDraft {
  return {
    id: card.id,
    spotifyTrackId: card.spotify_track_id,
    trackName: card.source.track_name,
    artistName: card.source.artist_name,
    selectionType: card.selection_type,
    language: card.language,
    frontWord: card.front_word,
    reading: card.reading ?? "",
    romanization: card.romanization ?? null,
    romanizedFrom: `${card.front_word}|${card.reading ?? ""}`,
    meaning: card.meaning,
    exampleLyric: card.example_lyric,
    exampleTranslation: card.example_translation,
    notes: card.notes ?? "",
    lyricSnippetStartMs: card.source.lyric_snippet_start_ms,
    lyricSnippetLabel: card.source.lyric_snippet_label,
    audioWordUrl: card.audio.word_url,
    audioExampleUrl: card.audio.example_url,
    audioSnippetUrl: card.audio.snippet_url,
    deckId: card.deck_id ?? null,
    isKnown: isCardKnown(card),
    status: flashcardStatusLabel(card),
  };
}

export function buildGenerateRequest({
  spotifyTrackId,
  selection,
  contextLine,
  language,
}: {
  spotifyTrackId: string;
  selection: LyricsSelection;
  contextLine: string;
  language?: string | null;
}): {
  spotify_track_id: string;
  selection_type: "word" | "verse";
  selected_text: string;
  context_line: string;
  language?: string;
} {
  return {
    spotify_track_id: spotifyTrackId,
    selection_type: selection.type,
    selected_text: selection.text,
    context_line: contextLine,
    ...(language ? { language } : {}),
  };
}

export function draftToCreateRequest(
  draft: FlashcardDraft,
  isSuspended: boolean,
): import("../api/flashcards").CreateFlashcardRequest {
  return {
    spotify_track_id: draft.spotifyTrackId,
    selection_type: draft.selectionType,
    front_word: draft.frontWord,
    reading: draft.reading,
    meaning: draft.meaning,
    example_lyric: draft.exampleLyric,
    example_translation: draft.exampleTranslation,
    is_suspended: isSuspended,
    ...(draft.language ? { language: draft.language } : {}),
    ...(draft.notes ? { notes: draft.notes } : {}),
    track_name: draft.trackName,
    artist_name: draft.artistName,
    lyric_snippet_start_ms: draft.lyricSnippetStartMs,
    lyric_snippet_label: draft.lyricSnippetLabel,
    audio_word_url: draft.audioWordUrl,
    audio_example_url: draft.audioExampleUrl,
    audio_snippet_url: draft.audioSnippetUrl,
    ...(draft.deckId ? { deck_id: draft.deckId } : {}),
  };
}
