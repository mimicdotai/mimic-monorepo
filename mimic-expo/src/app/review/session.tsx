import { FontAwesome5 } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  Alert,
  Pressable,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ReportCardButton } from "../../components/flashcards/ReportCard";
import { ReviewCardContent } from "../../components/review/ReviewCardContent";
import { ReviewRatingButtons } from "../../components/review/ReviewRatingButtons";
import { ReviewSessionHeader } from "../../components/review/ReviewSessionHeader";
import { SessionCompleteView } from "../../components/review/SessionCompleteView";
import { ApiError } from "../../lib/api/client";
import {
  fetchReviewSession,
  submitFlashcardReview,
  type FlashcardSelectionType,
  type ReviewQueueCard,
  type ReviewRating,
  type ReviewSessionResponse,
  type SubmitReviewResponse,
} from "../../lib/api/flashcards";
import { fetchLanguagePreference } from "../../lib/api/languagePreference";
import {
  fetchFlashcardSettings,
  getCachedFlashcardSettings,
} from "../../lib/api/account";
import { reportSpeechFailure, speakText, stopActiveAudio } from "../../lib/flashcards/audio";
import {
  readyCards,
  formatRatingLabel,
  type LocalReviewCard,
} from "../../lib/flashcards/reviewQueue";

type ReviewPhase = "front" | "back" | "feedback" | "complete";

function normalizeSelectionType(
  raw: string | string[] | undefined,
): FlashcardSelectionType | null {
  const value = Array.isArray(raw) ? raw[0] : raw;

  if (value === "word" || value === "verse") {
    return value;
  }

  return null;
}

/** How long the "Scheduled" note stays up before the next card appears. */
const NEXT_CARD_DELAY_MS = 500;

const FIRST_ANSWERS: ReviewRating[] = ["again", "easy"];
/** Further off than any learning step, so a card answered "Hard" is shown last. */
const END_OF_SESSION_MS = 7 * 24 * 3600 * 1000;

/**
 * What the answer buttons say for this card. A card that has come back says what "Hard" and
 * "Good" do in words: once more at the end of the session, and tomorrow.
 */
function buttonLabels(
  card: ReviewQueueCard,
  rated: Map<string, Partial<Record<ReviewRating, string>>>,
): Partial<Record<ReviewRating, string>> | null {
  const labels = rated.get(card.id) ?? card.srs.next_labels ?? null;
  if (!labels) {
    return labels;
  }
  // "Again" always brings the card back within the session.
  if (card.srs.srs_state !== "learning" && !rated.has(card.id)) {
    return { ...labels, again: "Soon" };
  }
  return {
    ...labels,
    again: "Soon",
    hard: "At the end",
    good: labels.good === "1d" ? "Tomorrow" : labels.good,
  };
}

