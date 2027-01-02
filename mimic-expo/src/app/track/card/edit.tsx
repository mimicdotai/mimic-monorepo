import { FontAwesome5 } from "@expo/vector-icons";
import { SENTENCE_SOURCE_ID } from "../../../lib/api/practice";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { KnownButton } from "../../../components/flashcards/KnownButton";
import { ReportCardButton } from "../../../components/flashcards/ReportCard";
import { TrackImage } from "../../../components/track/TrackImage";
import { useFlashcardSettings } from "../../../lib/api/account";
import { ApiError } from "../../../lib/api/client";
import {
  createFlashcard,
  deleteFlashcard,
  fetchUserDecks,
  updateFlashcard,
  type UserDeck,
} from "../../../lib/api/flashcards";
import { reportSpeechFailure, speakText, stopActiveAudio } from "../../../lib/flashcards/audio";
import { useCardMoment, useLineEnd } from "../../../lib/lyrics/useLyricTimings";
import { formatTimestamp, playLineClip } from "../../../lib/spotify/playMoment";
import {
  clearFlashcardDraft,
  draftToCreateRequest,
  getFlashcardDraft,
  type FlashcardDraft,
} from "../../../lib/flashcards/draft";
import { getFlashcardErrorMessage } from "../../../lib/flashcards/errors";
import { rememberCardKnown } from "../../../lib/flashcards/knownCards";
import { knownWordKey } from "../../../lib/flashcards/useLyricsFlashcardCreation";
import { useMarkedWords } from "../../../lib/flashcards/useMarkedWords";

/** How long "Known" shows on its button before the page closes. */
const KNOWN_SHOWN_MS = 700;

function FieldLabel({ children }: { children: string }) {
  return (
    <Text className="mb-2 text-[11px] font-bold tracking-wide text-[#888888]">
      {children}
    </Text>
  );
}

function BorderedInput({
  value,
  onChangeText,
  placeholder,
  multiline = false,
}: {
  value: string;
  onChangeText: (text: string) => void;
  placeholder?: string;
  multiline?: boolean;
}) {
  return (
    <TextInput
      className="border border-[#333333] px-3 py-3 text-[16px] text-white"
      placeholder={placeholder}
      placeholderTextColor="#666666"
      value={value}
      onChangeText={onChangeText}
      multiline={multiline}
      textAlignVertical={multiline ? "top" : "center"}
      style={multiline ? { minHeight: 88 } : undefined}
    />
  );
}

