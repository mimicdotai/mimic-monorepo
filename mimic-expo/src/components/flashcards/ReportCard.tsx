import { FontAwesome5 } from "@expo/vector-icons";
import { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  Text,
  TextInput,
  View,
} from "react-native";

import { ApiError } from "../../lib/api/client";
import {
  reportCard,
  type CardProblem,
  type FlashcardSelectionType,
  type ReportCardRequest,
} from "../../lib/api/flashcards";

/** A card as it is shown, wherever it is shown: in a review, in a list, or while it is made. */
export type ReportableCard = {
  /** Left out for a card that is not saved yet. */
  flashcardId?: string | null;
  language?: string | null;
  selectionType: FlashcardSelectionType;
  frontWord: string;
  reading?: string | null;
  meaning: string;
  exampleLyric: string;
  exampleTranslation: string;
  notes?: string | null;
  spotifyTrackId?: string | null;
  trackName?: string | null;
  artistName?: string | null;
  /** The meaning the learner typed over the card's own, on the edit screen. */
  correctedMeaning?: string | null;
};

const MAX_LENGTH = 500;
const CLOSE_AFTER_MS = 1400;

/** The parts of a card that can be wrong; only the ones this card has are offered. */
function problemsFor(card: ReportableCard): { key: CardProblem; label: string }[] {
  const isWord = card.selectionType === "word";
  return [
    { key: "meaning" as const, label: isWord ? "Meaning" : "Translation", show: true },
    { key: "reading" as const, label: "Reading", show: Boolean(card.reading?.trim()) },
    {
      key: "translation" as const,
      label: "Line translation",
      show: isWord && Boolean(card.exampleTranslation.trim()),
    },
    { key: "note" as const, label: "Note", show: Boolean(card.notes?.trim()) },
    { key: "word" as const, label: "The word itself", show: isWord },
    { key: "other" as const, label: "Something else", show: true },
  ].filter((item) => item.show);
}

type ReportCardFormProps = {
  card: ReportableCard;
  source: ReportCardRequest["source"];
  onClose: () => void;
};

