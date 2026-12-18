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
import {
  setPhraseFlashcardStats,
  setVocabularyFlashcardStats,
} from "../../lib/flashcards/stats";

type CardKind = "word" | "verse";

const KINDS: { key: CardKind; deck: "vocabulary" | "phrases" }[] = [
  { key: "word", deck: "vocabulary" },
  { key: "verse", deck: "phrases" },
];

/** Tells the tab bar how many word and phrase cards there are. */
function publishStats(cards: Flashcard[]): void {
  setVocabularyFlashcardStats(
    computeFlashcardStats(cards.filter((card) => card.selection_type === "word")),
  );
  setPhraseFlashcardStats(
    computeFlashcardStats(cards.filter((card) => card.selection_type === "verse")),
  );
}

export default function VocabularyScreen() {
  const insets = useSafeAreaInsets();
  // Word cards and phrase cards live on this one tab; the switch at the top picks which.
  const [kind, setKind] = useState<CardKind>("word");
  const [activeTab, setActiveTab] = useState<DeckTab>(null);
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
        includeSuspended: false,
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

  const wordCards = useMemo(
    () => allCards.filter((card) => card.selection_type === kind),
    [allCards, kind],
  );

  const visibleCards = useMemo(
    () => cardsOfTab(wordCards, activeTab, hasDecks),
    [activeTab, hasDecks, wordCards],
  );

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

  const isWords = kind === "word";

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

      <View className="mx-4 mt-4 flex-row">
        {KINDS.map((item, index) => {
          const active = kind === item.key;
          const count = allCards.filter((card) => card.selection_type === item.key).length;
          return (
            <Pressable
              key={item.key}
              className={`h-11 flex-1 flex-row items-center justify-center border active:opacity-80 ${
                active ? "border-white bg-white" : "border-[#333333]"
              } ${index > 0 ? "ml-2" : ""}`}
              onPress={() => {
                setKind(item.key);
                setActiveTab(null);
              }}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
            >
              <Text className={`text-[14px] font-bold ${active ? "text-black" : "text-white"}`}>
                {item.key === "word" ? "Words" : "Phrases"}
                {count > 0 ? ` ${count}` : ""}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <FlashcardDeckTabs
        key={kind}
        selectionType={kind}
        cards={wordCards}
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
            {activeTab === COMPLETED_TAB
              ? isWords
                ? "No completed vocabulary yet"
                : "No completed phrases yet"
              : activeTab !== null
                ? "No cards in this deck yet"
                : isWords
                  ? "No vocabulary cards yet"
                  : "No phrase cards yet"}
          </Text>
          <Text className="mt-2 text-center text-[16px] leading-7 text-[#888888]">
            {activeTab === COMPLETED_TAB
              ? "Finish reviewing cards to see them here."
              : activeTab !== null
                ? "Open a card under Learning, tap edit, and choose this deck under Deck."
                : isWords
                  ? "Create word flashcards from a song's lyrics to start studying."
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
              variant={kind}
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
