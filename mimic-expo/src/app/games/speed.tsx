import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "../../components/settings/ScreenHeader";
import { fetchFlashcards } from "../../lib/api/flashcards";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import {
  canPlaySpeedRound,
  nextSpeedQuestion,
  SPEED_MIN_CARDS,
  type SpeedCard,
  type SpeedQuestion,
  usableSpeedCards,
} from "../../lib/games/speedRound";

const ROUND_SECONDS = 60;

type Phase = "loading" | "unavailable" | "ready" | "playing" | "done";
type LastAnswer = { wasRight: boolean; word: string; meaning: string };

const bestKey = (language: string | null) => `game_speed_best_${language ?? "any"}`;

/** Sixty seconds of "does this meaning belong to this word?" over the saved words. */
export default function SpeedRoundScreen() {
  const insets = useSafeAreaInsets();
  const language = useStudyLanguage();
  const [phase, setPhase] = useState<Phase>("loading");
  const [cards, setCards] = useState<SpeedCard[]>([]);
  const [question, setQuestion] = useState<SpeedQuestion | null>(null);
  const [score, setScore] = useState(0);
  const [answered, setAnswered] = useState(0);
  const [secondsLeft, setSecondsLeft] = useState(ROUND_SECONDS);
  const [lastAnswer, setLastAnswer] = useState<LastAnswer | null>(null);
  const [best, setBest] = useState(0);
  const endsAt = useRef(0);

  useEffect(() => {
    let cancelled = false;
    setPhase("loading");
    Promise.all([
      fetchFlashcards(language ? { language } : {}),
      SecureStore.getItemAsync(bestKey(language)).catch(() => null),
    ])
      .then(([list, storedBest]) => {
        if (cancelled) {
          return;
        }
        const words = usableSpeedCards(list.flashcards.filter((card) => !card.is_suspended));
        setCards(words);
        setBest(Number(storedBest) || 0);
        setPhase(canPlaySpeedRound(words) ? "ready" : "unavailable");
      })
      .catch(() => {
        if (!cancelled) {
          setPhase("unavailable");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [language]);

  // The clock: counted from a fixed end time so it stays right if the screen stutters.
  useEffect(() => {
    if (phase !== "playing") {
      return;
    }
    const timer = setInterval(() => {
      const left = Math.max(0, Math.ceil((endsAt.current - Date.now()) / 1000));
      setSecondsLeft(left);
      if (left === 0) {
        setPhase("done");
      }
    }, 200);
    return () => clearInterval(timer);
  }, [phase]);

  // A finished round may be a new best for this language.
  useEffect(() => {
    if (phase === "done" && score > best) {
      setBest(score);
      SecureStore.setItemAsync(bestKey(language), String(score)).catch(() => {});
    }
  }, [best, language, phase, score]);

  const start = useCallback(() => {
    endsAt.current = Date.now() + ROUND_SECONDS * 1000;
    setScore(0);
    setAnswered(0);
    setSecondsLeft(ROUND_SECONDS);
    setLastAnswer(null);
    setQuestion(nextSpeedQuestion(cards, null));
    setPhase("playing");
  }, [cards]);

  const answer = useCallback(
    (saysRight: boolean) => {
      if (!question || phase !== "playing") {
        return;
      }
      const wasRight = saysRight === question.isCorrect;
      setScore((value) => value + (wasRight ? 1 : 0));
      setAnswered((value) => value + 1);
      // After a miss the real meaning stays on screen while the next word is answered.
      setLastAnswer({ wasRight, word: question.card.front_word, meaning: question.card.meaning });
      setQuestion(nextSpeedQuestion(cards, question.card.id));
    },
    [cards, phase, question],
  );

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: Math.max(insets.bottom, 16) }}
    >
      <ScreenHeader title="Speed round" />

      {phase === "loading" ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : phase === "unavailable" ? (
        <View className="flex-1 items-center justify-center px-8">
          <FontAwesome5 name="layer-group" size={28} color="#888888" />
          <Text className="mt-5 text-center text-[18px] font-bold text-white">
            Save a few more words first
          </Text>
          <Text className="mt-2 text-center text-[15px] leading-6 text-[#888888]">
            This game needs at least {SPEED_MIN_CARDS} saved words with different meanings in the
            language you are studying.
          </Text>
          <Pressable
            className="mt-8 border border-white px-8 py-3 active:opacity-80"
            onPress={() => router.back()}
          >
            <Text className="text-[16px] font-bold text-white">Back</Text>
          </Pressable>
        </View>
      ) : phase === "ready" ? (
        <View className="flex-1 justify-center px-6">
          <Text className="text-center text-[26px] font-bold text-white">
            Does the meaning match the word?
          </Text>
          <Text className="mt-3 text-center text-[16px] leading-6 text-[#888888]">
            Tap Yes or No. You have {ROUND_SECONDS} seconds and {cards.length} words.
          </Text>
          {best > 0 ? (
            <Text className="mt-6 text-center text-[14px] font-bold text-[#1DB954]">
              Your best: {best}
            </Text>
          ) : null}
          <Pressable
            className="mt-10 items-center bg-white py-4 active:opacity-90"
            onPress={start}
            accessibilityRole="button"
          >
            <Text className="text-[17px] font-bold text-black">Start</Text>
          </Pressable>
        </View>
      ) : phase === "playing" && question ? (
        <>
          <View className="px-4">
            <View className="flex-row items-center justify-between">
              <Text className="text-[15px] font-bold text-white">Score {score}</Text>
              <Text
                className={`text-[15px] font-bold ${secondsLeft <= 10 ? "text-[#ef4444]" : "text-white"}`}
                accessibilityLabel={`${secondsLeft} seconds left`}
              >
                {secondsLeft}s
              </Text>
            </View>
            <View className="mt-2 h-1 bg-[#222222]">
              <View
                className="h-1 bg-[#1DB954]"
                style={{ width: `${(secondsLeft / ROUND_SECONDS) * 100}%` }}
              />
            </View>
          </View>

          <View className="flex-1 items-center justify-center px-6">
            <Text className="text-center text-[44px] font-bold text-white">
              {question.card.front_word}
            </Text>
            {question.card.reading ? (
              <Text className="mt-2 text-[18px] text-[#888888]">({question.card.reading})</Text>
            ) : null}
            <Text className="mt-8 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
              Means
            </Text>
            <Text className="mt-2 text-center text-[26px] font-bold leading-9 text-white">
              {question.shownMeaning}
            </Text>
          </View>

          <View className="min-h-[52px] items-center justify-center px-6">
            {lastAnswer ? (
              <Text
                className={`text-center text-[14px] font-bold ${
                  lastAnswer.wasRight ? "text-[#1DB954]" : "text-[#ef4444]"
                }`}
                numberOfLines={2}
              >
                {lastAnswer.wasRight
                  ? "Right"
                  : `${lastAnswer.word} means ${lastAnswer.meaning}`}
              </Text>
            ) : null}
          </View>

          <View className="flex-row gap-3 px-4">
            <Pressable
              className="flex-1 flex-row items-center justify-center bg-[#ef4444] py-5 active:opacity-80"
              onPress={() => answer(false)}
              accessibilityRole="button"
              accessibilityLabel="No, the meaning does not match"
            >
              <FontAwesome5 name="times" size={16} color="#ffffff" />
              <Text className="ml-3 text-[18px] font-bold text-white">No</Text>
            </Pressable>
            <Pressable
              className="flex-1 flex-row items-center justify-center bg-[#1DB954] py-5 active:opacity-80"
              onPress={() => answer(true)}
              accessibilityRole="button"
              accessibilityLabel="Yes, the meaning matches"
            >
              <FontAwesome5 name="check" size={16} color="#ffffff" />
              <Text className="ml-3 text-[18px] font-bold text-white">Yes</Text>
            </Pressable>
          </View>
        </>
      ) : (
        <View className="flex-1 justify-center px-6">
          <Text className="text-center text-[11px] font-bold uppercase tracking-widest text-[#888888]">
            Time's up
          </Text>
          <Text className="mt-3 text-center text-[64px] font-bold text-white">{score}</Text>
          <Text className="text-center text-[16px] text-[#888888]">
            right out of {answered} answered
          </Text>
          <Text className="mt-6 text-center text-[14px] font-bold text-[#1DB954]">
            {score > 0 && score >= best ? "A new best" : `Your best: ${best}`}
          </Text>
          <Pressable
            className="mt-10 items-center bg-white py-4 active:opacity-90"
            onPress={start}
            accessibilityRole="button"
          >
            <Text className="text-[17px] font-bold text-black">Play again</Text>
          </Pressable>
          <Pressable
            className="mt-3 items-center border border-white py-4 active:opacity-80"
            onPress={() => router.back()}
            accessibilityRole="button"
          >
            <Text className="text-[17px] font-bold text-white">Done</Text>
          </Pressable>
        </View>
      )}
      <StatusBar style="light" />
    </View>
  );
}
