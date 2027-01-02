import { FontAwesome5 } from "@expo/vector-icons";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Alert, Pressable, ScrollView, Switch, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, SectionLabel } from "../../components/settings/ScreenHeader";
import {
  DEFAULT_FLASHCARD_SETTINGS,
  fetchFlashcardSettings,
  updateFlashcardSettings,
  type FlashcardSettings,
} from "../../lib/api/account";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import { fetchUserDecks, resetDeckProgress, type UserDeck } from "../../lib/api/flashcards";
import { DailyReminderSetting } from "../../components/settings/DailyReminderSetting";

function Stepper({
  value,
  step,
  min,
  max,
  onChange,
}: {
  value: number;
  step: number;
  min: number;
  max: number;
  onChange: (next: number) => void;
}) {
  const button = "h-11 w-11 items-center justify-center active:opacity-60";
  return (
    <View className="flex-row items-center border border-white">
      <Pressable
        className={button}
        onPress={() => onChange(Math.max(min, value - step))}
        accessibilityRole="button"
        accessibilityLabel="Decrease"
      >
        <FontAwesome5 name="minus" size={13} color="#ffffff" />
      </Pressable>
      <View className="h-11 w-16 items-center justify-center border-x border-white">
        <Text className="text-[18px] font-bold text-white">{value}</Text>
      </View>
      <Pressable
        className={button}
        onPress={() => onChange(Math.min(max, value + step))}
        accessibilityRole="button"
        accessibilityLabel="Increase"
      >
        <FontAwesome5 name="plus" size={13} color="#ffffff" />
      </Pressable>
    </View>
  );
}

function ToggleRow({
  title,
  hint,
  value,
  onChange,
}: {
  title: string;
  hint: string;
  value: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <View className="mb-3 flex-row items-center border border-white px-4 py-4">
      <View className="flex-1 pr-3">
        <Text className="text-[17px] font-bold text-white">{title}</Text>
        <Text className="mt-1 text-[13px] text-[#888888]">{hint}</Text>
      </View>
      <Switch
        value={value}
        onValueChange={onChange}
        trackColor={{ false: "#333333", true: "#1DB954" }}
        thumbColor="#ffffff"
      />
    </View>
  );
}

function StepperRow({
  title,
  hint,
  ...stepper
}: {
  title: string;
  hint: string;
  value: number;
  step: number;
  min: number;
  max: number;
  onChange: (next: number) => void;
}) {
  return (
    <View className="mb-3 flex-row items-center border border-white px-4 py-4">
      <View className="flex-1 pr-3">
        <Text className="text-[17px] font-bold text-white">{title}</Text>
        <Text className="mt-1 text-[13px] text-[#888888]">{hint}</Text>
      </View>
      <Stepper {...stepper} />
    </View>
  );
}

