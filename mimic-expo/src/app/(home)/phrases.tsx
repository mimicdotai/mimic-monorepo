import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import {
  COMPLETED_TAB,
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
import { deckLabel } from "../../lib/flashcards/deckLabels";
import {
  flashcardToDraft,
  setFlashcardDraft,
} from "../../lib/flashcards/draft";
import { setPhraseFlashcardStats } from "../../lib/flashcards/stats";

export default function PhrasesScreen() {
  const insets = useSafeAreaInsets();
  const [activeTab, setActiveTab] = useState<DeckTab>(null);
  // False while the server has no user-made decks; the tabs then show Learning / Completed.
  const [hasDecks, setHasDecks] = useState(false);
  const [phraseCards, setPhraseCards] = useState<Flashcard[]>([]);
  // Each language has its own stack; switching language reloads this one.
  const studyLanguage = useStudyLanguage();
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [previewCard, setPreviewCard] = useState<Flashcard | null>(null);

  const loadPhraseFlashcards = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);

    try {
      const languagePreference = await fetchLanguagePreference();
      const response = await fetchFlashcards({
        language: languagePreference.language ?? undefined,
        includeSuspended: false,
      });

      const cards = response.flashcards.filter(
        (card) => card.selection_type === "verse",
      );

      setPhraseCards(cards);
      setPhraseFlashcardStats(computeFlashcardStats(cards));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load phrases.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadPhraseFlashcards();
    }, [loadPhraseFlashcards]),
  );

  const visibleCards = useMemo(
    () => cardsOfTab(phraseCards, activeTab, hasDecks),
    [activeTab, hasDecks, phraseCards],
  );

  const trackGroups = useMemo(
    () => groupFlashcardsByTrack(visibleCards),
    [visibleCards],
  );

  const handleDeleteCard = useCallback((card: Flashcard) => {
    confirmDeleteFlashcard(card, (deleted) => {
      setPreviewCard((current) => (current?.id === deleted.id ? null : current));
      setPhraseCards((cards) => {
        const remaining = cards.filter((item) => item.id !== deleted.id);
        setPhraseFlashcardStats(computeFlashcardStats(remaining));
        return remaining;
      });
    });
  }, []);

  const handleEditCard = useCallback((card: Flashcard) => {
    setFlashcardDraft(flashcardToDraft(card));
    router.push("/track/card/edit");
  }, []);

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="mx-4 mt-4">
        <Text className="text-[24px] font-bold text-white">
          {deckLabel(studyLanguage, "phrases")}
        </Text>
      </View>

      <FlashcardDeckTabs
        selectionType="verse"
        cards={phraseCards}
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
            onPress={loadPhraseFlashcards}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : visibleCards.length === 0 ? (
        <View className="flex-1 items-center justify-center px-6">
          <FontAwesome5 name="comment" size={28} color="#666666" />
          <Text className="mt-4 text-center text-[18px] font-bold text-white">
            {activeTab === COMPLETED_TAB
              ? "No completed phrases yet"
              : activeTab !== null
                ? "No cards in this deck yet"
                : "No phrase cards yet"}
          </Text>
          <Text className="mt-2 text-center text-[16px] leading-7 text-[#888888]">
            {activeTab === COMPLETED_TAB
              ? "Finish reviewing cards to see them here."
              : activeTab !== null
                ? "Open a card under Learning, tap edit, and choose this deck under Deck."
                : "Create line flashcards from a song's lyrics to start studying."}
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
              variant="verse"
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