export default function EditCardScreen() {
  const insets = useSafeAreaInsets();
  const [draft, setDraft] = useState<FlashcardDraft | null>(null);
  // The card as it arrived, before any typing: what a "this is wrong" report is about.
  const [original, setOriginal] = useState<FlashcardDraft | null>(null);
  const settings = useFlashcardSettings();
  // "I know it" for a saved card: it is kept out of reviews (the server calls it suspended).
  const [isSuspended, setIsSuspended] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isMarking, setIsMarking] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isPlayingSnippet, setIsPlayingSnippet] = useState(false);
  // The user's own decks; null when there are none to offer (or the server has none yet).
  const [userDecks, setUserDecks] = useState<UserDeck[] | null>(null);

  useEffect(() => {
    const pending = getFlashcardDraft();
    if (!pending) {
      router.back();
      return;
    }

    setDraft(pending);
    setOriginal(pending);
    setIsSuspended(pending.isKnown === true);
    fetchUserDecks(pending.language ?? undefined)
      .then((decks) => setUserDecks(decks.length > 0 ? decks : null))
      .catch(() => {});

    return () => {
      stopActiveAudio();
    };
  }, []);

  const updateDraft = useCallback(
    (patch: Partial<FlashcardDraft>) => {
      setDraft((current) => (current ? { ...current, ...patch } : current));
    },
    [],
  );

  const handleCancel = useCallback(() => {
    clearFlashcardDraft();
    router.back();
  }, []);

  const handleSave = useCallback(async () => {
    if (!draft || isSaving) {
      return;
    }

    // Without an AI model the meaning can come back empty; the card needs one to be useful.
    if (!draft.meaning.trim()) {
      Alert.alert(
        "Add a meaning",
        "We couldn't find a meaning for this one. Type it in the Meaning box, then save.",
      );
      return;
    }

    setIsSaving(true);

    try {
      const request = draftToCreateRequest(draft, isSuspended);
      let updated = false;
      if (draft.id) {
        // A saved card is changed in place, keeping its review progress.
        try {
          await updateFlashcard(draft.id, {
            selection_type: request.selection_type,
            front_word: request.front_word,
            reading: request.reading,
            meaning: request.meaning,
            example_lyric: request.example_lyric,
            example_translation: request.example_translation,
            is_suspended: request.is_suspended,
            notes: draft.notes,
            // Only sent when decks were offered, so an older server is not confused.
            ...(userDecks ? { deck_id: draft.deckId ?? null } : {}),
          });
          updated = true;
        } catch (error) {
          // A server that cannot update cards yet answers 404 or 405; save as before then.
          if (!(error instanceof ApiError) || ![404, 405].includes(error.status)) {
            throw error;
          }
        }
      }
      if (!updated) {
        await createFlashcard(request);
      } else if (draft.id) {
        rememberCardKnown(draft.id, isSuspended);
      }
      clearFlashcardDraft();
      Alert.alert(
        "Card saved",
        updated
          ? `"${draft.frontWord}" was updated.`
          : `"${draft.frontWord}" was added to your deck. It will come up in your next review.`,
      );
      router.back();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }

      Alert.alert("Save failed", getFlashcardErrorMessage(error, "save"));
    } finally {
      setIsSaving(false);
    }
  }, [draft, isSaving, isSuspended, userDecks]);

  const handleDelete = useCallback(() => {
    if (!draft || isDeleting) {
      return;
    }

    const isSavedCard = Boolean(draft.id);

    Alert.alert(
      isSavedCard ? "Delete card" : "Discard card",
      isSavedCard
        ? "This will permanently delete the flashcard and its review history."
        : "Discard this unsaved flashcard?",
      [
        { text: "Keep editing", style: "cancel" },
        {
          text: isSavedCard ? "Delete" : "Discard",
          style: "destructive",
          onPress: async () => {
            if (isSavedCard && draft.id) {
              setIsDeleting(true);
              try {
                await deleteFlashcard(draft.id);
                clearFlashcardDraft();
                router.back();
              } catch (error) {
                if (error instanceof ApiError && error.status === 401) {
                  router.replace("/login");
                  return;
                }

                Alert.alert("Delete failed", getFlashcardErrorMessage(error, "delete"));
              } finally {
                setIsDeleting(false);
              }
              return;
            }

            clearFlashcardDraft();
            router.back();
          },
        },
      ],
    );
  }, [draft, isDeleting]);

  // "I know it" on a word that has no card yet: the word is marked as known and no card is
  // made. The word marked is the one sung, whatever the card would have been titled.
  // Under the song's own language, which is where the song page reads the marks from.
  const marks = useMarkedWords(
    draft && !draft.id ? (draft.pickedLanguage ?? draft.language) : null,
  );
  const knownWord = (draft?.pickedWord ?? draft?.frontWord ?? "").trim();
  const canMarkKnown = Boolean(
    draft &&
      !draft.id &&
      (draft.pickedWord || draft.selectionType === "word") &&
      knownWord &&
      // Words are marked one at a time, as they are matched in a song.
      !/\s/.test(knownWord),
  );
  const wordIsMarked = canMarkKnown && marks.isMarked(knownWord);

  const leaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const goneRef = useRef(false);
  useEffect(
    () => () => {
      goneRef.current = true;
      if (leaveTimerRef.current) {
        clearTimeout(leaveTimerRef.current);
      }
    },
    [],
  );

  const handleKnownWord = useCallback(async () => {
    if (!draft || isMarking || isSaving) {
      return;
    }

    setIsMarking(true);
    if (wordIsMarked) {
      await marks.setWord(knownWord, false);
      setIsMarking(false);
      return;
    }

    // The card's own title is the dictionary form where it differs from the word as sung.
    const title = knownWordKey(draft.frontWord);
    const baseForm =
      draft.pickedBaseForm ?? (title && title !== knownWordKey(knownWord) ? title : undefined);
    const saved = await marks.setWord(knownWord, true, baseForm);
    // The page was left while this was being saved: nothing more to close.
    if (goneRef.current) {
      return;
    }
    if (!saved) {
      setIsMarking(false);
      return;
    }

    // The button reads "Known" for a moment, then the page closes. No card is made.
    leaveTimerRef.current = setTimeout(() => {
      leaveTimerRef.current = null;
      if (goneRef.current) {
        return;
      }
      clearFlashcardDraft();
      router.back();
    }, KNOWN_SHOWN_MS);
  }, [draft, isMarking, isSaving, knownWord, marks, wordIsMarked]);

  // The moment saved with the card, or for a card saved without one (made before the song's
  // timings had loaded, or before the song could be played) the line's first moment.
  const snippetStartMs = useCardMoment({
    spotifyTrackId: draft?.spotifyTrackId,
    exampleLyric: draft?.exampleLyric,
    savedStartMs: draft?.lyricSnippetStartMs,
  });
  const snippetEndMs = useLineEnd(draft?.spotifyTrackId, snippetStartMs);

  const handlePlaySnippet = useCallback(async () => {
    // With a known moment, play the real song there; otherwise read the line aloud.
    if (draft && snippetStartMs != null) {
      setIsPlayingSnippet(true);
      await playLineClip(draft.spotifyTrackId, snippetStartMs, snippetEndMs, {
        text: draft.exampleLyric,
        language: draft.language,
      });
      setIsPlayingSnippet(false);
      return;
    }

    if (!draft?.exampleLyric.trim()) {
      Alert.alert("No audio", "There is no example line to read yet.");
      return;
    }

    try {
      setIsPlayingSnippet(true);
      await speakText(draft.exampleLyric, draft.language);
    } catch {
      reportSpeechFailure();
    } finally {
      setIsPlayingSnippet(false);
    }
  }, [draft, snippetEndMs, snippetStartMs]);

  const handlePlayExample = useCallback(async () => {
    if (!draft?.exampleLyric.trim()) {
      return;
    }

    try {
      await speakText(draft.exampleLyric, draft.language);
    } catch {
      reportSpeechFailure();
    }
  }, [draft]);

  const handlePlayWord = useCallback(async () => {
    if (!draft?.frontWord.trim()) {
      return;
    }

    try {
      await speakText(draft.frontWord, draft.language);
    } catch {
      reportSpeechFailure();
    }
  }, [draft]);

  // A reading only helps where the script does not show the pronunciation (Japanese kanji).
  // Cards that already carry one keep showing it.
  const showReading = draft?.language === "ja" || Boolean(draft?.reading?.trim());

  const handleOpenLyrics = useCallback(() => {
    if (!draft) {
      return;
    }

    router.push({
      pathname: "/track/lyrics/[spotifyTrackId]",
      params: {
        spotifyTrackId: draft.spotifyTrackId,
        trackName: draft.trackName,
        artistName: draft.artistName,
      },
    });
  }, [draft]);

  if (!draft) {
    return <View className="flex-1 bg-black" />;
  }

  const decksForCard = (userDecks ?? []).filter(
    (deck) => deck.selection_type === draft.selectionType,
  );
  const readingPreview = draft.reading ? `(${draft.reading})` : "";
  // The romanisation came with the card; it no longer fits once the word or reading changes.
  const romanization =
    settings.show_card_romanization !== false &&
    draft.romanization &&
    draft.romanizedFrom === `${draft.frontWord}|${draft.reading}`
      ? draft.romanization
      : null;
  const sourceLabel = `${draft.trackName} — ${draft.artistName}`;
  const snippetTimeLabel =
    snippetStartMs != null ? formatTimestamp(snippetStartMs) : (draft.lyricSnippetLabel ?? "—");

  return (
    <KeyboardAvoidingView
      className="flex-1 bg-black"
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      style={{ paddingTop: insets.top }}
    >
      <View className="flex-row items-center justify-between px-4 py-4">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={handleCancel}
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>

        <Text className="text-[18px] font-bold text-white">Edit card</Text>

        <View className="h-10 w-10" />
      </View>

      <ScrollView
        className="flex-1 px-4"
        contentContainerClassName="pb-6"
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View className="mb-2 flex-row gap-3">
          <View className="flex-1 border border-[#333333] px-4 py-5">
            <Text className="mb-4 text-[11px] font-bold text-[#888888]">FRONT</Text>
            <Text className="text-center text-[28px] font-bold text-white">
              {draft.frontWord || "—"}
            </Text>
            {readingPreview ? (
              <Text className="mt-2 text-center text-[16px] text-[#888888]">
                {readingPreview}
              </Text>
            ) : null}
            {romanization ? (
              <Text className="mt-1 text-center text-[14px] italic text-[#aaaaaa]">
                {romanization}
              </Text>
            ) : null}
          </View>

          <View className="flex-1 items-center justify-center border border-[#333333] px-4 py-5">
            <Text className="mb-4 self-start text-[11px] font-bold text-[#888888]">
              BACK
            </Text>
            {/* A long meaning is set smaller, so its words are not broken in the narrow box. */}
            <Text
              className={`text-center font-bold text-white ${
                draft.meaning.length > 40
                  ? "text-[14px]"
                  : draft.meaning.length > 16
                    ? "text-[17px]"
                    : "text-[22px]"
              }`}
            >
              {draft.meaning || "—"}
            </Text>
          </View>
        </View>

        {original ? (
          <ReportCardButton
            className="mb-4 self-end"
            source={original.id ? "card" : "draft"}
            card={{
              flashcardId: original.id ?? null,
              language: original.language,
              selectionType: original.selectionType,
              frontWord: original.frontWord,
              reading: original.reading,
              meaning: original.meaning,
              exampleLyric: original.exampleLyric,
              exampleTranslation: original.exampleTranslation,
              notes: original.notes,
              spotifyTrackId: original.spotifyTrackId,
              trackName: original.trackName,
              artistName: original.artistName,
              // What the learner typed over the meaning says what it should have been.
              correctedMeaning:
                draft.meaning.trim() !== original.meaning.trim() ? draft.meaning : null,
            }}
          />
        ) : (
          <View className="mb-4" />
        )}

        <FieldLabel>FRONT - WORD</FieldLabel>
        <BorderedInput
          value={draft.frontWord}
          onChangeText={(frontWord) => updateDraft({ frontWord })}
        />

        <View className="mt-4 flex-row gap-3">
          {showReading ? (
            <View className="flex-1">
              <FieldLabel>READING</FieldLabel>
              <View className="flex-row items-center border border-[#333333]">
                <TextInput
                  className="flex-1 px-3 py-3 text-[16px] text-white"
                  placeholder="いけん"
                  placeholderTextColor="#666666"
                  value={draft.reading}
                  onChangeText={(reading) => updateDraft({ reading })}
                />
                {draft.frontWord.trim() ? (
                  <Pressable
                    className="h-11 w-11 items-center justify-center active:opacity-70"
                    onPress={handlePlayWord}
                  >
                    <FontAwesome5 name="volume-up" size={16} color="#1DB954" />
                  </Pressable>
                ) : null}
              </View>
            </View>
          ) : draft.frontWord.trim() ? (
            <View>
              <FieldLabel>LISTEN</FieldLabel>
              <Pressable
                accessibilityLabel="Hear this word"
                className="h-[46px] w-[52px] items-center justify-center border border-[#333333] active:opacity-70"
                onPress={handlePlayWord}
              >
                <FontAwesome5 name="volume-up" size={16} color="#1DB954" />
              </Pressable>
            </View>
          ) : null}
          <View className="flex-1">
            <FieldLabel>BACK - MEANING</FieldLabel>
            <BorderedInput
              value={draft.meaning}
              onChangeText={(meaning) => updateDraft({ meaning })}
              placeholder="Opinion"
            />
          </View>
        </View>

        <View className="mt-4">
          <View className="mb-2 flex-row items-center justify-between">
            <FieldLabel>EXAMPLE - FROM LYRICS</FieldLabel>
            {draft.exampleLyric.trim() ? (
              <Pressable
                className="flex-row items-center active:opacity-70"
                onPress={handlePlayExample}
              >
                <FontAwesome5 name="volume-up" size={14} color="#1DB954" />
                <Text className="ml-2 text-[12px] font-bold text-[#1DB954]">
                  Play
                </Text>
              </Pressable>
            ) : null}
          </View>
          <BorderedInput
            value={draft.exampleLyric}
            onChangeText={(exampleLyric) => updateDraft({ exampleLyric })}
            multiline
          />
          <View className="mt-3">
            <BorderedInput
              value={draft.exampleTranslation}
              onChangeText={(exampleTranslation) =>
                updateDraft({ exampleTranslation })
              }
              placeholder="Please state your opinion"
            />
          </View>
        </View>

        {draft.notes ? (
          <View className="mt-4">
            <FieldLabel>NOTES</FieldLabel>
            <BorderedInput
              value={draft.notes}
              onChangeText={(notes) => updateDraft({ notes })}
              multiline
            />
          </View>
        ) : null}

        <Text className="mb-3 mt-8 text-[11px] font-bold tracking-wide text-[#888888]">
          SOURCE
        </Text>
        <View className="border border-[#333333] px-4 py-4">
          <View className="flex-row items-center justify-between">
            <View className="mr-3 flex-1 flex-row items-center">
              <TrackImage
                spotifyTrackId={draft.spotifyTrackId}
                className="h-10 w-10"
                imageSize={64}
                fallbackIconSize={14}
              />
              <Text className="ml-3 flex-1 text-[15px] text-white" numberOfLines={2}>
                {sourceLabel}
              </Text>
            </View>
            {draft.spotifyTrackId === SENTENCE_SOURCE_ID ? null : (
              <Pressable onPress={handleOpenLyrics} className="active:opacity-70">
                <Text className="text-[14px] font-bold text-[#1DB954]">Open lyrics</Text>
              </Pressable>
            )}
          </View>

          <Pressable
            className="mt-4 flex-row items-center justify-between border border-[#333333] px-3 py-3 active:opacity-80 disabled:opacity-50"
            disabled={isPlayingSnippet || !draft.exampleLyric.trim()}
            onPress={handlePlaySnippet}
          >
            <View className="flex-row items-center">
              <View className="mr-3 h-9 w-9 items-center justify-center border border-[#333333]">
                {isPlayingSnippet ? (
                  <ActivityIndicator color="#ffffff" size="small" />
                ) : (
                  <FontAwesome5 name="play" size={12} color="#ffffff" />
                )}
              </View>
              <Text className="text-[15px] text-white">
                {snippetStartMs != null ? "Play in song" : "Lyric snippet"}
              </Text>
            </View>
            <Text className="text-[15px] text-[#888888]">{snippetTimeLabel}</Text>
          </Pressable>
        </View>

        <Text className="mb-3 mt-8 text-[11px] font-bold tracking-wide text-[#888888]">
          STUDY
        </Text>
        <View className="border border-[#333333]">
          <View className="border-b border-[#333333] px-4 py-4">
            <Text className="text-[16px] font-bold text-white">Card type</Text>
            <Text className="mt-1 text-[14px] text-[#888888]">
              Which deck this card is studied in
            </Text>
            <View className="mt-3 flex-row border border-white">
              {(
                [
                  { type: "word", label: "Word" },
                  { type: "verse", label: "Phrase" },
                ] as const
              ).map((option) => {
                const active = draft.selectionType === option.type;
                return (
                  <Pressable
                    key={option.type}
                    className={`flex-1 items-center py-3 active:opacity-80 ${
                      active ? "bg-white" : "bg-black"
                    } ${option.type === "verse" ? "border-l border-white" : ""}`}
                    // A deck holds one kind of card, so changing the kind leaves the deck.
                    onPress={() =>
                      updateDraft(
                        option.type === draft.selectionType
                          ? {}
                          : { selectionType: option.type, deckId: null },
                      )
                    }
                    accessibilityRole="button"
                    accessibilityState={{ selected: active }}
                  >
                    <Text
                      className={`text-[15px] font-bold ${active ? "text-black" : "text-white"}`}
                    >
                      {option.label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
          {decksForCard.length > 0 ? (
            <View className="border-b border-[#333333] px-4 py-4">
              <Text className="text-[16px] font-bold text-white">Deck</Text>
              <View className="mt-3 flex-row flex-wrap">
                {[
                  { id: null, name: draft.selectionType === "word" ? "Vocabulary" : "Phrases" },
                  ...decksForCard,
                ].map((deck) => {
                  const active = (draft.deckId ?? null) === deck.id;
                  return (
                    <Pressable
                      key={deck.id ?? "built-in"}
                      className={`mb-2 mr-2 border px-3 py-2 active:opacity-80 ${
                        active ? "border-white bg-white" : "border-[#333333] bg-black"
                      }`}
                      onPress={() => updateDraft({ deckId: deck.id })}
                      accessibilityRole="button"
                      accessibilityState={{ selected: active }}
                    >
                      <Text
                        className={`text-[14px] font-bold ${active ? "text-black" : "text-white"}`}
                      >
                        {deck.name}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>
          ) : null}
          {draft.id ? (
            <View className="flex-row items-center justify-between border-b border-[#333333] px-4 py-4">
              <View className="flex-1 pr-4">
                <Text className="text-[16px] font-bold text-white">I know it</Text>
                <Text className="mt-1 text-[14px] text-[#888888]">
                  Kept out of your reviews. The word still counts as known.
                </Text>
              </View>
              <Switch
                value={isSuspended}
                onValueChange={setIsSuspended}
                trackColor={{ false: "#333333", true: "#1DB954" }}
                thumbColor="#ffffff"
                accessibilityLabel="I know it. Keep this card out of my reviews"
              />
            </View>
          ) : null}

          <View className="flex-row items-center justify-between px-4 py-4">
            <View className="flex-row items-center">
              <FontAwesome5 name="undo" size={14} color="#ffffff" />
              <Text className="ml-3 text-[16px] font-bold text-white">
                Progress
              </Text>
            </View>
            <Text className="text-[14px] text-[#888888]">
              {draft.status}
            </Text>
          </View>

          <Pressable
            className="items-center border-t border-[#333333] py-4 active:opacity-80 disabled:opacity-50"
            disabled={isDeleting || isSaving}
            onPress={handleDelete}
          >
            {isDeleting ? (
              <ActivityIndicator color="#ff4444" />
            ) : (
              <Text className="text-[16px] font-bold text-[#ff4444]">Delete card</Text>
            )}
          </Pressable>
        </View>
      </ScrollView>

      <View
        className="flex-row items-center justify-between border-t border-[#222222] px-4 pt-4"
        style={{ paddingBottom: Math.max(insets.bottom, 16) }}
      >
        <Pressable className="px-2 py-3 active:opacity-70" onPress={handleCancel}>
          <Text className="text-[16px] font-bold text-white">Cancel</Text>
        </Pressable>

        {canMarkKnown ? (
          <KnownButton
            className="ml-3 self-stretch"
            word={knownWord}
            known={wordIsMarked}
            disabled={isSaving}
            onPress={handleKnownWord}
          />
        ) : null}

        <Pressable
          className="flex-1 ml-4 items-center bg-white py-4 active:opacity-90 disabled:opacity-60"
          disabled={isSaving || isMarking}
          onPress={handleSave}
        >
          {isSaving ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <Text className="text-[16px] font-bold text-black">Save card</Text>
          )}
        </Pressable>
      </View>

      <StatusBar style="light" />
    </KeyboardAvoidingView>
  );
}
