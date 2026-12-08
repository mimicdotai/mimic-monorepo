import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { requestWidgetUpdate, type WidgetTaskHandlerProps } from "react-native-android-widget";

import { fetchFlashcards } from "../api/flashcards";
import { CARDS_WIDGET_NAME, cardsLeftForWidget } from "./cardsLeft";
import { CardsWidget } from "./CardsWidget";
import { WordWidget, type WidgetWord } from "./WordWidget";

export const WIDGET_NAME = "WordOfTheDay";
const STORAGE_KEY = "widget_words";
/** The widget works without the app open, so it keeps a small set of words of its own. */
const MAX_WORDS = 20;

const short = (text: string, length: number) =>
  text.length > length ? `${text.slice(0, length - 1)}…` : text;

async function loadWords(): Promise<WidgetWord[]> {
  try {
    const raw = await SecureStore.getItemAsync(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as WidgetWord[]) : [];
  } catch {
    return [];
  }
}

/** The word for today: the same one all day, the next one tomorrow. */
export function wordForToday(words: WidgetWord[], now: Date = new Date()): WidgetWord | null {
  if (words.length === 0) {
    return null;
  }
  const day = Math.floor((now.getTime() - now.getTimezoneOffset() * 60_000) / 86_400_000);
  return words[day % words.length];
}

/** Android asks for the widget to be drawn: when it is added, resized, or a few times a day. */
export async function widgetTaskHandler(props: WidgetTaskHandlerProps): Promise<void> {
  if (props.widgetAction === "WIDGET_DELETED") {
    return;
  }
  if (props.widgetInfo.widgetName === WIDGET_NAME) {
    props.renderWidget(<WordWidget word={wordForToday(await loadWords())} />);
  } else if (props.widgetInfo.widgetName === CARDS_WIDGET_NAME) {
    props.renderWidget(<CardsWidget cards={await cardsLeftForWidget()} />);
  }
}

/**
 * Give the widget the learner's newest word cards in the language they study, and redraw
 * it. Called when the home page loads; failing is harmless, the widget keeps what it had.
 */
export async function refreshWordWidget(language: string): Promise<void> {
  if (Platform.OS !== "android") {
    return;
  }
  try {
    const { flashcards } = await fetchFlashcards({ language });
    const words: WidgetWord[] = flashcards
      .filter((card) => card.selection_type === "word" && card.meaning.trim())
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .slice(0, MAX_WORDS)
      .map((card) => ({
        word: short(card.front_word, 24),
        reading: card.reading ? short(card.reading, 24) : null,
        meaning: short(card.meaning, 60),
        song: short(card.source?.track_name ?? "", 30),
      }));
    await SecureStore.setItemAsync(STORAGE_KEY, JSON.stringify(words));
    await requestWidgetUpdate({
      widgetName: WIDGET_NAME,
      renderWidget: () => <WordWidget word={wordForToday(words)} />,
    });
  } catch {
    // No connection or no widget on the home screen.
  }
}

/** Forget the words when the learner signs out. */
export async function clearWordWidget(): Promise<void> {
  if (Platform.OS !== "android") {
    return;
  }
  try {
    await SecureStore.deleteItemAsync(STORAGE_KEY);
    await requestWidgetUpdate({ widgetName: WIDGET_NAME, renderWidget: () => <WordWidget word={null} /> });
  } catch {
    // Nothing to clear.
  }
}
