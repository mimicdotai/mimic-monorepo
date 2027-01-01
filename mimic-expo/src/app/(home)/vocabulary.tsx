import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import {
  PHRASES_TAB,
  FlashcardDeckTabs,
  cardsOfTab,
  type DeckTab,
} from "../../components/flashcards/FlashcardDeckTabs";
import { FlashcardPreviewModal } from "../../components/flashcards/FlashcardPreviewModal";
import { FlashcardTrackGroup } from "../../components/flashcards/FlashcardTrackGroup";
import { ApiError } from "../../lib/api/client";
import { fetchFlashcards, type Flashcard } from "../../lib/api/flashcards";
import {
  computeFlashcardStats,
  groupFlashcardsByTrack,
} from "../../lib/flashcards/browse";
import {
  fetchLanguagePreference,
  useStudyLanguage,
} from "../../lib/api/languagePreference";
import { confirmDeleteFlashcard } from "../../lib/flashcards/confirmDelete";
import { useStudiedCards } from "../../lib/flashcards/knownCards";
import { deckLabel } from "../../lib/flashcards/deckLabels";
import {
  flashcardToDraft,
  setFlashcardDraft,
} from "../../lib/flashcards/draft";
import {
  setPhraseFlashcardStats,
  setVocabularyFlashcardStats,
} from "../../lib/flashcards/stats";

/** Tells the tab bar how many word and phrase cards there are. */
function publishStats(cards: Flashcard[]): void {
  setVocabularyFlashcardStats(
    computeFlashcardStats(cards.filter((card) => card.selection_type === "word")),
  );
  setPhraseFlashcardStats(
    computeFlashcardStats(cards.filter((card) => card.selection_type === "verse")),
  );
}

const LAST_DECK_KEY = "mimic_vocabulary_last_deck";

export default function VocabularyScreen() {
  const insets = useSafeAreaInsets();
  const [activeTab, setActiveTabState] = useState<DeckTab>(null);
  // The deck last chosen stays the one shown, also after the app is closed.
  const setActiveTab = useCallback((tab: DeckTab) => {
    setActiveTabState(tab);
    void (tab === null
      ? SecureStore.deleteItemAsync(LAST_DECK_KEY)
      : SecureStore.setItemAsync(LAST_DECK_KEY, tab)
    ).catch(() => {});
  }, []);
  useEffect(() => {
    SecureStore.getItemAsync(LAST_DECK_KEY)
      .then((saved) => {
        if (saved) {
          setActiveTabState(saved);
        }
      })
      .catch(() => {});
  }, []);
  // False while the server has no user-made decks; the tabs then show Learning / Completed.
  const [hasDecks, setHasDecks] = useState(false);
  const [allCards, setAllCards] = useState<Flashcard[]>([]);
  // Each language has its own stack; switching language reloads this one.
  const studyLanguage = useStudyLanguage();
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [previewCard, setPreviewCard] = useState<Flashcard | null>(null);

  const loadWordFlashcards = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);

    try {
      const languagePreference = await fetchLanguagePreference();
      const response = await fetchFlashcards({
        language: languagePreference.language ?? undefined,
        // Cards marked "I know it" are listed too, labelled Known: this is where one is
        // found again and brought back.
        includeSuspended: true,
      });

      setAllCards(response.flashcards);
      publishStats(response.flashcards);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load your cards.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadWordFlashcards();
    }, [loadWordFlashcards]),
  );

  const visibleCards = useMemo(
    () => cardsOfTab(allCards, activeTab, hasDecks),
    [activeTab, hasDecks, allCards],
  );
  // The numbers beside the deck names are the cards being studied; known ones are listed only.
  const studiedCards = useStudiedCards(allCards);

  const trackGroups = useMemo(
    () => groupFlashcardsByTrack(visibleCards),
    [visibleCards],
  );

  const handleDeleteCard = useCallback((card: Flashcard) => {
    confirmDeleteFlashcard(card, (deleted) => {
      setPreviewCard((current) => (current?.id === deleted.id ? null : current));
      setAllCards((cards) => {
        const remaining = cards.filter((item) => item.id !== deleted.id);
        publishStats(remaining);
        return remaining;
      });
    });
  }, []);

  // A deck of the user's own can hold either kind; its cards say which.
  const isWords =
    activeTab === null || (activeTab !== PHRASES_TAB && visibleCards[0]?.selection_type !== "verse");

  const handleEditCard = useCallback((card: Flashcard) => {
    setFlashcardDraft(flashcardToDraft(card));
    router.push("/track/card/edit");
  }, []);

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="mx-4 mt-4">
        <Text className="text-[24px] font-bold text-white">
          {deckLabel(studyLanguage, "vocabulary")}
        </Text>
      </View>

      <FlashcardDeckTabs
        cards={studiedCards}
        active={activeTab}
        onSelect={setActiveTab}
        onDecksLoaded={setHasDecks}
      />

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : loadError ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">
            {loadError}
          </Text>
          <Pressable
            className="border border-white px-6 py-3 active:opacity-80"
            onPress={loadWordFlashcards}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : visibleCards.length === 0 ? (
        <View className="flex-1 items-center justify-center px-6">
          <FontAwesome5 name={isWords ? "book" : "comment"} size={28} color="#666666" />
          <Text className="mt-4 text-center text-[18px] font-bold text-white">
            {activeTab === null
              ? "No vocabulary cards yet"
              : activeTab === PHRASES_TAB
                ? "No phrase cards yet"
                : "No cards in this deck yet"}
          </Text>
          <Text className="mt-2 text-center text-[16px] leading-7 text-[#888888]">
            {activeTab === null
              ? "Create word flashcards from a song's lyrics to start studying."
              : activeTab === PHRASES_TAB
                ? "Create line flashcards from a song's lyrics to start studying."
                : "Open a card under Words or Phrases, tap edit, and choose this deck under Deck."}
          </Text>
        </View>
      ) : (
        <ScrollView
          className="flex-1 px-4 pt-6"
          contentContainerClassName="pb-6"
          showsVerticalScrollIndicator={false}
        >
          {trackGroups.map((group) => (
            <FlashcardTrackGroup
              key={group.spotifyTrackId}
              group={group}
              variant={group.cards[0]?.selection_type === "verse" ? "verse" : "word"}
              onPreview={setPreviewCard}
              onEdit={handleEditCard}
              onDelete={handleDeleteCard}
            />
          ))}
        </ScrollView>
      )}

      <FlashcardPreviewModal
        card={previewCard}
        visible={previewCard !== null}
        onClose={() => setPreviewCard(null)}
      />

      <StatusBar style="light" />
    </View>
  );
}
