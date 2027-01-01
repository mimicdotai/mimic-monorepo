import { FontAwesome5 } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Alert, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ReportCardButton } from "../../components/flashcards/ReportCard";
import { LineClipControls } from "../../components/track/LineClipControls";
import { ApiError } from "../../lib/api/client";
import {
  fetchDictionaryWord,
  type DictionarySong,
  type DictionaryWordPage,
} from "../../lib/api/dictionary";
import { generateFlashcard } from "../../lib/api/flashcards";
import { reportSpeechFailure, speakText } from "../../lib/flashcards/audio";
import { flashcardDraftFromApi, setFlashcardDraft } from "../../lib/flashcards/draft";
import { useCardMoment, useLineEnd } from "../../lib/lyrics/useLyricTimings";

function oneParam(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

type SongLineProps = {
  song: DictionarySong;
  line: string;
  /** The word as it is sung in this line. */
  sung: string;
  language: string;
  busy: boolean;
  onMakeCard: (song: DictionarySong, line: string, sung: string) => void;
};

/** One lyric line the word is sung in, with a way to hear it in the song. */
function SongLine({ song, line, sung, language, busy, onMakeCard }: SongLineProps) {
  // Where the sung form stands in the line, to show it in bold.
  const at = line.toLowerCase().indexOf(sung.toLowerCase());
  const startMs = useCardMoment({
    spotifyTrackId: song.spotify_track_id,
    exampleLyric: line,
    savedStartMs: null,
  });
  const endMs = useLineEnd(song.spotify_track_id, startMs);

  return (
    <View className="mt-3 border-t border-[#222222] pt-3">
      <Text className="text-[17px] leading-7 text-[#cccccc]" accessibilityLabel={line}>
        {at >= 0 && sung ? (
          <>
            {line.slice(0, at)}
            <Text className="font-bold text-white">{line.slice(at, at + sung.length)}</Text>
            {line.slice(at + sung.length)}
          </>
        ) : (
          line
        )}
      </Text>
      {startMs !== null ? (
        <LineClipControls
          spotifyTrackId={song.spotify_track_id}
          startMs={startMs}
          endMs={endMs}
          spoken={{ text: line, language }}
        />
      ) : null}
      <Pressable
        className="mt-3 h-11 flex-row items-center justify-center border border-[#333333] px-4 active:opacity-80"
        onPress={() => onMakeCard(song, line, sung)}
        disabled={busy}
        accessibilityRole="button"
      >
        <FontAwesome5 name="plus" size={12} color="#ffffff" />
        <Text className="ml-2 text-[14px] font-bold text-white">Make a card from this line</Text>
      </Pressable>
    </View>
  );
}

/** A word from the dictionary: what it means and the songs it is sung in. */
export default function DictionaryWordScreen() {
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ word?: string; language?: string }>();
  const word = oneParam(params.word);
  const language = oneParam(params.language);
  const [page, setPage] = useState<DictionaryWordPage | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isMakingCard, setIsMakingCard] = useState(false);

  const load = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      setPage(await fetchDictionaryWord(word, language || null));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }
      setLoadError(
        error instanceof ApiError && error.status === 404
          ? "This word is not in your songs any more."
          : "Could not load this word.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [language, word]);

  useEffect(() => {
    load();
  }, [load]);

  const speak = useCallback(() => {
    speakText(page?.word ?? word, page?.language ?? language).catch(() => reportSpeechFailure());
  }, [language, page, word]);

  const makeCard = useCallback(
    async (song: DictionarySong, line: string, sung: string) => {
      if (!page) {
        return;
      }
      setIsMakingCard(true);
      try {
        const response = await generateFlashcard({
          spotify_track_id: song.spotify_track_id,
          selection_type: "word",
          // The word as it is sung, so the card is made the same way as from the lyrics.
          selected_text: sung || page.word,
          context_line: line,
          language: page.language,
        });
        const draft = flashcardDraftFromApi(response.draft, "word", page.language);
        draft.pickedWord = sung || page.word;
        setFlashcardDraft(draft);
        router.push("/track/card/edit");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }
        Alert.alert("Could not make the card", "Please try again in a moment.");
      } finally {
        setIsMakingCard(false);
      }
    },
    [page],
  );

  const wordRef = useRef(word);
  wordRef.current = page?.word ?? word;

  const openSong = useCallback((song: DictionarySong, line?: string) => {
    router.push({
      pathname: "/track/[spotifyTrackId]",
      params: {
        spotifyTrackId: song.spotify_track_id,
        trackName: song.name,
        artistName: song.artists.join(", "),
        // The song opens at the line the word is sung in, with the word selected.
        focusLine: line ?? song.lines[0] ?? "",
        focusWord: wordRef.current,
      },
    });
  }, []);

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center px-4 py-4">
        <Pressable
          className="h-10 w-10 items-center justify-center active:opacity-70"
          onPress={() => router.back()}
          accessibilityRole="button"
          accessibilityLabel="Back"
        >
          <FontAwesome5 name="arrow-left" size={18} color="#ffffff" />
        </Pressable>
        <Text className="ml-2 text-[18px] font-bold text-white">Dictionary</Text>
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : loadError || !page ? (
        <View className="flex-1 items-center justify-center px-6">
          <Text className="mb-4 text-center text-[16px] text-[#888888]">
            {loadError ?? "Could not load this word."}
          </Text>
          <Pressable className="border border-white px-6 py-3 active:opacity-80" onPress={load}>
            <Text className="text-[16px] font-bold text-white">Retry</Text>
          </Pressable>
        </View>
      ) : (
        <ScrollView
          className="flex-1 px-4"
          contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
          showsVerticalScrollIndicator={false}
        >
          <View className="border border-[#333333] px-4 py-5">
            <View className="flex-row items-center">
              <View className="flex-1 pr-3">
                <Text className="text-[34px] font-bold text-white">{page.word}</Text>
                {page.romanization ? (
                  <Text className="mt-1 text-[15px] text-[#888888]">{page.romanization}</Text>
                ) : null}
              </View>
              <Pressable
                className="h-12 w-12 items-center justify-center border border-white active:opacity-80"
                onPress={speak}
                accessibilityRole="button"
                accessibilityLabel="Hear the word"
              >
                <FontAwesome5 name="volume-up" size={18} color="#ffffff" />
              </Pressable>
            </View>
            <Text className="mt-4 text-[18px] leading-7 text-white">
              {page.meaning ?? "Meaning not looked up yet. Make a card to see it."}
            </Text>
            {page.base ? (
              <Text className="mt-2 text-[14px] text-[#aaaaaa]">
                Dictionary form: <Text className="font-bold text-white">{page.base}</Text>
              </Text>
            ) : null}
            <Text className="mt-3 text-[13px] text-[#888888]">
              {[
                page.kind,
                page.songs === 1 ? "In 1 of your songs" : `In ${page.songs} of your songs`,
                page.saved ? "Saved as a card" : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            </Text>
            {page.meaning ? (
              <ReportCardButton
                className="mt-3 self-start"
                source="dictionary"
                card={{
                  language: page.language,
                  selectionType: "word",
                  frontWord: page.word,
                  meaning: page.meaning,
                  // A line the word is sung in says which of its meanings was wanted.
                  exampleLyric: page.found_in[0]?.lines[0] ?? "",
                  exampleTranslation: "",
                  notes: page.base ? `Dictionary form: ${page.base}` : null,
                  spotifyTrackId: page.found_in[0]?.spotify_track_id,
                  trackName: page.found_in[0]?.name,
                  artistName: page.found_in[0]?.artists.join(", "),
                }}
              />
            ) : null}
          </View>

          <Text className="mb-3 mt-6 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
            Where to find it
          </Text>

          {page.found_in.map((song) => (
            <View key={song.spotify_track_id} className="mb-3 border border-[#333333] px-4 py-4">
              <Pressable
                className="flex-row items-center active:opacity-80"
                onPress={() => openSong(song)}
                accessibilityRole="button"
                accessibilityLabel={`Open ${song.name}`}
              >
                <View className="flex-1 pr-3">
                  <Text className="text-[16px] font-bold text-white" numberOfLines={1}>
                    {song.name}
                  </Text>
                  <Text className="mt-1 text-[13px] text-[#888888]" numberOfLines={1}>
                    {song.artists.join(", ")}
                  </Text>
                </View>
                <Text className="text-[13px] font-bold text-white">Open song</Text>
                <FontAwesome5
                  name="chevron-right"
                  size={12}
                  color="#ffffff"
                  style={{ marginLeft: 8 }}
                />
              </Pressable>
              {song.lines.map((line, index) => (
                <SongLine
                  key={line}
                  song={song}
                  line={line}
                  sung={song.sung?.[index] ?? page.word}
                  language={page.language}
                  busy={isMakingCard}
                  onMakeCard={makeCard}
                />
              ))}
            </View>
          ))}
        </ScrollView>
      )}

      {isMakingCard ? (
        <View className="absolute inset-0 items-center justify-center bg-black/70">
          <ActivityIndicator color="#ffffff" size="large" />
        </View>
      ) : null}

      <StatusBar style="light" />
    </View>
  );
}
