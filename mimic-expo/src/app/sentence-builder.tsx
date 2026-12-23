import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Keyboard,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "../components/settings/ScreenHeader";
import { ApiError } from "../lib/api/client";
import { generateFlashcard } from "../lib/api/flashcards";
import {
  fetchPracticeSentences,
  fetchWordSentence,
  saveSentenceCard,
  type LyricPlace,
  type PracticeSentence,
  type PracticeSentences,
  type SentenceWord,
  type WordSentence,
} from "../lib/api/practice";
import { reportSpeechFailure, speakText } from "../lib/flashcards/audio";
import { flashcardDraftFromApi, setFlashcardDraft } from "../lib/flashcards/draft";

const NO_SUGGESTIONS: Record<NonNullable<PracticeSentences["reason"]>, string> = {
  no_language: "Pick a language to study first.",
  few_words: "Save at least three words from your songs, and sentences made from them show up here.",
  unavailable: "Sentences could not be made right now.",
};

function SayButton({ text, language }: { text: string; language: string | null }) {
  return (
    <Pressable
      className="h-10 w-10 items-center justify-center border border-[#1DB954] active:opacity-70"
      onPress={() => speakText(text, language).catch(reportSpeechFailure)}
      accessibilityRole="button"
      accessibilityLabel="Hear the sentence"
    >
      <FontAwesome5 name="volume-up" size={14} color="#1DB954" />
    </Pressable>
  );
}

function SentenceCard({
  text,
  romanization,
  translation,
  language,
  note,
}: {
  text: string;
  romanization: string | null;
  translation: string;
  language: string | null;
  note?: string;
}) {
  return (
    <View className="mb-3 flex-row border border-[#333333] p-4">
      <View className="flex-1 pr-3">
        <Text className="text-[20px] font-bold leading-7 text-white">{text}</Text>
        {romanization ? (
          <Text className="mt-1 text-[14px] italic leading-5 text-[#aaaaaa]">{romanization}</Text>
        ) : null}
        <Text className="mt-1 text-[15px] leading-[22px] text-[#888888]">{translation}</Text>
        {note ? <Text className="mt-2 text-[13px] leading-5 text-[#1DB954]">{note}</Text> : null}
      </View>
      <SayButton text={text} language={language} />
    </View>
  );
}

function SectionTitle({ children }: { children: string }) {
  return (
    <Text className="mb-3 mt-6 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
      {children}
    </Text>
  );
}

/**
 * Type a word in English: a sentence that uses it in the study language, and the lines of
 * the learner's songs that sing it. Below, sentences made from the words already saved.
 */
