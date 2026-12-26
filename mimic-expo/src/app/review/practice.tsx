import { FontAwesome5 } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState, useMemo } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ReviewCardContent } from "../../components/review/ReviewCardContent";
import { ReviewRatingButtons } from "../../components/review/ReviewRatingButtons";
import { ScreenHeader } from "../../components/settings/ScreenHeader";
import { fetchFlashcardSettings } from "../../lib/api/account";
import { ApiError } from "../../lib/api/client";
import {
  fetchPracticeCards,
  fetchPracticeDays,
  type PracticeDays,
  type PracticeDeck,
  type FlashcardSelectionType,
  type ReviewQueueCard as QueueCard,
  type ReviewRating,
} from "../../lib/api/flashcards";
import {
  reportSpeechFailure,
  speakText,
  stopActiveAudio,
} from "../../lib/flashcards/audio";

/** A practice card also says whether it is a word or a line. */
type ReviewQueueCard = QueueCard & { selection_type?: FlashcardSelectionType };

/** What each answer is worth, and the grade the whole lesson gets, marked the way a card is. */
const POINTS: Record<ReviewRating, number> = {
  again: 0,
  hard: 1,
  good: 2,
  easy: 3,
};
const GRADES: {
  rating: ReviewRating;
  label: string;
  color: string;
  from: number;
  note: string;
}[] = [
  {
    rating: "easy",
    label: "Easy",
    color: "#9b59b6",
    from: 85,
    note: "You know these cards well.",
  },
  {
    rating: "good",
    label: "Good",
    color: "#1DB954",
    from: 60,
    note: "Most of these have stuck.",
  },
  {
    rating: "hard",
    label: "Hard",
    color: "#4da3ff",
    from: 40,
    note: "These need a few more rounds.",
  },
  {
    rating: "again",
    label: "Again",
    color: "#ff4444",
    from: 0,
    note: "Worth going through once more.",
  },
];
const NO_LABELS = { again: "", hard: "", good: "", easy: "" };