/** What is wrong with the card: ticks and a note, sent to us. The card is not changed. */
export function ReportCardForm({ card, source, onClose }: ReportCardFormProps) {
  const [ticked, setTicked] = useState<CardProblem[]>([]);
  const [comment, setComment] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);
  const closing = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (closing.current) {
        clearTimeout(closing.current);
      }
    },
    [],
  );

  const canSend = state === "idle" && (ticked.length > 0 || comment.trim().length > 0);

  const toggle = (key: CardProblem) => {
    setTicked((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key],
    );
  };

  const send = async () => {
    if (!canSend) {
      return;
    }
    setState("sending");
    setError(null);
    try {
      await reportCard({
        flashcard_id: card.flashcardId ?? null,
        language: card.language ?? null,
        selection_type: card.selectionType,
        front_word: card.frontWord,
        reading: card.reading?.trim() || null,
        meaning: card.meaning,
        example_lyric: card.exampleLyric,
        example_translation: card.exampleTranslation,
        notes: card.notes?.trim() || null,
        spotify_track_id: card.spotifyTrackId ?? null,
        track_name: card.trackName ?? null,
        artist_name: card.artistName ?? null,
        // A note with nothing ticked is still a report.
        problems: ticked.length > 0 ? ticked : ["other"],
        comment: comment.trim(),
        corrected_meaning: card.correctedMeaning?.trim() || null,
        source,
      });
      setState("sent");
      closing.current = setTimeout(onClose, CLOSE_AFTER_MS);
    } catch (failure) {
      setState("idle");
      setError(
        failure instanceof ApiError && failure.status === 429
          ? "That is a lot of reports for one day. Thank you. Try again tomorrow."
          : "Could not send it. Check your connection and try again.",
      );
    }
  };

  if (state === "sent") {
    return (
      <View className="items-center py-6" accessibilityLiveRegion="polite">
        <FontAwesome5 name="check" size={22} color="#1DB954" />
        <Text className="mt-3 text-[18px] font-bold text-white">Thank you</Text>
        <Text className="mt-1 text-center text-[14px] leading-5 text-[#888888]">
          Sent. We use it to fix this for everyone.
        </Text>
      </View>
    );
  }

  return (
    <View>
      <Text className="text-[18px] font-bold text-white">
        {source === "dictionary" ? "What is wrong with this word?" : "What is wrong with this card?"}
      </Text>
      <Text className="mt-1 text-[14px] leading-5 text-[#888888]" numberOfLines={2}>
        {card.frontWord}
        {card.meaning.trim() ? ` · ${card.meaning.trim()}` : ""}
      </Text>

      <View className="mt-4 flex-row flex-wrap">
        {problemsFor(card).map((item) => {
          const active = ticked.includes(item.key);
          return (
            <Pressable
              key={item.key}
              className={`mb-2 mr-2 border px-3 py-2 active:opacity-70 ${
                active ? "border-white bg-white" : "border-[#555555] bg-black"
              }`}
              onPress={() => toggle(item.key)}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: active }}
            >
              <Text className={`text-[14px] font-bold ${active ? "text-black" : "text-white"}`}>
                {item.label}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <TextInput
        className="mt-2 min-h-[84px] border border-[#333333] px-3 py-3 text-[16px] text-white"
        multiline
        maxLength={MAX_LENGTH}
        placeholder="What should it say? (optional)"
        placeholderTextColor="#666666"
        textAlignVertical="top"
        value={comment}
        onChangeText={setComment}
      />

      {error ? <Text className="mt-2 text-[13px] leading-5 text-[#ef4444]">{error}</Text> : null}

      <Text className="mt-3 text-[13px] leading-5 text-[#888888]">
        {source === "dictionary"
          ? "This tells us what to fix."
          : "Your card stays as it is. This tells us what to fix."}
      </Text>

      <View className="mt-4 flex-row">
        <Pressable
          className="mr-3 flex-1 items-center border border-[#333333] py-3 active:opacity-80"
          onPress={onClose}
          accessibilityRole="button"
        >
          <Text className="text-[15px] font-bold text-white">Cancel</Text>
        </Pressable>
        <Pressable
          className="flex-1 items-center bg-white py-3 active:opacity-90 disabled:opacity-50"
          disabled={!canSend}
          onPress={send}
          accessibilityRole="button"
        >
          {state === "sending" ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <Text className="text-[15px] font-bold text-black">Send</Text>
          )}
        </Pressable>
      </View>
    </View>
  );
}

/** The small "This is wrong" link under a card. */
export function ReportCardLink({ onPress, className }: { onPress: () => void; className?: string }) {
  return (
    <Pressable
      className={`flex-row items-center justify-center py-2 active:opacity-70 ${className ?? ""}`}
      onPress={onPress}
      hitSlop={8}
      accessibilityRole="button"
      accessibilityLabel="This is wrong. Tell us what is wrong with this card."
    >
      <FontAwesome5 name="flag" size={11} color="#888888" />
      <Text className="ml-2 text-[13px] font-bold text-[#888888]">This is wrong</Text>
    </Pressable>
  );
}

type ReportCardButtonProps = {
  card: ReportableCard;
  source: ReportCardRequest["source"];
  className?: string;
};

/** The link with its own sheet, for a card shown on a screen (not inside another sheet). */
export function ReportCardButton({ card, source, className }: ReportCardButtonProps) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);

  return (
    <>
      <ReportCardLink className={className} onPress={() => setOpen(true)} />
      <Modal visible={open} transparent animationType="fade" onRequestClose={close}>
        <KeyboardAvoidingView
          className="flex-1 justify-center bg-black/80 px-6"
          behavior={Platform.OS === "ios" ? "padding" : undefined}
        >
          <View className="border border-[#333333] bg-black p-4">
            {/* A fresh form each time it opens: the last report's ticks do not linger. */}
            {open ? <ReportCardForm card={card} source={source} onClose={close} /> : null}
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </>
  );
}
