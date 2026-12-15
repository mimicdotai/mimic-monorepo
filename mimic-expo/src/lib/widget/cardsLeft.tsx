import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { requestWidgetUpdate } from "react-native-android-widget";

import { allDailyDecks, fetchDailyFlashcards, type DailyFlashcardsResponse } from "../api/flashcards";
import { CardsWidget, type CardsLeft } from "./CardsWidget";

export const CARDS_WIDGET_NAME = "CardsLeft";
const STORAGE_KEY = "widget_cards_left";
/** The widget must not wait long for the server; it falls back to what it knew. */
const FETCH_TIMEOUT_MS = 6000;

type Saved = CardsLeft & { day: string; language: string | null };

function today(): string {
  const now = new Date();
  return `${now.getFullYear()}-${now.getMonth() + 1}-${now.getDate()}`;
}

function countsOf(daily: DailyFlashcardsResponse): CardsLeft {
  return {
    remaining: allDailyDecks(daily).reduce((sum, deck) => sum + deck.remaining_today, 0),
    reviewed: allDailyDecks(daily).reduce((sum, deck) => sum + deck.reviewed_today, 0),
  };
}

async function loadSaved(): Promise<Saved | null> {
  try {
    const raw = await SecureStore.getItemAsync(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Saved) : null;
  } catch {
    return null;
  }
}

async function save(cards: CardsLeft, language: string | null): Promise<void> {
  const saved: Saved = { ...cards, day: today(), language };
  await SecureStore.setItemAsync(STORAGE_KEY, JSON.stringify(saved));
}

/**
 * What to show when Android asks for the widget while the app is closed: today's count
 * from the server when it answers in time, else the last count if it is from today.
 */
export async function cardsLeftForWidget(): Promise<CardsLeft> {
  const saved = await loadSaved();
  if (!saved) {
    // Never opened since the widget was added, or signed out.
    return { remaining: null, reviewed: 0 };
  }
  try {
    const daily = await Promise.race([
      fetchDailyFlashcards(saved.language ?? undefined),
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error("timeout")), FETCH_TIMEOUT_MS)),
    ]);
    const cards = countsOf(daily);
    await save(cards, saved.language);
    return cards;
  } catch {
    // Yesterday's number would be wrong today: new cards have come due overnight.
    return saved.day === today()
      ? { remaining: saved.remaining, reviewed: saved.reviewed }
      : { remaining: null, reviewed: 0 };
  }
}

/** The app has just loaded today's cards: show the same numbers on the widget. */
export async function showCardsLeft(
  daily: DailyFlashcardsResponse,
  language: string | null,
): Promise<void> {
  if (Platform.OS !== "android") {
    return;
  }
  try {
    const cards = countsOf(daily);
    await save(cards, language);
    await requestWidgetUpdate({
      widgetName: CARDS_WIDGET_NAME,
      renderWidget: () => <CardsWidget cards={cards} />,
    });
  } catch {
    // No widget on the home screen.
  }
}

/** Forget the count when another account signs in. */
export async function clearCardsWidget(): Promise<void> {
  if (Platform.OS !== "android") {
    return;
  }
  try {
    await SecureStore.deleteItemAsync(STORAGE_KEY);
    await requestWidgetUpdate({
      widgetName: CARDS_WIDGET_NAME,
      renderWidget: () => <CardsWidget cards={{ remaining: null, reviewed: 0 }} />,
    });
  } catch {
    // Nothing to clear.
  }
}