export default function FlashcardSettingsScreen() {
  const insets = useSafeAreaInsets();
  const studyLanguage = useStudyLanguage();
  const [settings, setSettings] = useState<FlashcardSettings | null>(null);
  // The deck whose limit is shown: a built-in one, or the id of one the learner made.
  const [deck, setDeck] = useState<string>("word");
  const [ownDecks, setOwnDecks] = useState<UserDeck[]>([]);
  // The deck picked to be reset, and whether that is being done.
  const [resetDeck, setResetDeck] = useState<string | null>(null);
  const [isResetting, setIsResetting] = useState(false);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    fetchFlashcardSettings()
      .then(setSettings)
      .catch(() => setSettings(DEFAULT_FLASHCARD_SETTINGS));
    return () => {
      if (saveTimer.current) {
        clearTimeout(saveTimer.current);
      }
    };
  }, []);
  useEffect(() => {
    fetchUserDecks(studyLanguage ?? undefined)
      .then(setOwnDecks)
      .catch(() => setOwnDecks([]));
  }, [studyLanguage]);

  // Every change is saved shortly after it is made, so tapping + several times is one save.
  const change = useCallback((patch: Partial<FlashcardSettings>) => {
    setSettings((current) => {
      if (!current) {
        return current;
      }
      const next = { ...current, ...patch };
      if (saveTimer.current) {
        clearTimeout(saveTimer.current);
      }
      saveTimer.current = setTimeout(() => {
        updateFlashcardSettings(next).catch(() => {});
      }, 500);
      return next;
    });
  }, []);

  if (!settings) {
    return (
      <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
        <ScreenHeader title="Flash cards" />
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" />
        </View>
      </View>
    );
  }

  const resetChoices = [
    { id: "word", name: "Vocabulary" },
    { id: "verse", name: "Phrases" },
    ...ownDecks.map((item) => ({ id: item.id, name: item.name })),
  ];
  const askReset = () => {
    const choice = resetChoices.find((item) => item.id === resetDeck);
    if (!choice) {
      return;
    }
    const own = ownDecks.find((item) => item.id === choice.id);
    Alert.alert(
      `Reset ${choice.name}?`,
      "Every card in this deck goes back to new and your progress on them is lost. This cannot be undone.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Reset",
          style: "destructive",
          onPress: () => {
            setIsResetting(true);
            resetDeckProgress({
              selection_type: own ? own.selection_type : choice.id === "verse" ? "verse" : "word",
              ...(own ? { deck_id: own.id } : {}),
              ...(studyLanguage ? { language: studyLanguage } : {}),
            })
              .then((done) => {
                setResetDeck(null);
                Alert.alert(
                  "Deck reset",
                  `${done.cards} ${done.cards === 1 ? "card is" : "cards are"} new again.`,
                );
              })
              .catch(() => Alert.alert("Could not reset the deck", "Please try again in a moment."))
              .finally(() => setIsResetting(false));
          },
        },
      ],
    );
  };

  // A deck of the learner's own starts from the number its kind of card has.
  const ownDeck = ownDecks.find((item) => item.id === deck) ?? null;
  const kindLimit = (kind: "word" | "verse") =>
    kind === "word" ? settings.new_words_per_day : settings.new_phrases_per_day;
  const limitOf = (id: string): number => {
    if (id === "word" || id === "verse") {
      return kindLimit(id);
    }
    const own = ownDecks.find((item) => item.id === id);
    return settings.deck_new_per_day?.[id] ?? kindLimit(own?.selection_type ?? "word");
  };
  const setLimit = (next: number) => {
    if (ownDeck) {
      change({ deck_new_per_day: { ...(settings.deck_new_per_day ?? {}), [ownDeck.id]: next } });
    } else {
      change({ [deck === "verse" ? "new_phrases_per_day" : "new_words_per_day"]: next });
    }
  };
  const deckChip = (id: string, name: string) => {
    const active = deck === id;
    const count = limitOf(id);
    return (
      <Pressable
        key={id}
        className={`mb-2 mr-2 items-center border border-white px-3 py-2 active:opacity-70 ${
          active ? "bg-white" : ""
        }`}
        onPress={() => setDeck(id)}
        accessibilityRole="button"
        accessibilityState={{ selected: active }}
      >
        <Text
          className={`text-[13px] font-bold ${active ? "text-black" : "text-white"}`}
          numberOfLines={1}
        >
          {name} · {count}/day
        </Text>
      </Pressable>
    );
  };

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Flash cards" />
      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
        showsVerticalScrollIndicator={false}
      >
        <SectionLabel>Daily limits</SectionLabel>
        <View className="mb-3 border border-white px-4 py-4">
          <View className="flex-row items-center">
            <View className="flex-1 pr-3">
              <Text className="text-[17px] font-bold text-white">New cards per day</Text>
              <Text className="mt-1 text-[13px] text-[#888888]">
                Set a separate limit for each deck
              </Text>
            </View>
            <Stepper
              value={limitOf(ownDeck ? ownDeck.id : deck === "verse" ? "verse" : "word")}
              step={1}
              min={0}
              max={100}
              onChange={setLimit}
            />
          </View>
          <View className="mt-4 flex-row flex-wrap">
            {deckChip("word", "Vocabulary")}
            {deckChip("verse", "Phrases")}
            {ownDecks.map((item) => deckChip(item.id, item.name))}
          </View>
        </View>

        <View className="mb-3 flex-row items-center border border-white px-4 py-4">
          <View className="flex-1 pr-3">
            <Text className="text-[17px] font-bold text-white">Maximum reviews / day</Text>
            <Text className="mt-1 text-[13px] text-[#888888]">
              Cap on cards due for review, per deck
            </Text>
          </View>
          <Stepper
            value={settings.max_reviews_per_day}
            step={5}
            min={0}
            max={500}
            onChange={(next) => change({ max_reviews_per_day: next })}
          />
        </View>

        <SectionLabel>Display</SectionLabel>
        <ToggleRow
          title="Show reading"
          hint="ふりがな under the word on the question side"
          value={settings.show_reading_on_question}
          onChange={(next) => change({ show_reading_on_question: next })}
        />
        <ToggleRow
          title="Romanisation on cards"
          hint="The word in Latin letters under its reading, for Japanese, Korean, Russian, Ukrainian and Nepali"
          value={settings.show_card_romanization !== false}
          onChange={(next) => change({ show_card_romanization: next })}
        />
        <ToggleRow
          title="Reverse cards"
          hint="The question shows the meaning and you recall the word. Harder, and better for speaking."
          value={settings.reverse_cards === true}
          onChange={(next) => change({ reverse_cards: next })}
        />
        <ToggleRow
          title="Lyric line on the question"
          hint="The line the word came from, shown before you answer. The answer side always shows it."
          value={settings.show_card_lyric === true}
          onChange={(next) => change({ show_card_lyric: next })}
        />
        <ToggleRow
          title="Romanisation in lyrics"
          hint="Latin letters under each lyric line, also for Chinese"
          value={settings.show_lyric_romanization === true}
          onChange={(next) => change({ show_lyric_romanization: next })}
        />
        <ToggleRow
          title="Colour words by type"
          hint="Nouns, verbs, adjectives and more in song lyrics"
          value={settings.show_word_types}
          onChange={(next) => change({ show_word_types: next })}
        />
        <ToggleRow
          title="Colour words by how easy they are"
          hint="Green: clear meaning. Yellow: several meanings. Red: not in the dictionary. Replaces the type colours"
          value={settings.show_word_ease === true}
          onChange={(next) => change({ show_word_ease: next })}
        />
        <ToggleRow
          title="Show lyrics tips"
          hint="The how-to text above a song's lyrics"
          value={settings.show_lyrics_help}
          onChange={(next) => change({ show_lyrics_help: next })}
        />

        <ToggleRow
          title="Mark words I already have"
          hint="Underline words saved from other songs too"
          value={settings.highlight_known_words === true}
          onChange={(next) => change({ highlight_known_words: next })}
        />
        <ToggleRow
          title="Play line buttons"
          hint="Show Play line and Say it when you pick a lyric"
          value={settings.show_line_buttons !== false}
          onChange={(next) => change({ show_line_buttons: next })}
        />

        <SectionLabel>Answering</SectionLabel>
        <ToggleRow
          title="Type the answer"
          hint="Write the meaning before the card turns over"
          value={settings.type_answer}
          onChange={(next) => change({ type_answer: next })}
        />

        <SectionLabel>Audio</SectionLabel>
        <ToggleRow
          title="Autoplay pronunciation"
          hint="Speak the word when a card opens"
          value={settings.autoplay_pronunciation}
          onChange={(next) => change({ autoplay_pronunciation: next })}
        />

        <SectionLabel>AI and translation</SectionLabel>
        <ToggleRow
          title="Use AI and DeepL"
          hint="Off: nothing from your songs is sent to an AI model or a translation service. Meanings come from the dictionaries only, and lyrics are not translated."
          value={settings.machine_help !== false}
          onChange={(next) => change({ machine_help: next })}
        />

        <SectionLabel>Reminder</SectionLabel>
        <DailyReminderSetting />

        <SectionLabel>Scheduling</SectionLabel>
        <StepperRow
          title="Learning step: Again"
          hint="Minutes until a card you missed comes back"
          value={settings.learning_again_minutes ?? 1}
          step={1}
          min={1}
          max={30}
          onChange={(next) =>
            change({
              learning_again_minutes: next,
              // Good is never sooner than Again.
              learning_good_minutes: Math.max(next, settings.learning_good_minutes ?? 10),
            })
          }
        />
        <StepperRow
          title="Learning step: Good"
          hint="Minutes until a new card you knew comes back"
          value={settings.learning_good_minutes ?? 10}
          step={(settings.learning_good_minutes ?? 10) % 5 === 0 ? 5 : 1}
          min={settings.learning_again_minutes ?? 1}
          max={120}
          onChange={(next) => change({ learning_good_minutes: next })}
        />
        <StepperRow
          title="Target recall"
          hint="Reviews are timed so you still know about this many cards in 100 when they come back. Higher means more reviews."
          value={settings.desired_retention ?? 90}
          step={1}
          min={75}
          max={97}
          onChange={(next) => change({ desired_retention: next })}
        />
        <StepperRow
          title="Easy interval"
          hint="Days until a card you found easy comes back"
          value={settings.easy_interval_days ?? 4}
          step={1}
          min={1}
          max={30}
          onChange={(next) => change({ easy_interval_days: next })}
        />

        <Pressable
          className="mt-3 items-center border border-white py-4 active:opacity-70"
          onPress={() => change(DEFAULT_FLASHCARD_SETTINGS)}
          accessibilityRole="button"
        >
          <Text className="text-[17px] font-bold text-white">Reset to defaults</Text>
        </Pressable>

        <SectionLabel>Reset deck</SectionLabel>
        <View className="border border-[#ff5a5a] px-4 py-4">
          <Text className="text-[17px] font-bold text-white">Reset deck</Text>
          <Text className="mt-1 text-[13px] leading-5 text-[#888888]">
            Every card of the deck goes back to new, as if you had never studied it. The cards
            are kept.
          </Text>
          <View className="mt-4 flex-row flex-wrap">
            {resetChoices.map((item) => {
              const active = resetDeck === item.id;
              return (
                <Pressable
                  key={item.id}
                  className={`mb-2 mr-2 border border-white px-3 py-2 active:opacity-70 ${
                    active ? "bg-white" : ""
                  }`}
                  onPress={() => setResetDeck(active ? null : item.id)}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                >
                  <Text className={`text-[13px] font-bold ${active ? "text-black" : "text-white"}`}>
                    {item.name}
                  </Text>
                </Pressable>
              );
            })}
          </View>
          <Pressable
            className={`mt-2 items-center border py-3 active:opacity-70 ${
              resetDeck && !isResetting ? "border-[#ff5a5a]" : "border-[#333333]"
            }`}
            onPress={askReset}
            disabled={!resetDeck || isResetting}
            accessibilityRole="button"
          >
            {isResetting ? (
              <ActivityIndicator color="#ff5a5a" size="small" />
            ) : (
              <Text
                className={`text-[15px] font-bold ${resetDeck ? "text-[#ff5a5a]" : "text-[#666666]"}`}
              >
                {resetDeck ? "Reset this deck" : "Pick a deck to reset"}
              </Text>
            )}
          </Pressable>
        </View>
      </ScrollView>
      <StatusBar style="light" />
    </View>
  );
}