export default function SentenceBuilderScreen() {
  const insets = useSafeAreaInsets();
  const [typed, setTyped] = useState("");
  const [asked, setAsked] = useState("");
  const [isMaking, setIsMaking] = useState(false);
  const [made, setMade] = useState<WordSentence | null>(null);
  const [makeError, setMakeError] = useState<string | null>(null);
  const latest = useRef(0);
  // The word of the sentence that is picked, and the words made cards here.
  const [pickedIndex, setPickedIndex] = useState<number | null>(null);
  const [isMakingCard, setIsMakingCard] = useState(false);
  const [carded, setCarded] = useState<Set<string>>(new Set());

  const [suggested, setSuggested] = useState<PracticeSentence[] | null>(null);
  const [suggestedLanguage, setSuggestedLanguage] = useState<string | null>(null);
  const [suggestedNote, setSuggestedNote] = useState<string | null>(null);

  const signedOut = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      router.replace("/login");
      return true;
    }
    return false;
  };

  const loadSuggested = useCallback(() => {
    setSuggested(null);
    setSuggestedNote(null);
    fetchPracticeSentences()
      .then((data) => {
        setSuggestedLanguage(data.language);
        setSuggested(data.sentences);
        setSuggestedNote(data.sentences.length === 0 ? NO_SUGGESTIONS[data.reason ?? "unavailable"] : null);
      })
      .catch((error) => {
        if (!signedOut(error)) {
          setSuggested([]);
          setSuggestedNote("Could not load sentences. Check your connection.");
        }
      });
  }, []);

  useEffect(() => {
    loadSuggested();
  }, [loadSuggested]);

  const make = () => {
    const english = typed.trim();
    if (!english || isMaking) {
      return;
    }
    Keyboard.dismiss();
    const mine = ++latest.current;
    setAsked(english);
    setIsMaking(true);
    setMakeError(null);
    setMade(null);
    setPickedIndex(null);
    setCarded(new Set());
    fetchWordSentence(english)
      .then((data) => {
        if (mine !== latest.current) {
          return;
        }
        if (!data.word) {
          setMakeError(`No sentence could be made for “${english}”. Try another word.`);
        } else {
          setMade(data);
        }
      })
      .catch((error) => {
        if (mine === latest.current && !signedOut(error)) {
          setMakeError(
            error instanceof ApiError && error.status === 400
              ? "Pick a language to study first."
              : "Could not make a sentence. Check your connection.",
          );
        }
      })
      .finally(() => {
        if (mine === latest.current) {
          setIsMaking(false);
        }
      });
  };

  const openSong = (place: LyricPlace) =>
    router.push({
      pathname: "/track/[spotifyTrackId]",
      params: {
        spotifyTrackId: place.spotify_track_id,
        trackName: place.track_name,
        artistName: place.artist_name,
        focusLine: place.line,
        focusWord: place.found,
      },
    });

  const words = made?.words ?? [];
  // A whole sentence was typed: what came back is the sentence itself, not one word of it.
  const bare = (text: string) => text.replace(/[\s.,!?。、！？]/g, "").toLowerCase();
  const isWholeSentence = made !== null && bare(made.word) === bare(made.sentence);
  const picked = pickedIndex !== null ? (words[pickedIndex] ?? null) : null;
  const hasCard = (word: SentenceWord) => word.has_card || carded.has(word.base);

  /** A word sung in a song becomes a card from that song's line; any other from the sentence. */
  const makeCard = async (word: SentenceWord) => {
    if (!made || isMakingCard) {
      return;
    }
    setIsMakingCard(true);
    try {
      const place = word.lyrics[0];
      if (place) {
        const response = await generateFlashcard({
          spotify_track_id: place.spotify_track_id,
          selection_type: "word",
          selected_text: place.found,
          context_line: place.line,
          language: made.language,
        });
        setFlashcardDraft(flashcardDraftFromApi(response.draft, "word", made.language));
        router.push("/track/card/edit");
      } else {
        await saveSentenceCard({
          word: word.base,
          reading: word.reading,
          meaning: word.meaning,
          sentence: made.sentence,
          translation: made.translation,
        });
        setCarded((current) => new Set(current).add(word.base));
      }
    } catch (error) {
      if (!signedOut(error)) {
        Alert.alert("Could not make the card", "Please try again in a moment.");
      }
    } finally {
      setIsMakingCard(false);
    }
  };

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Sentence builder" />
      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <Text className="mt-2 text-[15px] leading-6 text-[#888888]">
          Type a word or a sentence in English. You get it in the language you are learning, word
          by word, with the places your songs sing it.
        </Text>
        <View className="mt-4 flex-row">
          <View className="h-12 flex-1 flex-row items-center border border-[#333333] px-3">
            <TextInput
              className="flex-1 py-0 text-[16px] text-white"
              placeholder="A word or a sentence in English"
              placeholderTextColor="#666666"
              value={typed}
              onChangeText={setTyped}
              onSubmitEditing={make}
              autoCorrect={false}
              autoCapitalize="none"
              returnKeyType="go"
              maxLength={120}
            />
          </View>
          <Pressable
            className={`ml-2 h-12 items-center justify-center px-5 active:opacity-80 ${
              typed.trim() ? "bg-white" : "bg-[#333333]"
            }`}
            onPress={make}
            disabled={!typed.trim() || isMaking}
            accessibilityRole="button"
            accessibilityLabel="Make a sentence"
          >
            {isMaking ? (
              <ActivityIndicator color="#000000" size="small" />
            ) : (
              <Text className={`text-[15px] font-bold ${typed.trim() ? "text-black" : "text-[#888888]"}`}>
                Make
              </Text>
            )}
          </Pressable>
        </View>

        {makeError ? (
          <Text className="mt-4 text-[15px] leading-6 text-[#ff5a5a]">{makeError}</Text>
        ) : null}

        {made ? (
          <View>
            <SectionTitle>{`“${asked}”`}</SectionTitle>
            {isWholeSentence ? null : (
              <>
                <Text className="text-[30px] font-bold leading-10 text-white">{made.word}</Text>
                {made.reading ? (
                  <Text className="mt-1 text-[16px] text-[#aaaaaa]">{made.reading}</Text>
                ) : null}
              </>
            )}
            <View className={isWholeSentence ? "" : "mt-4"}>
              <SentenceCard
                text={made.sentence}
                romanization={made.romanization}
                translation={made.translation}
                language={made.language}
              />
            </View>

            {words.length > 0 ? (
              <View>
                <SectionTitle>Words in this sentence</SectionTitle>
                <Text className="mb-3 text-[13px] leading-5 text-[#888888]">
                  Tap a word to see it and make it a card. Green words are sung in your songs.
                </Text>
                <View className="flex-row flex-wrap">
                  {words.map((word, index) => {
                    const inSongs = word.lyrics.length > 0;
                    const isPicked = index === pickedIndex;
                    return (
                      <Pressable
                        key={`${word.text}-${index}`}
                        className={`mb-2 mr-2 flex-row items-center border px-3 py-2 active:opacity-70 ${
                          isPicked ? "border-white bg-white" : inSongs ? "border-[#1DB954]" : "border-[#444444]"
                        }`}
                        onPress={() => setPickedIndex(isPicked ? null : index)}
                        accessibilityRole="button"
                        accessibilityState={{ selected: isPicked }}
                        accessibilityLabel={`${word.text}, ${word.meaning}${inSongs ? ", in your songs" : ""}`}
                      >
                        <Text
                          className={`text-[18px] font-bold ${
                            isPicked ? "text-black" : inSongs ? "text-[#1DB954]" : "text-white"
                          }`}
                        >
                          {word.text}
                        </Text>
                        {hasCard(word) ? (
                          <FontAwesome5
                            name="check"
                            size={10}
                            color={isPicked ? "#000000" : "#888888"}
                            style={{ marginLeft: 6 }}
                          />
                        ) : null}
                      </Pressable>
                    );
                  })}
                </View>
                {picked ? (
                  <View className="mt-2 border border-[#333333] p-4">
                    <Text className="text-[24px] font-bold leading-8 text-white">{picked.base}</Text>
                    {picked.reading ? (
                      <Text className="mt-1 text-[15px] text-[#aaaaaa]">{picked.reading}</Text>
                    ) : null}
                    <Text className="mt-2 text-[16px] leading-6 text-[#cccccc]">{picked.meaning}</Text>
                    {picked.lyrics.map((place, index) => (
                      <Pressable
                        key={`${place.spotify_track_id}-${index}`}
                        className="mt-3 flex-row items-center border border-[#1DB954] px-3 py-3 active:opacity-80"
                        onPress={() => openSong(place)}
                        accessibilityRole="button"
                        accessibilityLabel={`${place.line}. From ${place.track_name}. Open the song.`}
                      >
                        <View className="flex-1 pr-3">
                          <Text className="text-[16px] leading-6 text-white">{place.line}</Text>
                          <Text className="mt-1 text-[13px] text-[#888888]" numberOfLines={1}>
                            {place.track_name}
                            {place.artist_name ? ` · ${place.artist_name}` : ""}
                          </Text>
                        </View>
                        <FontAwesome5 name="chevron-right" size={12} color="#1DB954" />
                      </Pressable>
                    ))}
                    {picked.lyrics.length === 0 ? (
                      <Text className="mt-3 text-[13px] leading-5 text-[#888888]">
                        Not in your songs yet. The card will use this sentence as its example.
                      </Text>
                    ) : null}
                    {hasCard(picked) ? (
                      <View className="mt-4 flex-row items-center justify-center border border-[#333333] py-3">
                        <FontAwesome5 name="check" size={12} color="#1DB954" />
                        <Text className="ml-2 text-[15px] font-bold text-[#1DB954]">In your cards</Text>
                      </View>
                    ) : (
                      <Pressable
                        className="mt-4 flex-row items-center justify-center bg-white py-3 active:opacity-80"
                        onPress={() => makeCard(picked)}
                        disabled={isMakingCard}
                        accessibilityRole="button"
                      >
                        {isMakingCard ? (
                          <ActivityIndicator color="#000000" size="small" />
                        ) : (
                          <>
                            <FontAwesome5 name="plus" size={12} color="#000000" />
                            <Text className="ml-2 text-[15px] font-bold text-black">Create flash card</Text>
                          </>
                        )}
                      </Pressable>
                    )}
                  </View>
                ) : null}
              </View>
            ) : null}

            {isWholeSentence && words.length > 0 ? null : (
              <SectionTitle>In your songs</SectionTitle>
            )}
            {isWholeSentence && words.length > 0 ? null : made.lyrics.length === 0 ? (
              <Text className="text-[14px] leading-6 text-[#888888]">
                None of your songs sings this word yet.
              </Text>
            ) : (
              made.lyrics.map((place, index) => (
                <Pressable
                  key={`${place.spotify_track_id}-${index}`}
                  className="mb-2 flex-row items-center border border-[#333333] px-4 py-3 active:opacity-80"
                  onPress={() => openSong(place)}
                  accessibilityRole="button"
                  accessibilityLabel={`${place.line}. From ${place.track_name}. Open the song.`}
                >
                  <View className="flex-1 pr-3">
                    <Text className="text-[17px] leading-6 text-white">{place.line}</Text>
                    <Text className="mt-1 text-[13px] text-[#888888]" numberOfLines={1}>
                      {place.track_name}
                      {place.artist_name ? ` · ${place.artist_name}` : ""}
                    </Text>
                  </View>
                  <FontAwesome5 name="chevron-right" size={12} color="#888888" />
                </Pressable>
              ))
            )}
          </View>
        ) : null}

        <View className="mt-2 flex-row items-end justify-between">
          <SectionTitle>Sentences from your words</SectionTitle>
          {suggested !== null ? (
            <Pressable
              className="mb-2 px-2 py-1 active:opacity-70"
              onPress={loadSuggested}
              accessibilityRole="button"
              accessibilityLabel="New sentences"
            >
              <Text className="text-[13px] font-bold text-[#1DB954]">New ones</Text>
            </Pressable>
          ) : null}
        </View>
        {suggested === null ? (
          <View className="items-center py-8">
            <ActivityIndicator color="#ffffff" />
          </View>
        ) : suggestedNote ? (
          <Text className="text-[14px] leading-6 text-[#888888]">{suggestedNote}</Text>
        ) : (
          suggested.map((sentence) => (
            <SentenceCard
              key={sentence.text}
              text={sentence.text}
              romanization={sentence.romanization}
              translation={sentence.translation}
              language={suggestedLanguage}
              note={
                sentence.words.length > 0
                  ? `Uses ${sentence.words.map((saved) => `${saved.word} (${saved.meaning})`).join(", ")}`
                  : undefined
              }
            />
          ))
        )}
      </ScrollView>
      <StatusBar style="light" />
    </View>
  );
}
