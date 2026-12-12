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

import { FlashcardPreviewModal } from "../../components/flashcards/FlashcardPreviewModal";
import { FlashcardTrackGroup } from "../../components/flashcards/FlashcardTrackGroup";
import { ApiError } from "../../lib/api/client";
import { fetchFlashcards, type Flashcard } from "../../lib/api/flashcards";
import {
  computeFlashcardStats,
  groupFlashcardsByTrack,
  isFlashcardComplete,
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
import { setVocabularyFlashcardStats } from "../../lib/flashcards/stats";

type VocabularyView = "vocabulary" | "completed";

export default function VocabularyScreen() {
  const insets = useSafeAreaInsets();
  const [activeView, setActiveView] = useState<VocabularyView>("vocabulary");
  const [wordCards, setWordCards] = useState<Flashcard[]>([]);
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

      const cards = response.flashcards.filter(
        (card) => card.selection_type === "word",
      );

      setWordCards(cards);
      setVocabularyFlashcardStats(computeFlashcardStats(cards));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load vocabulary.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadWordFlashcards();
    }, [loadWordFlashcards]),
  );

  const stats = useMemo(() => computeFlashcardStats(wordCards), [wordCards]);

  const visibleCards = useMemo(() => {
    if (activeView === "completed") {
      return wordCards.filter(isFlashcardComplete);
    }

    return wordCards;
  }, [activeView, wordCards]);

  const trackGroups = useMemo(
    () => groupFlashcardsByTrack(visibleCards),
    [visibleCards],
  );

  const handleDeleteCard = useCallback((card: Flashcard) => {
    confirmDeleteFlashcard(card, (deleted) => {
      setPreviewCard((current) => (current?.id === deleted.id ? null : current));
      setWordCards((cards) => {
        const remaining = cards.filter((item) => item.id !== deleted.id);
        setVocabularyFlashcardStats(computeFlashcardStats(remaining));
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
          {deckLabel(studyLanguage, "vocabulary")}
        </Text>
      </View>

      <View className="flex-row border border-white mx-4 mt-4">
        <Pressable
          className={`flex-1 items-center py-3 active:opacity-80 ${
            activeView === "vocabulary" ? "bg-white" : "bg-black"
          }`}
          onPress={() => setActiveView("vocabulary")}
        >
          <Text
            className={`text-[14px] font-bold ${
              activeView === "vocabulary" ? "text-black" : "text-white"
            }`}
          >
            Learning {stats.inProgress}
          </Text>
        </Pressable>

        <Pressable
          className={`flex-1 items-center border-l border-white py-3 active:opacity-80 ${
            activeView === "completed" ? "bg-white" : "bg-black"
          }`}
          onPress={() => setActiveView("completed")}
        >
          <Text
            className={`text-[14px] font-bold ${
              activeView === "completed" ? "text-black" : "text-white"
            }`}
          >
            Completed {stats.completed}
          </Text>
        </Pressable>
      </View>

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
          <FontAwesome5 name="book" size={28} color="#666666" />
          <Text className="mt-4 text-center text-[18px] font-bold text-white">
            {activeView === "completed"
              ? "No completed vocabulary yet"
              : "No vocabulary cards yet"}
          </Text>
          <Text className="mt-2 text-center text-[16px] leading-7 text-[#888888]">
            {activeView === "completed"
              ? "Finish reviewing cards to see them here."
              : "Create word flashcards from a song's lyrics to start studying."}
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
              variant="word"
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