export default function ReviewSessionScreen() {
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{
    selectionType?: string | string[];
    deckId?: string | string[];
  }>();
  // One of the user's own decks; without it the built-in deck of this type is reviewed.
  const deckId = (Array.isArray(params.deckId) ? params.deckId[0] : params.deckId) || undefined;
  const selectionType = useMemo(
    () => normalizeSelectionType(params.selectionType),
    [params.selectionType],
  );

  const [sessionMeta, setSessionMeta] = useState<ReviewSessionResponse | null>(null);
  const [localQueue, setLocalQueue] = useState<LocalReviewCard[]>([]);
  const [phase, setPhase] = useState<ReviewPhase>("front");
  const [studySettings, setStudySettings] = useState(getCachedFlashcardSettings);
  const [lastReview, setLastReview] = useState<SubmitReviewResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [clock, setClock] = useState(Date.now());

  const hasLoadedRef = useRef(false);
  const againTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const feedbackTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reviewedCardRef = useRef<ReviewQueueCard | null>(null);

  const availableQueue = useMemo(
    () => readyCards(localQueue),
    [localQueue, clock],
  );

  const currentCard = availableQueue[0] ?? null;

  // Speak each new card once when it appears, if the user asked for that.
  const currentCardId = currentCard?.id ?? null;

  // What the learner typed for the card in front of them ("Type the answer" setting).
  const [typedAnswer, setTypedAnswer] = useState("");
  useEffect(() => {
    setTypedAnswer("");
  }, [currentCardId]);
  const typesAnswer = studySettings.type_answer;
  const spokenCardRef = useRef<string | null>(null);
  useEffect(() => {
    if (
      !studySettings.autoplay_pronunciation ||
      // Reversed, hearing the word is the answer.
      studySettings.reverse_cards === true ||
      !currentCard ||
      phase !== "front" ||
      spokenCardRef.current === currentCard.id
    ) {
      return;
    }
    spokenCardRef.current = currentCard.id;
    speakText(currentCard.front_word, currentCard.language).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentCardId, phase, studySettings.autoplay_pronunciation, studySettings.reverse_cards]);

  const ratedLabelsRef = useRef(new Map<string, Partial<Record<ReviewRating, string>>>());

  const clearAgainTimers = useCallback(() => {
    againTimersRef.current.forEach(clearTimeout);
    againTimersRef.current = [];
  }, []);

  const loadSession = useCallback(async () => {
    if (!selectionType) {
      setLoadError("Invalid review deck.");
      setIsLoading(false);
      return null;
    }

    setIsLoading(true);
    setLoadError(null);

    try {
      const languagePreference = await fetchLanguagePreference();
      const [response, loadedSettings] = await Promise.all([
        fetchReviewSession(selectionType, {
          language: languagePreference.language ?? undefined,
          deckId,
        }),
        fetchFlashcardSettings().catch(() => getCachedFlashcardSettings()),
      ]);
      setStudySettings(loadedSettings);

      setSessionMeta(response);
      setLocalQueue(response.queue);
      setPhase(response.queue.length > 0 ? "front" : "complete");
      setLastReview(null);

      return response;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return null;
      }

      setLoadError("Could not start review session.");
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [deckId, selectionType]);

  useEffect(() => {
    if (!selectionType || hasLoadedRef.current) {
      return;
    }

    hasLoadedRef.current = true;
    loadSession();

    return () => {
      stopActiveAudio();
      clearAgainTimers();
      if (feedbackTimerRef.current) {
        clearTimeout(feedbackTimerRef.current);
      }
    };
  }, [clearAgainTimers, loadSession, selectionType]);

  useEffect(() => {
    const hasPendingAgain = localQueue.some(
      (card) => card.availableAt && card.availableAt > Date.now(),
    );

    if (!hasPendingAgain) {
      return;
    }

    const intervalId = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(intervalId);
  }, [localQueue]);

  const tryLoadMoreCards = useCallback(async (): Promise<ReviewQueueCard[]> => {
    if (!selectionType) {
      return [];
    }

    try {
      const languagePreference = await fetchLanguagePreference();
      const response = await fetchReviewSession(selectionType, {
        language: languagePreference.language ?? undefined,
        deckId,
      });

      setSessionMeta((current) =>
        current
          ? {
              ...current,
              due_today: response.due_today,
              reviewed_today: response.reviewed_today,
              remaining_today: response.remaining_today,
              // An older server does not send these three here; the last ones known stay.
              new: response.new ?? current.new,
              learning: response.learning ?? current.learning,
              review: response.review ?? current.review,
            }
          : response,
      );

      return response.queue;
    } catch {
      return [];
    }
  }, [deckId, selectionType]);

  const finishFeedback = useCallback(async () => {
    if (feedbackTimerRef.current) {
      clearTimeout(feedbackTimerRef.current);
      feedbackTimerRef.current = null;
    }

    const reviewedCard = reviewedCardRef.current;

    if (!reviewedCard) {
      setPhase("front");
      return;
    }

    let nextQueue = localQueue.filter((card) => card.id !== reviewedCard.id);

    // A card still being learned comes back in this session once its short wait is over.
    if (lastReview?.srs_state === "learning") {
      const dueAt = Date.parse(lastReview.due_at);
      // "Hard" waits for the end of the session: it is held until nothing else is ready,
      // and several of them keep the order they were answered in.
      const availableAt =
        lastReview.rating === "hard"
          ? Date.now() + END_OF_SESSION_MS
          : Number.isFinite(dueAt)
            ? dueAt
            : Date.now() + 60_000;
      nextQueue = [...nextQueue, { ...reviewedCard, availableAt }];
    }

    let available = readyCards(nextQueue);

    if (available.length === 0) {
      const existingIds = new Set(nextQueue.map((card) => card.id));
      const fetched = await tryLoadMoreCards();
      const additions = fetched.filter((card) => !existingIds.has(card.id));
      nextQueue = [...nextQueue, ...additions];
      available = readyCards(nextQueue);
    }

    reviewedCardRef.current = null;
    setLastReview(null);
    setLocalQueue(nextQueue);
    setPhase(available.length > 0 ? "front" : "complete");
  }, [lastReview, localQueue, tryLoadMoreCards]);

  useEffect(() => {
    if (phase !== "feedback") {
      return;
    }

    feedbackTimerRef.current = setTimeout(() => {
      finishFeedback();
    }, NEXT_CARD_DELAY_MS);

    return () => {
      if (feedbackTimerRef.current) {
        clearTimeout(feedbackTimerRef.current);
      }
    };
  }, [finishFeedback, phase]);

  const updateSessionProgress = useCallback(
    (deckProgress: SubmitReviewResponse["deck_progress"]) => {
      setSessionMeta((current) =>
        current
          ? {
              ...current,
              due_today: deckProgress.due_today,
              reviewed_today: deckProgress.reviewed_today,
              remaining_today: deckProgress.remaining_today,
              new: deckProgress.new,
              learning: deckProgress.learning,
              review: deckProgress.review,
            }
          : current,
      );
    },
    [],
  );

  const handlePlayAudio = useCallback(async () => {
    if (!currentCard) {
      return;
    }

    // Front: the word or line being tested. Back: the example line from the song.
    const text =
      phase === "back"
        ? currentCard.example_lyric || currentCard.front_word
        : currentCard.front_word;

    try {
      await speakText(text, currentCard.language);
    } catch {
      reportSpeechFailure();
    }
  }, [currentCard, phase]);

  const handleRate = useCallback(
    async (rating: ReviewRating) => {
      if (!currentCard || isSubmitting) {
        return;
      }

      setIsSubmitting(true);
      reviewedCardRef.current = currentCard;

      try {
        const response = await submitFlashcardReview(currentCard.id, rating);
        setLastReview(response);
        if (response.next_labels) {
          // A card that comes back in this session shows its new waits, not the old ones.
          ratedLabelsRef.current.set(currentCard.id, response.next_labels);
        }
        updateSessionProgress(response.deck_progress);
        setPhase("feedback");
      } catch (error) {
        reviewedCardRef.current = null;

        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }

        if (error instanceof ApiError && error.status === 404) {
          setLocalQueue((current) =>
            current.filter((card) => card.id !== currentCard.id),
          );
          setPhase("front");
          Alert.alert("Card removed", "This card no longer exists.");
          return;
        }

        Alert.alert("Review failed", "Could not save your rating. Please try again.");
      } finally {
        setIsSubmitting(false);
      }
    },
    [currentCard, isSubmitting, updateSessionProgress],
  );

  const handleDone = useCallback(() => {
    router.replace("/review/daily");
  }, []);

  const pendingAgainCount = localQueue.filter(
    // Not the cards answered "Hard": those wait for the end, not for a minute.
    (card) =>
      card.availableAt &&
      card.availableAt > Date.now() &&
      card.availableAt < Date.now() + 3600 * 1000,
  ).length;

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center justify-between px-4 py-3">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => router.back()}
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>

        {sessionMeta && phase !== "complete" ? (
          <Text className="text-[13px] text-[#888888]">
            {availableQueue.length} in this session
          </Text>
        ) : (
          <View className="w-10" />
        )}
      </View>

      {sessionMeta && phase !== "complete" ? (
        <ReviewSessionHeader
          label={sessionMeta.label}
          reviewedToday={sessionMeta.reviewed_today}
          remainingToday={sessionMeta.remaining_today}
          cardsInSession={availableQueue.length}
          newCount={sessionMeta.new}
          learningCount={sessionMeta.learning}
          reviewCount={sessionMeta.review}
        />
      ) : null}

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
          <Text className="mt-4 text-[16px] text-[#888888]">Loading your review…</Text>
        </View>
      ) : loadError ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">{loadError}</Text>
          <Pressable
            className="border border-white px-6 py-3 active:opacity-80"
            onPress={loadSession}
          >
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : phase === "complete" && sessionMeta ? (
        <SessionCompleteView
          label={sessionMeta.label}
          reviewedToday={sessionMeta.reviewed_today}
          dueToday={sessionMeta.due_today}
          onDone={handleDone}
        />
      ) : currentCard && selectionType ? (
        <>
          {/* Scrolls when a card is longer than the screen, instead of spilling over the buttons. */}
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
              card={currentCard}
              selectionType={selectionType}
              side={phase === "front" ? "front" : "back"}
              onPlayAudio={handlePlayAudio}
              showReadingOnQuestion={studySettings.show_reading_on_question}
              typedAnswer={typesAnswer ? typedAnswer : undefined}
              canPlayAudio
            />

            {phase !== "front" ? (
              <ReportCardButton
                key={currentCard.id}
                className="mt-8"
                source="review"
                card={{
                  flashcardId: currentCard.id,
                  language: currentCard.language,
                  selectionType,
                  frontWord: currentCard.front_word,
                  reading: currentCard.reading,
                  meaning: currentCard.meaning,
                  exampleLyric: currentCard.example_lyric,
                  exampleTranslation: currentCard.example_translation,
                  notes: currentCard.notes,
                  spotifyTrackId: currentCard.source?.spotify_track_id,
                  trackName: currentCard.source?.track_name,
                  artistName: currentCard.source?.artist_name,
                }}
              />
            ) : null}

            {pendingAgainCount > 0 ? (
              <Text className="mt-6 text-center text-[13px] text-[#888888]">
                {pendingAgainCount} card{pendingAgainCount === 1 ? "" : "s"} will return
                in about a minute
              </Text>
            ) : null}
          </ScrollView>

          <View
            className="border-t border-[#222222] pt-4"
            style={{ paddingBottom: Math.max(insets.bottom, 16) }}
          >
            {phase === "front" ? (
              <>
                {typesAnswer ? (
                  <TextInput
                    className="mx-4 mb-3 border border-white px-4 py-3 text-[17px] text-white"
                    value={typedAnswer}
                    onChangeText={setTypedAnswer}
                    placeholder={studySettings.reverse_cards ? "Type the word" : "Type the meaning"}
                    placeholderTextColor="#666666"
                    autoCapitalize="none"
                    autoCorrect={false}
                    returnKeyType="done"
                    onSubmitEditing={() => setPhase("back")}
                    accessibilityLabel="Your answer"
                  />
                ) : null}
                <Pressable
                  className="mx-4 items-center bg-white py-4 active:opacity-90"
                  onPress={() => setPhase("back")}
                >
                  <Text className="text-[16px] font-bold text-black">
                    {typesAnswer && typedAnswer.trim() ? "Check" : "Show answer"}
                  </Text>
                </Pressable>
              </>
            ) : phase === "back" ? (
              <ReviewRatingButtons
                disabled={isSubmitting}
                onRate={handleRate}
                // The first time a card comes up there are two answers: did not know it, or
                // knew it. "Hard" and "Good" join once it has come back.
                only={
                  currentCard &&
                  currentCard.srs.srs_state !== "learning" &&
                  !ratedLabelsRef.current.has(currentCard.id)
                    ? FIRST_ANSWERS
                    : undefined
                }
                labels={currentCard ? buttonLabels(currentCard, ratedLabelsRef.current) : null}
              />
            ) : (
              <Pressable
                className="mx-4 items-center border border-[#1DB954] py-4 active:opacity-80"
                onPress={finishFeedback}
              >
                <Text className="text-[16px] font-bold text-[#1DB954]">
                  Scheduled · {formatRatingLabel(lastReview?.rating ?? "good")}
                  {lastReview?.scheduled_label
                    ? ` (${lastReview.scheduled_label})`
                    : ""}
                </Text>
                <Text className="mt-1 text-[12px] text-[#888888]">Next card…</Text>
              </Pressable>
            )}
          </View>
        </>
      ) : (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="text-center text-[18px] font-bold text-white">
            Nothing due right now
          </Text>
          <Text className="mt-2 text-center text-[16px] leading-7 text-[#888888]">
            Check back later or return to daily review.
          </Text>
          <Pressable
            className="mt-6 border border-white px-6 py-3 active:opacity-80"
            onPress={handleDone}
          >
            <Text className="text-[16px] font-bold text-white">Back to daily review</Text>
          </Pressable>
        </View>
      )}

      <StatusBar style="light" />
    </View>
  );
}
