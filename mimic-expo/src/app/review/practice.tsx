import { FontAwesome5 } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState, useMemo, useRef } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ReviewCardContent } from "../../components/review/ReviewCardContent";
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
/** What each answer does in practice, where a lesson shows when the card is due. */
const PRACTICE_LABELS = {
  again: "Soon",
  hard: "At the end",
  good: "Done",
  easy: "Done",
};

/** The phone's own calendar day, as the server counts days for this user. */
function localDate(moment: Date): string {
  return `${moment.getFullYear()}-${String(moment.getMonth() + 1).padStart(2, "0")}-${String(moment.getDate()).padStart(2, "0")}`;
}

function dayName(date: string): string {
  const day = new Date(`${date}T12:00:00Z`);
  const today = localDate(new Date());
  const yesterday = localDate(new Date(Date.now() - 24 * 3600 * 1000));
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

const WEEKDAYS = ["M", "T", "W", "T", "F", "S", "S"];
const iso = (year: number, month: number, day: number) =>
  `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;

/** The lesson as a row of blocks, one a card, coloured by its first answer. */
function AnswerStrip({
  answers,
  total,
  current,
  height,
}: {
  answers: ReviewRating[];
  total: number;
  current: boolean;
  height: number;
}) {
  const colors = Object.fromEntries(
    GRADES.map((item) => [item.rating, item.color]),
  );
  return (
    <View className="flex-row" style={{ gap: total > 60 ? 1 : 2 }}>
      {Array.from({ length: total }, (_, at) => (
        <View
          key={at}
          style={{
            flex: 1,
            height,
            backgroundColor:
              at < answers.length
                ? colors[answers[at]]
                : at === answers.length && current
                  ? "#ffffff"
                  : "#262626",
          }}
        />
      ))}
    </View>
  );
}

/** A month at a time; the days studied are lit and can be tapped. */
function PracticeCalendar({
  days,
  starting,
  onPick,
}: {
  days: { date: string; cards: number }[];
  starting: string | null;
  onPick: (date: string) => void;
}) {
  const counts = useMemo(
    () => new Map(days.map((day) => [day.date, day.cards])),
    [days],
  );
  const today = localDate(new Date());
  // Opens on the month last studied in.
  const latest = days[0]?.date ?? today;
  const [month, setMonth] = useState({
    year: Number(latest.slice(0, 4)),
    month: Number(latest.slice(5, 7)) - 1,
  });
  const first = iso(month.year, month.month, 1);
  const oldest = days[days.length - 1]?.date ?? today;
  const canGoBack = first > oldest;
  const canGoOn = first.slice(0, 7) < today.slice(0, 7);
  const move = (by: number) => {
    const next = new Date(Date.UTC(month.year, month.month + by, 1));
    setMonth({ year: next.getUTCFullYear(), month: next.getUTCMonth() });
  };
  // Monday first. Empty cells before the 1st, then the days.
  const lead =
    (new Date(Date.UTC(month.year, month.month, 1)).getUTCDay() + 6) % 7;
  const length = new Date(
    Date.UTC(month.year, month.month + 1, 0),
  ).getUTCDate();
  const cells: (number | null)[] = [
    ...Array.from({ length: lead }, () => null),
    ...Array.from({ length }, (_, at) => at + 1),
  ];
  while (cells.length % 7 !== 0) {
    cells.push(null);
  }
  const name = new Date(
    Date.UTC(month.year, month.month, 15),
  ).toLocaleDateString(undefined, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

  return (
    <View className="border border-white p-3">
      <View className="mb-3 flex-row items-center justify-between">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => move(-1)}
          disabled={!canGoBack}
          accessibilityRole="button"
          accessibilityLabel="Earlier month"
        >
          <FontAwesome5
            name="chevron-left"
            size={14}
            color={canGoBack ? "#ffffff" : "#333333"}
          />
        </Pressable>
        <Text className="text-[16px] font-bold text-white">{name}</Text>
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => move(1)}
          disabled={!canGoOn}
          accessibilityRole="button"
          accessibilityLabel="Later month"
        >
          <FontAwesome5
            name="chevron-right"
            size={14}
            color={canGoOn ? "#ffffff" : "#333333"}
          />
        </Pressable>
      </View>
      <View className="flex-row">
        {WEEKDAYS.map((letter, at) => (
          <Text
            key={at}
            className="flex-1 text-center text-[11px] font-bold text-[#666666]"
          >
            {letter}
          </Text>
        ))}
      </View>
      {Array.from({ length: cells.length / 7 }, (_, week) => (
        <View key={week} className="mt-1 flex-row">
          {cells.slice(week * 7, week * 7 + 7).map((day, at) => {
            const date = day ? iso(month.year, month.month, day) : "";
            const cards = counts.get(date);
            if (!day || !cards) {
              return (
                <View
                  key={at}
                  className="h-12 flex-1 items-center justify-center"
                >
                  <Text className="text-[15px] text-[#444444]">
                    {day ?? ""}
                  </Text>
                </View>
              );
            }
            return (
              <Pressable
                key={at}
                className="mx-0.5 h-12 flex-1 items-center justify-center bg-[#1DB954] active:opacity-70"
                style={
                  date === today
                    ? { borderWidth: 2, borderColor: "#ffffff" }
                    : undefined
                }
                onPress={() => onPick(date)}
                disabled={starting !== null}
                accessibilityRole="button"
                accessibilityLabel={`${dayName(date)}, ${cards} ${cards === 1 ? "card" : "cards"}`}
              >
                {starting === date ? (
                  <ActivityIndicator color="#000000" size="small" />
                ) : (
                  <>
                    <Text className="text-[15px] font-bold text-black">
                      {day}
                    </Text>
                    <Text className="text-[10px] font-bold text-black">
                      {cards}
                    </Text>
                  </>
                )}
              </Pressable>
            );
          })}
        </View>
      ))}
      <Text className="mt-3 text-[12px] leading-5 text-[#888888]">
        Green days are days you studied; the small number is how many cards. Tap
        one to practise that day.
      </Text>
    </View>
  );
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
  // Opened from a deck: a tab for that deck, and one for every deck mixed together.
  const [mix, setMix] = useState(false);
  const deck = useMemo<PracticeDeck>(
    () =>
      mix
        ? {}
        : {
            selectionType:
              params.selectionType === "verse"
                ? "verse"
                : params.selectionType === "word"
                  ? "word"
                  : undefined,
            deckId: params.deckId || undefined,
          },
    [mix, params.selectionType, params.deckId],
  );
  const [choices, setChoices] = useState<PracticeDays | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [title, setTitle] = useState("");
  const [cards, setCards] = useState<ReviewQueueCard[] | null>(null);
  const [isStarting, setIsStarting] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [side, setSide] = useState<"front" | "back">("front");
  const [answers, setAnswers] = useState<ReviewRating[]>([]);
  // The cards of the lesson, each counted once however often it comes back.
  const [total, setTotal] = useState(0);
  const [finished, setFinished] = useState(0);
  const firstAnswered = useRef(new Set<string>());
  // The cards answered "Again" the first time: listed with the grade, to practise once more.
  const [missed, setMissed] = useState<ReviewQueueCard[]>([]);
  // Every answer given, repeats included: the counts shown beside the bar and the grade.
  const [tally, setTally] = useState({ again: 0, hard: 0, good: 0, easy: 0 });
  const [showReading, setShowReading] = useState(true);

  const signedOut = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      router.replace("/login");
      return true;
    }
    return false;
  };

  useEffect(() => {
    let current = true;
    setChoices(null);
    fetchPracticeDays(deck)
      .then((data) => {
        if (current) {
          setChoices(data);
        }
      })
      .catch((error) => {
        if (!signedOut(error)) {
          setLoadError(true);
        }
      });
    fetchFlashcardSettings()
      .then((settings) => setShowReading(settings.show_reading_on_question))
      .catch(() => {});
    return () => {
      current = false;
      void stopActiveAudio();
    };
  }, [deck]);

  const begin = (lesson: ReviewQueueCard[]) => {
    setCards(lesson);
    setTotal(lesson.length);
    setFinished(0);
    firstAnswered.current = new Set();
    setMissed([]);
    setIndex(0);
    setSide("front");
    setAnswers([]);
    setTally({ again: 0, hard: 0, good: 0, easy: 0 });
  };

  const start = useCallback(
    (day: string | null, name: string) => {
      setIsStarting(day ?? "all");
      fetchPracticeCards(day, deck)
        .then((data) => {
          setTitle(name);
          begin(data.cards);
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

  // As in a lesson: "Again" brings the card back a few cards on, "Hard" once more at the end,
  // "Good" and "Easy" finish it. The grade counts each card's first answer only.
  const rate = (rating: ReviewRating) => {
    if (!card || !cards) {
      return;
    }
    void stopActiveAudio();
    setTally((current) => ({ ...current, [rating]: current[rating] + 1 }));
    if (!firstAnswered.current.has(card.id)) {
      firstAnswered.current.add(card.id);
      setAnswers((current) => [...current, rating]);
      if (rating === "again") {
        setMissed((current) => [...current, card]);
      }
    }
    if (rating === "again" || rating === "hard") {
      const next = [...cards];
      const at =
        rating === "again" ? Math.min(index + 4, next.length) : next.length;
      next.splice(at, 0, card);
      setCards(next);
    } else {
      setFinished((current) => current + 1);
    }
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
  const count = (rating: ReviewRating) => tally[rating];

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Practice" />
      {cards !== null ? (
        <View className="mb-2 items-center">
          <Text
            className="bg-[#1DB954] px-2 py-1 text-[11px] font-black text-black"
            style={{ letterSpacing: 2 }}
          >
            {isDone ? "YOUR GRADE" : "NOTHING IS SAVED"}
          </Text>
        </View>
      ) : null}
      {cards === null ? (
        <ScrollView
          className="flex-1 px-4"
          contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
          showsVerticalScrollIndicator={false}
        >
          {params.label ? (
            <View className="mb-4 mt-2 flex-row border border-white">
              {[
                { isMix: false, name: params.label },
                { isMix: true, name: "Mix" },
              ].map((tab) => (
                <Pressable
                  key={tab.name}
                  className={`flex-1 items-center px-2 py-3 ${mix === tab.isMix ? "bg-white" : ""}`}
                  onPress={() => setMix(tab.isMix)}
                  disabled={isStarting !== null}
                  accessibilityRole="tab"
                  accessibilityState={{ selected: mix === tab.isMix }}
                >
                  <Text
                    className={`text-[15px] font-bold ${mix === tab.isMix ? "text-black" : "text-white"}`}
                    numberOfLines={1}
                  >
                    {tab.name}
                  </Text>
                </Pressable>
              ))}
            </View>
          ) : null}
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
              Nothing to practise here yet. Study some cards in Daily review
              first, and they will show up here.
            </Text>
          ) : (
            <>
              <Pressable
                className="mb-6 flex-row items-center bg-white px-4 py-4 active:opacity-80"
                onPress={() =>
                  start(
                    null,
                    params.label && !mix
                      ? `All of ${params.label}`
                      : "All my cards",
                  )
                }
                disabled={isStarting !== null}
                accessibilityRole="button"
              >
                <View className="flex-1 pr-3">
                  <Text className="text-[17px] font-bold text-black">
                    {params.label && !mix
                      ? "All cards in this deck"
                      : "All my cards"}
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
              <PracticeCalendar
                days={choices.days}
                starting={isStarting}
                onPick={(date) => start(date, dayName(date))}
              />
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
              <Text
                className="text-[11px] font-bold uppercase text-[#9a9a9a]"
                style={{ letterSpacing: 2 }}
                numberOfLines={1}
              >
                {title} · {answers.length}{" "}
                {answers.length === 1 ? "card" : "cards"}
              </Text>
              <View
                className="mt-3 flex-row items-end justify-between px-4 pb-4 pt-4"
                style={{ backgroundColor: grade.color }}
              >
                <View>
                  <Text
                    className="text-[12px] font-black text-black"
                    style={{ letterSpacing: 2 }}
                  >
                    THIS LESSON WAS
                  </Text>
                  <Text className="text-[56px] font-black leading-[60px] text-black">
                    {grade.label}
                  </Text>
                </View>
                <Text className="text-[32px] font-black text-black">
                  {percent}%
                </Text>
              </View>
              <View className="mt-4">
                <AnswerStrip
                  answers={answers}
                  total={answers.length}
                  current={false}
                  height={14}
                />
              </View>
              <View className="mt-4 flex-row gap-2">
                {[...GRADES].reverse().map((item) => (
                  <View
                    key={item.rating}
                    className="flex-1 items-center border border-[#2c2c2c] py-2.5"
                    style={{ borderTopWidth: 3, borderTopColor: item.color }}
                  >
                    <Text className="text-[24px] font-black text-white">
                      {count(item.rating)}
                    </Text>
                    <Text className="text-[12px] text-[#9a9a9a]">
                      {item.label}
                    </Text>
                  </View>
                ))}
              </View>
              <Text className="mt-4 text-[15px] leading-6 text-[#cccccc]">
                {grade.note}
              </Text>
              {missed.length > 0 ? (
                <View className="mt-5">
                  <Text
                    className="mb-1 text-[11px] font-bold text-[#ff6b6b]"
                    style={{ letterSpacing: 2 }}
                  >
                    WORTH ANOTHER LOOK
                  </Text>
                  {missed.slice(0, 8).map((item) => (
                    <View
                      key={item.id}
                      className="flex-row items-center justify-between border-b border-[#1f1f1f] py-2.5"
                    >
                      <Text
                        className="mr-3 text-[17px] font-bold text-white"
                        numberOfLines={1}
                      >
                        {item.front_word}
                      </Text>
                      <Text
                        className="flex-1 text-right text-[14px] text-[#d0d0d0]"
                        numberOfLines={1}
                      >
                        {item.meaning}
                      </Text>
                    </View>
                  ))}
                  {missed.length > 8 ? (
                    <Text className="mt-2 text-[12px] text-[#9a9a9a]">
                      and {missed.length - 8} more
                    </Text>
                  ) : null}
                </View>
              ) : null}
              <Text className="mt-5 text-[12px] leading-5 text-[#9a9a9a]">
                Practice only. Your cards, daily limits and streak are
                unchanged.
              </Text>
              {missed.length > 0 ? (
                <Pressable
                  className="mt-6 items-center border border-white py-4 active:opacity-80"
                  onPress={() => begin(missed)}
                  accessibilityRole="button"
                >
                  <Text className="text-[16px] font-bold text-white">
                    Practise the {missed.length} again
                  </Text>
                </Pressable>
              ) : null}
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
          <View className="px-4 pb-3">
            <View className="mb-3 flex-row items-end justify-between">
              <Text
                className="flex-1 pr-3 text-[18px] font-bold text-white"
                numberOfLines={1}
              >
                {title}
              </Text>
              <Text className="text-[14px] text-[#9a9a9a]">
                <Text className="text-[18px] font-bold text-white">
                  {Math.min(finished + 1, total)}
                </Text>{" "}
                / {total}
              </Text>
            </View>
            <AnswerStrip
              answers={answers}
              total={total}
              current={!firstAnswered.current.has(card.id)}
              height={10}
            />
            <View className="mt-3 flex-row">
              {[...GRADES].reverse().map((item) => (
                <View key={item.rating} className="mr-4 flex-row items-center">
                  <View
                    className="mr-1.5 h-2 w-2"
                    style={{ backgroundColor: item.color }}
                  />
                  <Text className="text-[12px] text-[#9a9a9a]">
                    {item.label}{" "}
                    <Text className="font-bold text-white">
                      {count(item.rating)}
                    </Text>
                  </Text>
                </View>
              ))}
            </View>
          </View>
          <ScrollView
            className="flex-1"
            contentContainerStyle={{
              flexGrow: 1,
              justifyContent: "center",
              paddingHorizontal: 16,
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
            className="border-t border-[#222222] pt-4"
            style={{ paddingBottom: Math.max(insets.bottom, 16) }}
          >
            {side === "front" ? (
              <Pressable
                className="mx-4 items-center bg-white py-4 active:opacity-90"
                onPress={() => setSide("back")}
                accessibilityRole="button"
              >
                <Text className="text-[16px] font-bold text-black">
                  Show answer
                </Text>
              </Pressable>
            ) : (
              <View className="flex-row gap-2 px-4">
                {[...GRADES]
                  .reverse()
                  // Two answers the first time a card comes up; all four once it is back.
                  .filter(
                    (item) =>
                      firstAnswered.current.has(card.id) ||
                      item.rating === "again" ||
                      item.rating === "easy",
                  )
                  .map((item) => (
                    <Pressable
                      key={item.rating}
                      className="flex-1 items-center py-3.5 active:opacity-80"
                      style={{ backgroundColor: item.color }}
                      onPress={() => rate(item.rating)}
                      accessibilityRole="button"
                      accessibilityLabel={`${item.label}: ${PRACTICE_LABELS[item.rating]}`}
                    >
                      <Text className="text-[11px] font-bold text-black">
                        {PRACTICE_LABELS[item.rating]}
                      </Text>
                      <Text className="mt-1 text-[16px] font-black text-black">
                        {item.label}
                      </Text>
                    </Pressable>
                  ))}
              </View>
            )}
          </View>
        </>
      ) : null}
      <StatusBar style="light" />
    </View>
  );
}