function dayName(date: string): string {
  const day = new Date(`${date}T12:00:00Z`);
  const today = new Date().toISOString().slice(0, 10);
  const yesterday = new Date(Date.now() - 24 * 3600 * 1000)
    .toISOString()
    .slice(0, 10);
  if (date === today) {
    return "Today";
  }
  if (date === yesterday) {
    return "Yesterday";
  }
  return day.toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

/**
 * Practice: go through the cards of a day already studied, or every card studied so far, and
 * get a grade for the lesson. Nothing is saved: no card's schedule, daily limit or streak
 * changes.
 */
export default function PracticeScreen() {
  const insets = useSafeAreaInsets();
  // The deck practised, when opened from one; without it, every deck.
  const params = useLocalSearchParams<{
    selectionType?: string;
    deckId?: string;
    label?: string;
  }>();
  const deck = useMemo<PracticeDeck>(
    () => ({
      selectionType:
        params.selectionType === "verse"
          ? "verse"
          : params.selectionType === "word"
            ? "word"
            : undefined,
      deckId: params.deckId || undefined,
    }),
    [params.selectionType, params.deckId],
  );
  const [choices, setChoices] = useState<PracticeDays | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [title, setTitle] = useState("");
  const [cards, setCards] = useState<ReviewQueueCard[] | null>(null);
  const [isStarting, setIsStarting] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [side, setSide] = useState<"front" | "back">("front");
  const [answers, setAnswers] = useState<ReviewRating[]>([]);
  const [showReading, setShowReading] = useState(true);

  const signedOut = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      router.replace("/login");
      return true;
    }
    return false;
  };

  useEffect(() => {
    fetchPracticeDays(deck)
      .then(setChoices)
      .catch((error) => {
        if (!signedOut(error)) {
          setLoadError(true);
        }
      });
    fetchFlashcardSettings()
      .then((settings) => setShowReading(settings.show_reading_on_question))
      .catch(() => {});
    return () => {
      void stopActiveAudio();
    };
  }, [deck]);

  const start = useCallback(
    (day: string | null, name: string) => {
      setIsStarting(day ?? "all");
      fetchPracticeCards(day, deck)
        .then((data) => {
          setTitle(name);
          setCards(data.cards);
          setIndex(0);
          setSide("front");
          setAnswers([]);
        })
        .catch((error) => {
          if (!signedOut(error)) {
            setLoadError(true);
          }
        })
        .finally(() => setIsStarting(null));
    },
    [deck],
  );

  const card = cards?.[index] ?? null;
  const isDone = cards !== null && index >= cards.length;

  const rate = (rating: ReviewRating) => {
    void stopActiveAudio();
    setAnswers((current) => [...current, rating]);
    setSide("front");
    setIndex((current) => current + 1);
  };

  const play = () => {
    if (!card) {
      return;
    }
    const text =
      side === "back" ? card.example_lyric || card.front_word : card.front_word;
    speakText(text, card.language).catch(() => reportSpeechFailure());
  };

  const points = answers.reduce((sum, rating) => sum + POINTS[rating], 0);
  const percent =
    answers.length > 0 ? Math.round((points / (answers.length * 3)) * 100) : 0;
  const grade =
    GRADES.find((item) => percent >= item.from) ?? GRADES[GRADES.length - 1];
  const count = (rating: ReviewRating) =>
    answers.filter((item) => item === rating).length;

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader
        title={
          cards
            ? title
            : params.label
              ? `Practice · ${params.label}`
              : "Practice"
        }
      />
      {cards === null ? (
        <ScrollView
          className="flex-1 px-4"
          contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
          showsVerticalScrollIndicator={false}
        >
          <Text className="mb-4 mt-2 text-[15px] leading-6 text-[#888888]">
            Go through cards you have studied before and get a grade for the
            lesson. Practice does not change when your cards come back, your
            daily limits or your streak.
          </Text>
          {loadError ? (
            <Text className="py-8 text-center text-[15px] text-[#888888]">
              Could not load your practice. Go back and try again.
            </Text>
          ) : choices === null ? (
            <View className="items-center py-10">
              <ActivityIndicator color="#ffffff" />
            </View>
          ) : choices.all_cards === 0 ? (
            <Text className="py-8 text-center text-[15px] leading-6 text-[#888888]">
              Nothing to practise yet. Study some cards in Daily review first,
              and they will show up here.
            </Text>
          ) : (
            <>
              <Pressable
                className="mb-6 flex-row items-center bg-white px-4 py-4 active:opacity-80"
                onPress={() =>
                  start(
                    null,
                    params.label ? `All of ${params.label}` : "All my cards",
                  )
                }
                disabled={isStarting !== null}
                accessibilityRole="button"
              >
                <View className="flex-1 pr-3">
                  <Text className="text-[17px] font-bold text-black">
                    {params.label ? "All cards in this deck" : "All my cards"}
                  </Text>
                  <Text className="mt-1 text-[13px] text-[#444444]">
                    {choices.all_cards}{" "}
                    {choices.all_cards === 1 ? "card" : "cards"} studied so far
                    {choices.all_cards > 200 ? ", 200 at a time" : ""}
                  </Text>
                </View>
                {isStarting === "all" ? (
                  <ActivityIndicator color="#000000" size="small" />
                ) : (
                  <FontAwesome5 name="play" size={14} color="#000000" />
                )}
              </Pressable>
              <Text className="mb-2 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
                A day you studied
              </Text>
              {choices.days.map((day) => (
                <Pressable
                  key={day.date}
                  className="mb-3 flex-row items-center border border-white px-4 py-4 active:opacity-80"
                  onPress={() => start(day.date, dayName(day.date))}
                  disabled={isStarting !== null}
                  accessibilityRole="button"
                >
                  <View className="flex-1 pr-3">
                    <Text className="text-[17px] font-bold text-white">
                      {dayName(day.date)}
                    </Text>
                    <Text className="mt-1 text-[13px] text-[#888888]">
                      {day.cards} {day.cards === 1 ? "card" : "cards"}
                    </Text>
                  </View>
                  {isStarting === day.date ? (
                    <ActivityIndicator color="#ffffff" size="small" />
                  ) : (
                    <FontAwesome5
                      name="chevron-right"
                      size={14}
                      color="#ffffff"
                    />
                  )}
                </Pressable>
              ))}
            </>
          )}
        </ScrollView>
      ) : isDone ? (
        <ScrollView
          className="flex-1 px-4"
          contentContainerStyle={{
            paddingBottom: insets.bottom + 24,
            paddingTop: 24,
          }}
        >
          {answers.length === 0 ? (
            <Text className="py-8 text-center text-[15px] text-[#888888]">
              There were no cards in this lesson.
            </Text>
          ) : (
            <>
              <Text className="text-center text-[11px] font-bold uppercase tracking-widest text-[#888888]">
                Your grade for this lesson
              </Text>
              <View
                className="mt-4 items-center py-6"
                style={{ backgroundColor: grade.color }}
              >
                <Text className="text-[40px] font-bold text-white">
                  {grade.label}
                </Text>
                <Text className="mt-1 text-[18px] font-bold text-white">
                  {percent}%
                </Text>
              </View>
              <Text className="mt-4 text-center text-[15px] leading-6 text-[#cccccc]">
                {grade.note}
              </Text>
              <View className="mt-6 flex-row">
                {[...GRADES].reverse().map((item) => (
                  <View key={item.rating} className="flex-1 items-center">
                    <Text
                      className="text-[22px] font-bold"
                      style={{ color: item.color }}
                    >
                      {count(item.rating)}
                    </Text>
                    <Text className="mt-1 text-[12px] text-[#888888]">
                      {item.label}
                    </Text>
                  </View>
                ))}
              </View>
              <Text className="mt-6 text-center text-[13px] leading-5 text-[#666666]">
                {answers.length} {answers.length === 1 ? "card" : "cards"}. This
                was practice: nothing about your cards has changed.
              </Text>
            </>
          )}
          <Pressable
            className="mt-8 items-center bg-white py-4 active:opacity-80"
            onPress={() => setCards(null)}
            accessibilityRole="button"
          >
            <Text className="text-[16px] font-bold text-black">
              Practise something else
            </Text>
          </Pressable>
          <Pressable
            className="mt-3 items-center border border-white py-4 active:opacity-80"
            onPress={() => router.back()}
            accessibilityRole="button"
          >
            <Text className="text-[16px] font-bold text-white">Done</Text>
          </Pressable>
        </ScrollView>
      ) : card ? (
        <>
          <Text className="px-4 text-[13px] text-[#888888]">
            Card {index + 1} of {cards.length} · practice
          </Text>
          <ScrollView
            className="flex-1"
            contentContainerStyle={{
              flexGrow: 1,
              justifyContent: "center",
              paddingVertical: 16,
            }}
            showsVerticalScrollIndicator={false}
          >
            <ReviewCardContent
              card={card}
              selectionType={card.selection_type ?? "word"}
              side={side}
              onPlayAudio={play}
              showReadingOnQuestion={showReading}
              canPlayAudio
            />
          </ScrollView>
          <View
            className="border-t border-[#222222] px-4 pt-4"
            style={{ paddingBottom: insets.bottom + 12 }}
          >
            {side === "front" ? (
              <Pressable
                className="items-center bg-white py-4 active:opacity-80"
                onPress={() => setSide("back")}
                accessibilityRole="button"
              >
                <Text className="text-[17px] font-bold text-black">
                  Show answer
                </Text>
              </Pressable>
            ) : (
              <ReviewRatingButtons onRate={rate} labels={NO_LABELS} />
            )}
          </View>
        </>
      ) : null}
      <StatusBar style="light" />
    </View>
  );
}
