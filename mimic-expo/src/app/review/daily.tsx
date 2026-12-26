import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { showCardsLeft } from "../../lib/widget/cardsLeft";

import { DailyDeckCard } from "../../components/review/DailyDeckCard";
import { DeckFormModal, type DeckForm } from "../../components/review/DeckFormModal";
import { ApiError } from "../../lib/api/client";
import {
  createUserDeck,
  deleteUserDeck,
  fetchDailyFlashcards,
  renameUserDeck,
  type DailyDeck,
} from "../../lib/api/flashcards";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";
import { FirstTimeTutorial } from "../../components/tutorial/Tutorial";

export default function DailyReviewScreen() {
  const insets = useSafeAreaInsets();
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [decks, setDecks] = useState<DailyDeck[]>([]);
  // The user's own decks; null when the server does not have them yet.
  const [ownDecks, setOwnDecks] = useState<DailyDeck[] | null>(null);
  const [language, setLanguage] = useState<string | null>(null);
  const [deckForm, setDeckForm] = useState<DeckForm | null>(null);
  const [isSavingDeck, setIsSavingDeck] = useState(false);

  const loadDaily = useCallback(async (refresh = false) => {
    if (refresh) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }

    setLoadError(null);

    try {
      const languagePreference = await fetchLanguagePreference();
      const response = await fetchDailyFlashcards(
        languagePreference.language ?? undefined,
      );

      setDecks(response.decks);
      setOwnDecks(response.custom_decks ?? null);
      setLanguage(languagePreference.language ?? null);
      // Keep the home-screen widget's count in step, also right after a review.
      void showCardsLeft(response, languagePreference.language ?? null);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      setLoadError("Could not load daily review.");
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadDaily();
    }, [loadDaily]),
  );

  const handleOpenDeck = useCallback((deck: DailyDeck) => {
    router.push({
      pathname: "/review/session",
      params: {
        selectionType: deck.selection_type,
        ...(deck.deck_id ? { deckId: deck.deck_id } : {}),
      },
    });
  }, []);

  const handleSaveDeck = useCallback(async () => {
    const name = deckForm?.name.trim();
    if (!deckForm || !name || isSavingDeck) {
      return;
    }
    setIsSavingDeck(true);
    try {
      if (deckForm.deckId) {
        await renameUserDeck(deckForm.deckId, name);
      } else {
        await createUserDeck({
          name,
          selection_type: deckForm.type,
          ...(language ? { language } : {}),
        });
      }
      setDeckForm(null);
      await loadDaily(true);
    } catch (error) {
      Alert.alert(
        "Could not save the deck",
        error instanceof ApiError && error.message ? error.message : "Please try again.",
      );
    } finally {
      setIsSavingDeck(false);
    }
  }, [deckForm, isSavingDeck, language, loadDaily]);

  const handleManageDeck = useCallback(
    (deck: DailyDeck) => {
      if (!deck.deck_id) {
        return;
      }
      const deckId = deck.deck_id;
      const builtIn = deck.selection_type === "word" ? "Vocabulary" : "Phrases";
      Alert.alert(deck.label, undefined, [
        {
          text: "Rename",
          onPress: () => setDeckForm({ deckId, name: deck.label, type: deck.selection_type }),
        },
        {
          text: "Delete deck",
          style: "destructive",
          onPress: () =>
            Alert.alert(
              `Delete "${deck.label}"?`,
              `Its ${deck.total} card${deck.total === 1 ? "" : "s"} will not be deleted. They move back to ${builtIn}.`,
              [
                { text: "Cancel", style: "cancel" },
                {
                  text: "Delete deck",
                  style: "destructive",
                  onPress: () => {
                    deleteUserDeck(deckId)
                      .then(() => loadDaily(true))
                      .catch(() => Alert.alert("Could not delete the deck", "Please try again."));
                  },
                },
              ],
            ),
        },
        { text: "Cancel", style: "cancel" },
      ]);
    },
    [loadDaily],
  );

  const allDecks = [...decks, ...(ownDecks ?? [])];
  const totalRemaining = allDecks.reduce((sum, deck) => sum + deck.remaining_today, 0);

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center px-4 py-4">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => router.back()}
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>

        <Text className="ml-2 text-[18px] font-bold text-white">Daily review</Text>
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
            onPress={() => loadDaily()}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : (
        <ScrollView
          className="flex-1 px-4"
          contentContainerClassName="pb-6"
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={isRefreshing}
              onRefresh={() => loadDaily(true)}
              tintColor="#ffffff"
            />
          }
        >
          <Text className="mb-3 text-[16px] text-white">
            {totalRemaining > 0
              ? `${totalRemaining} card${totalRemaining === 1 ? "" : "s"} ready to review`
              : "You're caught up for today"}
          </Text>

          {/* Each built-in deck, with the user's own decks of the same kind right under it. */}
          {decks.map((deck) => (
            <View key={deck.deck_type}>
              <DailyDeckCard deck={deck} onPress={() => handleOpenDeck(deck)} />
              {(ownDecks ?? [])
                .filter((own) => own.selection_type === deck.selection_type)
                .map((own) => (
                  <View key={own.deck_id} className="ml-4">
                    <DailyDeckCard
                      deck={own}
                      onPress={() => handleOpenDeck(own)}
                      onManage={() => handleManageDeck(own)}
                    />
                  </View>
                ))}
            </View>
          ))}

          <Pressable
            className="mb-3 flex-row items-center border border-[#333333] px-4 py-3 active:opacity-80"
            onPress={() => router.push("/review/practice")}
            accessibilityRole="button"
          >
            <View className="mr-4 h-12 w-12 items-center justify-center border border-[#333333]">
              <FontAwesome5 name="dumbbell" size={16} color="#1DB954" />
            </View>
            <View className="flex-1">
              <Text className="text-[17px] font-bold text-white">Practice</Text>
              <Text className="mt-0.5 text-[13px] text-[#888888]">
                Go through a past day or all your cards, and get a grade.
              </Text>
            </View>
            <FontAwesome5 name="chevron-right" size={12} color="#888888" />
          </Pressable>

          {/* The mini games are switched off for now; their screens are still in the app. */}
          <Pressable
            className="mb-3 flex-row items-center border border-[#333333] px-4 py-3 active:opacity-80"
            onPress={() => router.push("/analytics")}
            accessibilityRole="button"
            accessibilityLabel="Analytics. See your streak, cards and progress."
          >
            <View className="h-11 w-11 items-center justify-center border border-[#333333]">
              <FontAwesome5 name="chart-bar" size={16} color="#1DB954" />
            </View>
            <View className="ml-4 flex-1">
              <Text className="text-[17px] font-bold text-white">Analytics</Text>
              <Text className="mt-0.5 text-[14px] leading-5 text-[#888888]">
                See your streak, cards and progress.
              </Text>
            </View>
            <FontAwesome5 name="chevron-right" size={12} color="#888888" />
          </Pressable>

          {ownDecks ? (
            <Pressable
              className="mb-3 flex-row items-center justify-center border border-dashed border-[#444444] py-3 active:opacity-80"
              onPress={() => setDeckForm({ deckId: null, name: "", type: "word" })}
              accessibilityRole="button"
              accessibilityLabel="Make a new deck"
            >
              <FontAwesome5 name="plus" size={12} color="#ffffff" />
              <Text className="ml-2 text-[15px] font-bold text-white">New deck</Text>
            </Pressable>
          ) : null}
        </ScrollView>
      )}

      <DeckFormModal
        form={deckForm}
        onChange={setDeckForm}
        onCancel={() => setDeckForm(null)}
        onSave={handleSaveDeck}
        isSaving={isSavingDeck}
      />

      <FirstTimeTutorial id="flashcards" />
      <StatusBar style="light" />
    </View>
  );
}
