import * as SecureStore from "expo-secure-store";
import { useEffect, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";

import { isNewAccount } from "../../lib/api/user";
import { TutorialDemo, type DemoKind } from "./TutorialDemo";

export type TutorialId = "home" | "song" | "flashcards" | "dictionary";

type Step = { icon: string; demo: DemoKind; title: string; text: string };

/** The app explained a screen at a time. Each is shown once, the first time its screen opens. */
export const TUTORIALS: Record<TutorialId, { name: string; steps: Step[] }> = {
  home: {
    name: "Getting started",
    steps: [
      {
        icon: "music",
        demo: "songs",
        title: "Learn a language from your songs",
        text: "Mimic turns the songs you listen to into lessons. Pick a song, read its lyrics, and save the words you want to learn.",
      },
      {
        icon: "list",
        demo: "songs",
        title: "Your songs",
        text: "The list shows the songs of one playlist. Tap the playlist name to change playlist, and the flag to change the language you are learning. Pull the list down to refresh it.",
      },
      {
        icon: "search",
        demo: "search",
        title: "Find more songs",
        text: 'Search your songs or their lyrics at the top. "Find more songs" under the list adds popular songs in your language.',
      },
      {
        icon: "layer-group",
        demo: "bar",
        title: "Daily Flashcards",
        text: "The words you save become flash cards. The bar at the bottom shows how many of today's cards you have done. Tap it to study.",
      },
      {
        icon: "book-open",
        demo: "tabs",
        title: "The tabs",
        text: "Vocabulary holds the cards you saved. Dictionary shows the words sung most in your songs and builds sentences from them. Settings has your decks, limits and reminders.",
      },
    ],
  },
  song: {
    name: "Reading a song",
    steps: [
      {
        icon: "hand-pointer",
        demo: "tap",
        title: "Tap a word",
        text: "Tap any word in the lyrics to see what it means. The translation under the line shows where that word went.",
      },
      {
        icon: "arrows-alt-h",
        demo: "drag",
        title: "Several words, or the whole line",
        text: "Press and hold, then drag, to select several words. Hold without moving to select the whole line.",
      },
      {
        icon: "play",
        demo: "play",
        title: "Hear it",
        text: '"Play line" plays that line from the song. "Say it" reads it aloud slowly. "Follow" plays the song and lights up each line as it is sung.',
      },
      {
        icon: "plus",
        demo: "save",
        title: "Save it as a card",
        text: '"Create flash card" saves the word with its meaning and the line it came from. You can change anything on the card before saving.',
      },
      {
        icon: "palette",
        demo: "colours",
        title: "Colours and labels",
        text: 'Words are coloured by their type, such as noun or verb. Green words are ones you already have a card for. "Chorus" and "Verse" mark the parts of the song.',
      },
    ],
  },
  flashcards: {
    name: "Flash cards",
    steps: [
      {
        icon: "layer-group",
        demo: "decks",
        title: "Your decks",
        text: "Words go to Vocabulary and whole lines to Phrases. You can also make decks of your own. Each deck shows how many cards are new, being learned, and up for review.",
      },
      {
        icon: "question",
        demo: "flip",
        title: "Question, then answer",
        text: 'A card shows the word and the lyric it came from. Try to recall the meaning, then tap "Show answer".',
      },
      {
        icon: "check",
        demo: "rate",
        title: "Say how it went",
        text: "The first time a card comes up, pick Again if you did not know it or Easy if you did. When a card comes back you also get Hard and Good. Each button shows when the card returns.",
      },
      {
        icon: "redo",
        demo: "return",
        title: "Cards come back",
        text: "A card you miss returns in a minute. A card you know returns after days, then weeks. That spacing is what makes words stick.",
      },
      {
        icon: "calendar-day",
        demo: "days",
        title: "A little every day",
        text: "You get a few new cards a day plus the ones due for review. Change the numbers, the learning steps and the daily reminder under Settings, Flash cards.",
      },
    ],
  },
  dictionary: {
    name: "Dictionary and sentences",
    steps: [
      {
        icon: "book-open",
        demo: "dictionary",
        title: "The words in your songs",
        text: "The dictionary lists the words sung most across your songs. Learn the top ones first: you will hear them the most.",
      },
      {
        icon: "search",
        demo: "lookup",
        title: "Look a word up",
        text: "Search by word or by meaning. Tap a word for its meanings, the songs that sing it, and a button to make a card.",
      },
      {
        icon: "pen",
        demo: "sentence",
        title: "Sentence builder",
        text: 'Switch to "Sentence builder" at the top. Type a word or a sentence in English and get it in the language you are learning, word by word.',
      },
      {
        icon: "link",
        demo: "link",
        title: "From sentence to song",
        text: "Green words in a sentence are sung in your songs: tap one to jump to the line. Any word can be saved as a card. Pick the kind of sentences you want, from everyday talk to the airport.",
      },
    ],
  },
};

const seenKey = (id: TutorialId) => `tutorial_seen_${id}`;

/** One tutorial, a step at a time, over the screen it explains. */
export function TutorialModal({
  id,
  visible,
  onClose,
}: {
  id: TutorialId;
  visible: boolean;
  onClose: () => void;
}) {
  const [index, setIndex] = useState(0);
  const steps = TUTORIALS[id].steps;
  const step = steps[Math.min(index, steps.length - 1)];
  const isLast = index >= steps.length - 1;
  useEffect(() => {
    if (visible) {
      setIndex(0);
    }
  }, [visible, id]);

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <View className="flex-1 items-center justify-center bg-black/85 px-6">
        <View className="w-full border border-white bg-black p-6">
          <View className="flex-row items-center justify-between">
            <Text className="text-[11px] font-bold uppercase tracking-widest text-[#888888]">
              {TUTORIALS[id].name} · {index + 1} of {steps.length}
            </Text>
            <Pressable
              className="h-9 items-center justify-center px-2 active:opacity-70"
              onPress={onClose}
              accessibilityRole="button"
              accessibilityLabel="Skip the tutorial"
            >
              <Text className="text-[14px] font-bold text-[#888888]">Skip</Text>
            </Pressable>
          </View>
          {/* The step being done, on a loop. Keyed so each step starts its own from the top. */}
          <View className="mt-5">
            <TutorialDemo key={`${id}-${index}`} kind={step.demo} />
          </View>
          <Text className="mt-5 text-[22px] font-bold leading-7 text-white">
            {step.title}
          </Text>
          <Text className="mt-3 text-[16px] leading-6 text-[#cccccc]">
            {step.text}
          </Text>
          <View className="mt-6 flex-row items-center">
            {steps.map((_, dot) => (
              <View
                key={dot}
                className={`mr-2 h-2 w-2 ${dot === index ? "bg-[#1DB954]" : "bg-[#333333]"}`}
              />
            ))}
          </View>
          <View className="mt-6 flex-row">
            {index > 0 ? (
              <Pressable
                className="mr-2 flex-1 items-center border border-white py-3 active:opacity-70"
                onPress={() => setIndex(index - 1)}
                accessibilityRole="button"
              >
                <Text className="text-[15px] font-bold text-white">Back</Text>
              </Pressable>
            ) : null}
            <Pressable
              className="flex-1 items-center bg-white py-3 active:opacity-80"
              onPress={() => (isLast ? onClose() : setIndex(index + 1))}
              accessibilityRole="button"
            >
              <Text className="text-[15px] font-bold text-black">
                {isLast ? "Got it" : "Next"}
              </Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

/**
 * The tutorial of a screen, shown by itself the first time a new user's screen is ready. It
 * is remembered as seen once closed or skipped, on this phone.
 */
export function FirstTimeTutorial({
  id,
  ready = true,
}: {
  id: TutorialId;
  ready?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    // Only for people new to the app. Anyone can still open a tutorial from Settings.
    if (!ready || !isNewAccount()) {
      return;
    }
    let cancelled = false;
    SecureStore.getItemAsync(seenKey(id))
      .then((seen) => {
        if (!cancelled && !seen) {
          setVisible(true);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [id, ready]);
  const close = () => {
    setVisible(false);
    SecureStore.setItemAsync(seenKey(id), "1").catch(() => {});
  };
  return <TutorialModal id={id} visible={visible} onClose={close} />;
}
