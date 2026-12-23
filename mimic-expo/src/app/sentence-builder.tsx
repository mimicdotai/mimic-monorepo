import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "../components/settings/ScreenHeader";
import { ApiError } from "../lib/api/client";
import {
  fetchPracticeSentences,
  type PracticeSentence,
  type PracticeSentences,
} from "../lib/api/practice";
import { reportSpeechFailure, speakText } from "../lib/flashcards/audio";
import { isRightOrder, shuffledTiles, type Tile } from "../lib/games/sentenceBuilder";

type Phase = "loading" | "failed" | "empty" | "playing" | "done";

const EMPTY_TEXT: Record<NonNullable<PracticeSentences["reason"]>, string> = {
  no_language: "Pick a language to study first.",
  few_words: "Save at least three words from your songs, and sentences are made from them here.",
  unavailable: "Sentences could not be made right now. Try again in a moment.",
};

function TileButton({
  tile,
  onPress,
  tone = "plain",
}: {
  tile: Tile;
  onPress?: () => void;
  tone?: "plain" | "right" | "wrong";
}) {
  const border =
    tone === "right" ? "border-[#1DB954]" : tone === "wrong" ? "border-[#ff5a5a]" : "border-white";
  return (
    <Pressable
      className={`mb-2 mr-2 border px-4 py-3 active:opacity-70 ${border}`}
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole="button"
      accessibilityLabel={tile.text}
    >
      <Text className="text-[18px] font-bold text-white">{tile.text}</Text>
    </Pressable>
  );
}

