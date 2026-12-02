import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useState } from "react";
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
import {
  sendFeedback,
  type FeedbackCategory,
  type FeedbackRating,
} from "../../lib/api/account";

const CATEGORIES: { key: FeedbackCategory; label: string }[] = [
  { key: "bug", label: "Bug" },
  { key: "idea", label: "Idea" },
  { key: "song_request", label: "Song request" },
  { key: "other", label: "Other" },
];

const RATINGS: { key: FeedbackRating; label: string; hint: string }[] = [
  { key: "again", label: "Again", hint: "Not for me" },
  { key: "hard", label: "Hard", hint: "Rough edges" },
  { key: "good", label: "Good", hint: "Works well" },
  { key: "easy", label: "Easy", hint: "Love it" },
];

const MAX_LENGTH = 500;

export default function FeedbackScreen() {
  const insets = useSafeAreaInsets();
  const [category, setCategory] = useState<FeedbackCategory | null>(null);
  const [rating, setRating] = useState<FeedbackRating | null>(null);
  const [message, setMessage] = useState("");
  const [isSending, setIsSending] = useState(false);

  const canSend = !isSending && (category !== null || rating !== null || message.trim().length > 0);

  const handleSend = async () => {
    if (!canSend) {
      return;
    }
    setIsSending(true);
    try {
      await sendFeedback({ category, rating, message: message.trim() });
      Alert.alert("Thank you", "Your feedback was sent.");
      router.back();
    } catch {
      Alert.alert("Could not send", "Your feedback was not sent. Please try again.");
    } finally {
      setIsSending(false);
    }
  };

  return (
    <KeyboardAvoidingView
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top }}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScreenHeader title="Share feedback" />
      <ScrollView
        className="flex-1 px-4"
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <SectionLabel>What is it about?</SectionLabel>
        <View className="flex-row flex-wrap">
          {CATEGORIES.map((item) => {
            const active = category === item.key;
            return (
              <Pressable
                key={item.key}
                className={`mb-2 mr-2 border border-white px-4 py-2 active:opacity-70 ${
                  active ? "bg-white" : ""
                }`}
                onPress={() => setCategory(active ? null : item.key)}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
              >
                <Text className={`text-[15px] font-bold ${active ? "text-black" : "text-white"}`}>
                  {item.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <SectionLabel>Grade Mimic like a card</SectionLabel>
        <View className="flex-row">
          {RATINGS.map((item, index) => {
            const active = rating === item.key;
            return (
              <Pressable
                key={item.key}
                className={`flex-1 items-center border border-white py-3 active:opacity-70 ${
                  active ? "bg-white" : ""
                } ${index > 0 ? "ml-2" : ""}`}
                onPress={() => setRating(active ? null : item.key)}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
              >
                <Text className={`text-[16px] font-bold ${active ? "text-black" : "text-white"}`}>
                  {item.label}
                </Text>
                <Text className={`mt-1 text-[11px] ${active ? "text-[#444444]" : "text-[#888888]"}`}>
                  {item.hint}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <SectionLabel>Tell us more</SectionLabel>
        <View className="border border-white px-3 pb-2 pt-2">
          <TextInput
            className="min-h-[150px] text-[16px] text-white"
            multiline
            maxLength={MAX_LENGTH}
            placeholder="What happened? What should Mimic learn next?"
            placeholderTextColor="#666666"
            textAlignVertical="top"
            value={message}
            onChangeText={setMessage}
          />
          <Text className="text-right text-[12px] text-[#888888]">
            {message.length}/{MAX_LENGTH}
          </Text>
        </View>
      </ScrollView>

      <View className="px-4 pt-3" style={{ paddingBottom: insets.bottom + 16 }}>
        <Pressable
          className={`flex-row items-center justify-center border py-4 active:opacity-80 ${
            canSend ? "border-white bg-white" : "border-[#444444]"
          }`}
          disabled={!canSend}
          onPress={handleSend}
          accessibilityRole="button"
        >
          {isSending ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <>
              <Text className={`text-[17px] font-bold ${canSend ? "text-black" : "text-[#666666]"}`}>
                Send feedback
              </Text>
              <FontAwesome5
                name="paper-plane"
                size={14}
                color={canSend ? "#000000" : "#666666"}
                style={{ marginLeft: 10 }}
              />
            </>
          )}
        </Pressable>
      </View>
      <StatusBar style="light" />
    </KeyboardAvoidingView>
  );
}
