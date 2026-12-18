import { FontAwesome5 } from "@expo/vector-icons";
import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Alert, Pressable, ScrollView, Text, View } from "react-native";

import { ApiError } from "../../lib/api/client";
import {
  createUserDeck,
  fetchUserDecks,
  type Flashcard,
  type UserDeck,
} from "../../lib/api/flashcards";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";
import { DeckFormModal, type DeckForm } from "../review/DeckFormModal";

/**
 * Which cards a card list shows: the word cards (null), the phrase cards, or one of the
 * user's own decks (its id).
 */
export type DeckTab = string | null;
export const PHRASES_TAB = "phrases";

/** The cards of a tab. `hasDecks` is false while the server offers no user decks. */
export function cardsOfTab(cards: Flashcard[], tab: DeckTab, hasDecks: boolean): Flashcard[] {
  if (tab === null || tab === PHRASES_TAB) {
    const type = tab === null ? "word" : "verse";
    // Cards moved into one of the user's own decks are listed there instead.
    return cards.filter(
      (card) => card.selection_type === type && (!hasDecks || (card.deck_id ?? null) === null),
    );
  }
  return cards.filter((card) => card.deck_id === tab);
}

type FlashcardDeckTabsProps = {
  /** Every card, words and phrases, across all decks. */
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
 * The row above a card list: the deck in view on the left, and on the right a tab that drops
 * down the other decks (Words, Phrases, the user's own) with "New deck" at the end.
 */
export function FlashcardDeckTabs({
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
      setDecks(all);
      onDecksLoaded(true);
      return all;
    } catch {
      // An older server has no decks: only Words and Phrases are offered.
      setDecks(null);
      onDecksLoaded(false);
      return null;
    }
  }, [onDecksLoaded]);

  useFocusEffect(
    useCallback(() => {
      void loadDecks().then((mine) => {
        // The deck in view was deleted elsewhere, or the language changed: back to the first tab.
        if (active !== null && active !== PHRASES_TAB && !mine?.some((deck) => deck.id === active)) {
          onSelect(null);
        }
      });
      // Only when the screen comes into view.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [loadDecks]),
  );

  // A remembered deck that no longer exists (deleted, or from another language): back to Words.
  useEffect(() => {
    if (decks && active !== null && active !== PHRASES_TAB && !decks.some((deck) => deck.id === active)) {
      onSelect(null);
    }
  }, [active, decks, onSelect]);

  const handleSave = useCallback(async () => {
    const name = form?.name.trim();
    if (!form || !name || isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      const deck = await createUserDeck({
        name,
        selection_type: form.type,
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
  }, [form, isSaving, language, loadDecks, onSelect]);

  const hasDecks = decks !== null;
  const count = (tab: DeckTab) => cardsOfTab(cards, tab, hasDecks).length;

  const nameOf = (tab: DeckTab) =>
    tab === null
      ? "Words"
      : tab === PHRASES_TAB
        ? "Phrases"
        : (decks?.find((deck) => deck.id === tab)?.name ?? "Deck");

  return (
    <>
      <View className="mx-4 mt-4 flex-row border border-white">
        {/* The deck in view sits on the left; the right tab opens the list of the others. */}
        <Tab
          label={`${nameOf(active)} ${count(active)}`}
          active
          first
          onPress={() => setMenuOpen(false)}
        />
        <Tab
          label="My decks"
          trailingIcon={menuOpen ? "chevron-up" : "chevron-down"}
          active={false}
          first={false}
          onPress={() => setMenuOpen((open) => !open)}
        />
      </View>

      {menuOpen ? (
        <ScrollView
          className="mx-4 flex-grow-0 border border-t-0 border-white"
          style={{ maxHeight: 260 }}
        >
          {([null, PHRASES_TAB] as DeckTab[])
            .filter((tab) => tab !== active)
            .map((tab) => (
              <Pressable
                key={tab ?? "words"}
                className="flex-row items-center justify-between border-b border-[#333333] px-4 py-3 active:opacity-80"
                onPress={() => {
                  setMenuOpen(false);
                  onSelect(tab);
                }}
                accessibilityRole="button"
              >
                <Text className="flex-1 pr-3 text-[15px] font-bold text-white" numberOfLines={1}>
                  {nameOf(tab)}
                </Text>
                <Text className="text-[14px] text-[#888888]">{count(tab)}</Text>
              </Pressable>
            ))}
          {(decks ?? [])
            .filter((deck) => deck.id !== active)
            .map((deck) => (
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
            </Pressable>
          ))}
          {hasDecks ? (
            <Pressable
              className="flex-row items-center px-4 py-3 active:opacity-80"
              onPress={() => {
                setMenuOpen(false);
                setForm({ deckId: null, name: "", type: "word" });
              }}
              accessibilityRole="button"
              accessibilityLabel="Make a new deck"
            >
              <FontAwesome5 name="plus" size={11} color="#ffffff" />
              <Text className="ml-2 text-[15px] font-bold text-white">New deck</Text>
            </Pressable>
          ) : null}
        </ScrollView>
      ) : null}

      <DeckFormModal
        form={form}
        onChange={setForm}
        onCancel={() => setForm(null)}
        onSave={handleSave}
        isSaving={isSaving}
      />
    </>
  );
}