/** Sentences made from the saved words, each put back in order from its mixed-up pieces. */
export default function SentenceBuilderScreen() {
  const insets = useSafeAreaInsets();
  const [phase, setPhase] = useState<Phase>("loading");
  const [emptyText, setEmptyText] = useState("");
  const [language, setLanguage] = useState<string | null>(null);
  const [sentences, setSentences] = useState<PracticeSentence[]>([]);
  const [index, setIndex] = useState(0);
  const [bank, setBank] = useState<Tile[]>([]);
  const [chosen, setChosen] = useState<Tile[]>([]);
  const [checked, setChecked] = useState<"right" | "wrong" | null>(null);
  const [rightFirstTry, setRightFirstTry] = useState(0);
  const [missedThis, setMissedThis] = useState(false);

  const start = useCallback((sentence: PracticeSentence) => {
    setBank(shuffledTiles(sentence.pieces));
    setChosen([]);
    setChecked(null);
    setMissedThis(false);
  }, []);

  const load = useCallback(() => {
    setPhase("loading");
    fetchPracticeSentences()
      .then((data) => {
        if (data.sentences.length === 0) {
          setEmptyText(EMPTY_TEXT[data.reason ?? "unavailable"]);
          setPhase("empty");
          return;
        }
        setLanguage(data.language);
        setSentences(data.sentences);
        setIndex(0);
        setRightFirstTry(0);
        start(data.sentences[0]);
        setPhase("playing");
      })
      .catch((error) => {
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }
        setPhase("failed");
      });
  }, [start]);

  useEffect(() => {
    load();
  }, [load]);

  const sentence = sentences[index];

  const choose = (tile: Tile) => {
    setBank((current) => current.filter((item) => item.id !== tile.id));
    setChosen((current) => [...current, tile]);
    setChecked(null);
  };

  const putBack = (tile: Tile) => {
    setChosen((current) => current.filter((item) => item.id !== tile.id));
    setBank((current) => [...current, tile]);
    setChecked(null);
  };

  const check = () => {
    if (!sentence) {
      return;
    }
    if (isRightOrder(chosen, sentence.pieces)) {
      setChecked("right");
      if (!missedThis) {
        setRightFirstTry((count) => count + 1);
      }
    } else {
      setChecked("wrong");
      setMissedThis(true);
    }
  };

  const showAnswer = () => {
    if (!sentence) {
      return;
    }
    setChosen(sentence.pieces.map((text, id) => ({ id, text })));
    setBank([]);
    setChecked("right");
  };

  const next = () => {
    if (index + 1 >= sentences.length) {
      setPhase("done");
      return;
    }
    setIndex(index + 1);
    start(sentences[index + 1]);
  };

  const say = () => {
    if (sentence) {
      speakText(sentence.text, language).catch(reportSpeechFailure);
    }
  };

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Sentence builder" />
      {phase === "loading" ? (
        <View className="flex-1 items-center justify-center px-6">
          <ActivityIndicator color="#ffffff" size="large" />
          <Text className="mt-4 text-center text-[15px] text-[#888888]">
            Making sentences from your words…
          </Text>
        </View>
      ) : phase === "failed" || phase === "empty" ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="text-center text-[16px] leading-6 text-[#888888]">
            {phase === "failed" ? "Could not load sentences. Check your connection." : emptyText}
          </Text>
          <Pressable className="mt-5 border border-white px-6 py-3 active:opacity-80" onPress={load}>
            <Text className="text-[16px] font-bold text-white">Try again</Text>
          </Pressable>
        </View>
      ) : phase === "done" ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="text-[44px] font-bold text-white">
            {rightFirstTry}/{sentences.length}
          </Text>
          <Text className="mt-2 text-center text-[16px] text-[#888888]">right on the first try</Text>
          <Pressable className="mt-8 w-full items-center bg-white py-4 active:opacity-80" onPress={load}>
            <Text className="text-[17px] font-bold text-black">New sentences</Text>
          </Pressable>
          <Pressable
            className="mt-3 w-full items-center border border-white py-4 active:opacity-80"
            onPress={() => router.back()}
          >
            <Text className="text-[17px] font-bold text-white">Done</Text>
          </Pressable>
        </View>
      ) : sentence ? (
        <>
          <ScrollView
            className="flex-1 px-4"
            contentContainerStyle={{ paddingBottom: 24 }}
            showsVerticalScrollIndicator={false}
          >
            <Text className="mt-2 text-[13px] text-[#888888]">
              Sentence {index + 1} of {sentences.length}
            </Text>
            <Text className="mt-4 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
              Build this sentence
            </Text>
            <Text className="mt-2 text-[22px] font-bold leading-8 text-white">
              {sentence.translation}
            </Text>
            {sentence.words.length > 0 ? (
              <Text className="mt-3 text-[14px] leading-5 text-[#888888]">
                {"From your words: "}
                {sentence.words.map((saved) => `${saved.word} (${saved.meaning})`).join(", ")}
              </Text>
            ) : null}

            <View
              className={`mt-6 min-h-[120px] flex-row flex-wrap content-start border p-3 ${
                checked === "right"
                  ? "border-[#1DB954]"
                  : checked === "wrong"
                    ? "border-[#ff5a5a]"
                    : "border-[#333333]"
              }`}
            >
              {chosen.length === 0 ? (
                <Text className="text-[15px] text-[#555555]">Tap the words below in order.</Text>
              ) : (
                chosen.map((tile) => (
                  <TileButton
                    key={tile.id}
                    tile={tile}
                    tone={checked ?? "plain"}
                    onPress={checked === "right" ? undefined : () => putBack(tile)}
                  />
                ))
              )}
            </View>

            {checked === "right" ? (
              <View className="mt-4">
                <Text className="text-[15px] font-bold text-[#1DB954]">
                  {missedThis ? "This is the sentence" : "Correct"}
                </Text>
                <Text className="mt-2 text-[20px] leading-7 text-white">{sentence.text}</Text>
                {sentence.romanization ? (
                  <Text className="mt-1 text-[14px] italic text-[#aaaaaa]">{sentence.romanization}</Text>
                ) : null}
                <Pressable
                  className="mt-4 flex-row items-center self-start border border-[#1DB954] px-5 py-3 active:opacity-80"
                  onPress={say}
                  accessibilityRole="button"
                  accessibilityLabel="Hear the sentence"
                >
                  <FontAwesome5 name="volume-up" size={14} color="#1DB954" />
                  <Text className="ml-2 text-[15px] font-bold text-[#1DB954]">Say it</Text>
                </Pressable>
              </View>
            ) : (
              <>
                {checked === "wrong" ? (
                  <Text className="mt-4 text-[15px] font-bold text-[#ff5a5a]">
                    Not quite. Tap a word to take it back, then try again.
                  </Text>
                ) : null}
                <View className="mt-6 flex-row flex-wrap">
                  {bank.map((tile) => (
                    <TileButton key={tile.id} tile={tile} onPress={() => choose(tile)} />
                  ))}
                </View>
              </>
            )}
          </ScrollView>

          <View className="border-t border-[#222222] px-4 pt-3" style={{ paddingBottom: insets.bottom + 12 }}>
            {checked === "right" ? (
              <Pressable className="items-center bg-white py-4 active:opacity-80" onPress={next}>
                <Text className="text-[17px] font-bold text-black">
                  {index + 1 >= sentences.length ? "Finish" : "Next sentence"}
                </Text>
              </Pressable>
            ) : (
              <View className="flex-row">
                {missedThis ? (
                  <Pressable
                    className="mr-3 items-center border border-white px-5 py-4 active:opacity-80"
                    onPress={showAnswer}
                  >
                    <Text className="text-[16px] font-bold text-white">Show answer</Text>
                  </Pressable>
                ) : null}
                <Pressable
                  className={`flex-1 items-center py-4 active:opacity-80 ${
                    bank.length === 0 ? "bg-white" : "bg-[#333333]"
                  }`}
                  onPress={check}
                  disabled={bank.length > 0}
                >
                  <Text
                    className={`text-[17px] font-bold ${bank.length === 0 ? "text-black" : "text-[#888888]"}`}
                  >
                    Check
                  </Text>
                </Pressable>
              </View>
            )}
          </View>
        </>
      ) : null}
      <StatusBar style="light" />
    </View>
  );
}
