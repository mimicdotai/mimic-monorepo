import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "react-native";

import { fetchKnownWords, markWordKnown, unmarkWordKnown } from "../api/knownWords";
import { knownWordKey } from "./useLyricsFlashcardCreation";

const NONE: ReadonlySet<string> = new Set();

/**
 * The words the learner marked as known already, without a card: they count towards how much
 * of a song is known, and are left out when key words are added.
 */
export function useMarkedWords(language: string | null | undefined) {
  const chosen = (language ?? "").trim().toLowerCase();
  const [marked, setMarked] = useState<ReadonlySet<string>>(NONE);

  useEffect(() => {
    setMarked(NONE);
  }, [chosen]);

  // Asked for again each time the screen comes back: a word can be marked on its card's page.
  useFocusEffect(
    useCallback(() => {
      if (!chosen || chosen === "und") {
        return;
      }
      let cancelled = false;
      fetchKnownWords(chosen)
        .then((data) => {
          if (!cancelled) {
            setMarked(new Set(data.words));
          }
        })
        .catch(() => {
          // Without the list the words are simply not marked; marking still works.
        });
      return () => {
        cancelled = true;
      };
    }, [chosen]),
  );

  const isMarked = useCallback((word: string) => marked.has(knownWordKey(word)), [marked]);

  /** Marks the word, or takes the mark off again. Answers whether that was saved. */
  const setWord = useCallback(
    async (word: string, known: boolean, baseForm?: string): Promise<boolean> => {
      const key = knownWordKey(word);
      if (!key || !chosen) {
        return false;
      }
      const change = (on: boolean) =>
        setMarked((current) => {
          const next = new Set(current);
          if (on) {
            next.add(key);
          } else {
            next.delete(key);
          }
          return next;
        });
      change(known);
      try {
        await (known ? markWordKnown(key, chosen, baseForm) : unmarkWordKnown(key, chosen));
        return true;
      } catch {
        change(!known);
        Alert.alert("Could not save that", "Check your connection and try again.");
        return false;
      }
    },
    [chosen],
  );

  return { marked, isMarked, setWord };
}
