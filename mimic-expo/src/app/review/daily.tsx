import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Modal,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { showCardsLeft } from "../../lib/widget/cardsLeft";

import { DailyDeckCard } from "../../components/review/DailyDeckCard";
import { ApiError } from "../../lib/api/client";
import {
  createUserDeck,
  deleteUserDeck,
  fetchDailyFlashcards,
  renameUserDeck,
  type DailyDeck,
  type FlashcardSelectionType,
} from "../../lib/api/flashcards";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";

export default function DailyReviewScreen() {
  const insets = useSafeAreaInsets();
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [decks, setDecks] = useState<DailyDeck[]>([]);
  // The user's own decks; null when the server does not have them yet.
  const [ownDecks, setOwnDecks] = useState<DailyDeck[] | null>(null);
  const [language, setLanguage] = useState<string | null>(null);
  // The name box: for a new deck, or for renaming the deck with this id.
  const [deckForm, setDeckForm] = useState<{
    deckId: string | null;
    name: string;
    type: FlashcardSelectionType;
  } | null>(null);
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

          {decks.map((deck) => (
            <DailyDeckCard
              key={deck.deck_id ?? deck.deck_type}
              deck={deck}
              onPress={() => handleOpenDeck(deck)}
              onManage={deck.deck_id ? () => handleManageDeck(deck) : undefined}
            />
          ))}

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

          {ownDecks && ownDecks.length > 0 ? (
            <Text className="mb-2 mt-2 text-[11px] font-bold tracking-wide text-[#888888]">
              YOUR DECKS
            </Text>
          ) : null}
          {(ownDecks ?? []).map((deck) => (
            <DailyDeckCard
              key={deck.deck_id ?? deck.deck_type}
              deck={deck}
              onPress={() => handleOpenDeck(deck)}
              onManage={deck.deck_id ? () => handleManageDeck(deck) : undefined}
            />
          ))}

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

      <Modal
        visible={deckForm !== null}
        transparent
        animationType="fade"
        onRequestClose={() => setDeckForm(null)}
      >
        <View className="flex-1 justify-center bg-black/80 px-6">
          <View className="border border-[#333333] bg-black p-4">
            <Text className="text-[18px] font-bold text-white">
              {deckForm?.deckId ? "Rename deck" : "New deck"}
            </Text>
            <TextInput
              className="mt-4 border border-[#333333] px-3 py-3 text-[16px] text-white"
              placeholder="Deck name, e.g. Hard verbs"
              placeholderTextColor="#666666"
              value={deckForm?.name ?? ""}
              onChangeText={(name) => setDeckForm((form) => (form ? { ...form, name } : form))}
              maxLength={40}
              autoFocus
            />
            {deckForm && !deckForm.deckId ? (
              <>
                <Text className="mb-2 mt-4 text-[13px] text-[#888888]">What goes in it</Text>
                <View className="flex-row border border-white">
                  {(
                    [
                      { type: "word", label: "Words" },
                      { type: "verse", label: "Phrases" },
                    ] as const
                  ).map((option) => {
                    const active = deckForm.type === option.type;
                    return (
                      <Pressable
                        key={option.type}
                        className={`flex-1 items-center py-3 active:opacity-80 ${
                          active ? "bg-white" : "bg-black"
                        } ${option.type === "verse" ? "border-l border-white" : ""}`}
                        onPress={() =>
                          setDeckForm((form) => (form ? { ...form, type: option.type } : form))
                        }
                        accessibilityRole="button"
                        accessibilityState={{ selected: active }}
                      >
                        <Text
                          className={`text-[15px] font-bold ${active ? "text-black" : "text-white"}`}
                        >
                          {option.label}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
                <Text className="mt-3 text-[13px] leading-5 text-[#888888]">
                  Put cards in it from a card's edit screen, under Deck.
                </Text>
              </>
            ) : null}
            <View className="mt-5 flex-row">
              <Pressable
                className="mr-3 flex-1 items-center border border-[#333333] py-3 active:opacity-80"
                onPress={() => setDeckForm(null)}
              >
                <Text className="text-[15px] font-bold text-white">Cancel</Text>
              </Pressable>
              <Pressable
                className="flex-1 items-center bg-white py-3 active:opacity-90 disabled:opacity-50"
                disabled={isSavingDeck || !deckForm?.name.trim()}
                onPress={handleSaveDeck}
              >
                {isSavingDeck ? (
                  <ActivityIndicator color="#000000" />
                ) : (
                  <Text className="text-[15px] font-bold text-black">Save</Text>
                )}
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>

      <StatusBar style="light" />
    </View>
  );
}
