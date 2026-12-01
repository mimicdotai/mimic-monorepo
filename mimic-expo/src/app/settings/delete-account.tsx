import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, SectionLabel } from "../../components/settings/ScreenHeader";
import { deleteAccount } from "../../lib/api/account";
import { fetchFlashcards, fetchReviewStreak } from "../../lib/api/flashcards";
import { clearAccessToken } from "../../lib/auth/token";

const REASONS: { key: string; label: string }[] = [
  { key: "not_learning", label: "I'm not learning effectively" },
  { key: "found_other_app", label: "I found a different app" },
  { key: "taking_a_break", label: "Just taking a break" },
  { key: "privacy", label: "Privacy concerns" },
  { key: "other", label: "Other" },
];

const MAX_LENGTH = 300;

export default function DeleteAccountScreen() {
  const insets = useSafeAreaInsets();
  const [reason, setReason] = useState<string | null>(null);
  const [details, setDetails] = useState("");
  const [streakDays, setStreakDays] = useState<number | null>(null);
  const [cardCount, setCardCount] = useState<number | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    fetchReviewStreak()
      .then((data) => setStreakDays(data.current_streak))
      .catch(() => {});
    fetchFlashcards({ includeSuspended: true })
      .then((data) => setCardCount(data.total))
      .catch(() => {});
  }, []);

  const erased = [
    streakDays ? `Your ${streakDays}-day streak` : "Your streak and unlocked rewards",
    cardCount !== null ? `${cardCount} saved flash cards` : "Your saved flash cards",
    "All vocabulary & review progress",
  ];

  const runDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteAccount({ reason, details: details.trim() });
      await clearAccessToken();
      if (router.canDismiss()) {
        router.dismissAll();
      }
      router.replace("/login");
    } catch {
      Alert.alert("Could not delete", "Your account was not deleted. Please try again.");
      setIsDeleting(false);
    }
  };

  const handleDelete = () => {
    if (!reason || isDeleting) {
      return;
    }
    Alert.alert(
      "Delete your account?",
      "This cannot be undone. Your cards, progress and streak will be erased.",
      [
        { text: "Cancel", style: "cancel" },
        { text: "Delete account", style: "destructive", onPress: runDelete },
      ],
    );
  };

  const canDelete = reason !== null && !isDeleting;

  return (
    <KeyboardAvoidingView
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top }}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScreenHeader title="Delete account" />
      <ScrollView
        className="flex-1 px-4"
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        contentContainerClassName="pb-6"
      >
        <Text className="mt-2 text-[22px] font-bold text-white">Why are you leaving?</Text>
        <Text className="mb-4 mt-1 text-[14px] text-[#888888]">
          Pick the closest reason. It helps us make Mimic better.
        </Text>

        {REASONS.map((item) => {
          const active = reason === item.key;
          return (
            <Pressable
              key={item.key}
              className={`mb-3 flex-row items-center border px-4 py-4 active:opacity-70 ${
                active ? "border-[#1DB954]" : "border-white"
              }`}
              onPress={() => setReason(item.key)}
              accessibilityRole="radio"
              accessibilityState={{ selected: active }}
            >
              <View
                className={`h-5 w-5 items-center justify-center rounded-full border-2 ${
                  active ? "border-[#1DB954]" : "border-[#888888]"
                }`}
              >
                {active ? <View className="h-2.5 w-2.5 rounded-full bg-[#1DB954]" /> : null}
              </View>
              <Text className="ml-4 text-[16px] font-bold text-white">{item.label}</Text>
            </Pressable>
          );
        })}

        <SectionLabel>Tell us more · optional</SectionLabel>
        <View className="border border-white px-3 pb-2 pt-2">
          <TextInput
            className="min-h-[110px] text-[16px] text-white"
            multiline
            maxLength={MAX_LENGTH}
            placeholder="What could we have done differently?"
            placeholderTextColor="#666666"
            textAlignVertical="top"
            value={details}
            onChangeText={setDetails}
          />
          <Text className="text-right text-[12px] text-[#888888]">
            {details.length}/{MAX_LENGTH}
          </Text>
        </View>

        <View className="mt-5 border border-[#b0555d] px-4 py-4">
          <View className="flex-row items-center">
            <FontAwesome5 name="exclamation-triangle" size={15} color="#e0626c" />
            <Text className="ml-3 text-[16px] font-bold text-white">This permanently erases</Text>
          </View>
          {erased.map((line) => (
            <View key={line} className="mt-3 flex-row items-center">
              <View className="h-1.5 w-1.5 rounded-full bg-[#e0626c]" />
              <Text className="ml-3 text-[15px] text-[#cccccc]">{line}</Text>
            </View>
          ))}
        </View>
      </ScrollView>

      <View className="px-4 pt-3" style={{ paddingBottom: insets.bottom + 16 }}>
        <Pressable
          className={`flex-row items-center justify-center py-4 active:opacity-80 ${
            canDelete ? "bg-[#b0555d]" : "bg-[#4a2227]"
          }`}
          disabled={!canDelete}
          onPress={handleDelete}
          accessibilityRole="button"
        >
          {isDeleting ? (
            <ActivityIndicator color="#ffffff" />
          ) : (
            <>
              <FontAwesome5 name="trash-alt" size={15} color={canDelete ? "#ffffff" : "#9a7a7d"} />
              <Text
                className={`ml-3 text-[17px] font-bold ${
                  canDelete ? "text-white" : "text-[#9a7a7d]"
                }`}
              >
                Delete account
              </Text>
            </>
          )}
        </Pressable>
      </View>
      <StatusBar style="light" />
    </KeyboardAvoidingView>
  );
}
