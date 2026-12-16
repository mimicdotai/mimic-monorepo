import { FontAwesome5 } from "@expo/vector-icons";
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Alert, Pressable, ScrollView, Text, View } from "react-native";

import { ApiError } from "../../lib/api/client";
import {
  createUserDeck,
  fetchUserDecks,
  type Flashcard,
  type FlashcardSelectionType,
  type UserDeck,
} from "../../lib/api/flashcards";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";
import { isFlashcardComplete } from "../../lib/flashcards/browse";
import { DeckFormModal, type DeckForm } from "../review/DeckFormModal";

/**
 * Which cards a card list shows: the built-in deck (null), one of the user's own decks (its
 * id), or the completed cards on a server that has no user decks yet.
 */
export type DeckTab = string | null;
export const COMPLETED_TAB = "completed";

/** The cards of a tab. `hasDecks` is false while the server offers no user decks. */
export function cardsOfTab(cards: Flashcard[], tab: DeckTab, hasDecks: boolean): Flashcard[] {
  if (tab === COMPLETED_TAB) {
    return cards.filter(isFlashcardComplete);
  }
  if (!hasDecks) {
    return cards;
  }
  return cards.filter((card) => (card.deck_id ?? null) === tab);
}

type FlashcardDeckTabsProps = {
  selectionType: FlashcardSelectionType;
  /** Every card of this type, across all decks. */
  cards: Flashcard[];
  active: DeckTab;
  onSelect: (tab: DeckTab) => void;
  /** Told whether the server has user decks, so the list can be filtered the same way. */
  onDecksLoaded: (hasDecks: boolean) => void;
};

function Tab({
  label,
  active,
  first,
  trailingIcon,
  onPress,
}: {
  label: string;
  active: boolean;
  first: boolean;
  trailingIcon?: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      className={`flex-1 flex-row items-center justify-center px-3 py-3 active:opacity-80 ${
        active ? "bg-white" : "bg-black"
      } ${first ? "" : "border-l border-white"}`}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
    >
      <Text
        className={`shrink text-[14px] font-bold ${active ? "text-black" : "text-white"}`}
        numberOfLines={1}
      >
        {label}
      </Text>
      {trailingIcon ? (
        <FontAwesome5
          name={trailingIcon}
          size={11}
          color={active ? "#000000" : "#ffffff"}
          style={{ marginLeft: 8 }}
        />
      ) : null}
    </Pressable>
  );
}

/**
 * The row above a card list: the built-in deck, and one tab that drops down the user's own
 * decks of this type with "New deck" at the end. Without user decks on the server it falls
 * back to Learning / Completed.
 */
export function FlashcardDeckTabs({
  selectionType,
  cards,
  active,
  onSelect,
  onDecksLoaded,
}: FlashcardDeckTabsProps) {
  const [decks, setDecks] = useState<UserDeck[] | null>(null);
  const [language, setLanguage] = useState<string | null>(null);
  const [form, setForm] = useState<DeckForm | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const loadDecks = useCallback(async () => {
    try {
      const preference = await fetchLanguagePreference();
      setLanguage(preference.language ?? null);
      const all = await fetchUserDecks(preference.language ?? undefined);
      const mine = all.filter((deck) => deck.selection_type === selectionType);
      setDecks(mine);
      onDecksLoaded(true);
      return mine;
    } catch {
      // An older server has no decks: keep the Learning / Completed tabs.
      setDecks(null);
      onDecksLoaded(false);
      return null;
    }
  }, [onDecksLoaded, selectionType]);

  useFocusEffect(
    useCallback(() => {
      void loadDecks().then((mine) => {
        // The deck in view was deleted elsewhere, or the language changed: back to the first tab.
        if (active !== null && active !== COMPLETED_TAB && !mine?.some((deck) => deck.id === active)) {
          onSelect(null);
        }
      });
      // Only when the screen comes into view.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [loadDecks]),
  );

  const handleSave = useCallback(async () => {
    const name = form?.name.trim();
    if (!form || !name || isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      const deck = await createUserDeck({
        name,
        selection_type: selectionType,
        ...(language ? { language } : {}),
      });
      setForm(null);
      await loadDecks();
      onSelect(deck.id);
    } catch (error) {
      Alert.alert(
        "Could not save the deck",
        error instanceof ApiError && error.message ? error.message : "Please try again.",
      );
    } finally {
      setIsSaving(false);
    }
  }, [form, isSaving, language, loadDecks, onSelect, selectionType]);

  const hasDecks = decks !== null;
  const count = (tab: DeckTab) => cardsOfTab(cards, tab, hasDecks).length;

  const activeDeck = hasDecks ? (decks.find((deck) => deck.id === active) ?? null) : null;

  return (
    <>
      <View className="mx-4 mt-4 flex-row border border-white">
        <Tab
          label={`Learning ${count(null)}`}
          active={active === null}
          first
          onPress={() => {
            setMenuOpen(false);
            onSelect(null);
          }}
        />
        {hasDecks ? (
          // The user's own decks share one tab: it names the deck in view and opens the list.
          <Tab
            label={activeDeck ? `${activeDeck.name} ${count(activeDeck.id)}` : "My decks"}
            trailingIcon={menuOpen ? "chevron-up" : "chevron-down"}
            active={activeDeck !== null}
            first={false}
            onPress={() => setMenuOpen((open) => !open)}
          />
        ) : (
          <Tab
            label={`Completed ${count(COMPLETED_TAB)}`}
            active={active === COMPLETED_TAB}
            first={false}
            onPress={() => onSelect(COMPLETED_TAB)}
          />
        )}
      </View>

      {hasDecks && menuOpen ? (
        <ScrollView
          className="mx-4 flex-grow-0 border border-t-0 border-white"
          style={{ maxHeight: 260 }}
        >
          {decks.map((deck) => (
            <Pressable
              key={deck.id}
              className="flex-row items-center justify-between border-b border-[#333333] px-4 py-3 active:opacity-80"
              onPress={() => {
                setMenuOpen(false);
                onSelect(deck.id);
              }}
              accessibilityRole="button"
              accessibilityState={{ selected: active === deck.id }}
            >
              <Text className="flex-1 pr-3 text-[15px] font-bold text-white" numberOfLines={1}>
                {deck.name}
              </Text>
              <Text className="text-[14px] text-[#888888]">{count(deck.id)}</Text>
              {active === deck.id ? (
                <FontAwesome5 name="check" size={12} color="#1DB954" style={{ marginLeft: 12 }} />
              ) : null}
            </Pressable>
          ))}
          <Pressable
            className="flex-row items-center px-4 py-3 active:opacity-80"
            onPress={() => {
              setMenuOpen(false);
              setForm({ deckId: null, name: "", type: selectionType });
            }}
            accessibilityRole="button"
            accessibilityLabel="Make a new deck"
          >
            <FontAwesome5 name="plus" size={11} color="#ffffff" />
            <Text className="ml-2 text-[15px] font-bold text-white">New deck</Text>
          </Pressable>
        </ScrollView>
      ) : null}

      <DeckFormModal
        form={form}
        onChange={setForm}
        onCancel={() => setForm(null)}
        onSave={handleSave}
        isSaving={isSaving}
        fixedType
      />
    </>
  );
}
