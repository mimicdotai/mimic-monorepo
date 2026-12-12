import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "../../components/settings/ScreenHeader";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import { fetchLyricsTimings, fetchLyricsTokens } from "../../lib/api/lyrics";
import { fetchTracks, pausePlayback, type Track } from "../../lib/api/tracks";
import {
  buildFillRounds,
  spacedWords,
  splitWords,
  type FillRound,
} from "../../lib/games/fillRound";
import { lyricLineKey } from "../../lib/lyrics/formatLyrics";
import { canPlayInSong, useMusicService } from "../../lib/music/service";
import { cancelClipPause, playLineClip } from "../../lib/spotify/playMoment";
import { hasServerWords } from "../../lib/lyrics/serverWords";

const ROUNDS_PER_GAME = 6;
/** How many songs to look at before giving up on finding one with timed lyrics. */
const SONGS_TO_TRY = 10;

type Phase = "loading" | "unavailable" | "playing" | "done";

function shuffle<T>(items: T[]): T[] {
  const copy = [...items];
  for (let index = copy.length - 1; index > 0; index -= 1) {
    const other = Math.floor(Math.random() * (index + 1));
    [copy[index], copy[other]] = [copy[other], copy[index]];
  }
  return copy;
}

/** A line plays from one of the learner's songs with one word left out; they pick the word. */
export default function MissingWordScreen() {
  const insets = useSafeAreaInsets();
  const language = useStudyLanguage();
  const service = useMusicService();
  const [phase, setPhase] = useState<Phase>("loading");
  const [track, setTrack] = useState<Track | null>(null);
  const [rounds, setRounds] = useState<FillRound[]>([]);
  const [roundIndex, setRoundIndex] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const [isStarting, setIsStarting] = useState(false);
  const game = useRef(0);

  const round = rounds[roundIndex] ?? null;

  const play = useCallback(async (song: Track, line: FillRound) => {
    setIsStarting(true);
    await playLineClip(song.spotify_track_id, line.startMs, line.endMs);
    setIsStarting(false);
  }, []);

  /** Find a song that can be played and has enough timed lines, and deal its rounds. */
  const newGame = useCallback(async () => {
    const mine = (game.current += 1);
    cancelClipPause();
    setPhase("loading");
    setPicked(null);
    setScore(0);
    setRoundIndex(0);
    try {
      const list = await fetchTracks(language ?? undefined);
      const playable = shuffle(
        list.tracks.filter((song) => canPlayInSong(service, song.spotify_track_id)),
      ).slice(0, SONGS_TO_TRY);
      for (const song of playable) {
        const timings = await fetchLyricsTimings(song.spotify_track_id).catch(() => null);
        if (mine !== game.current) {
          return;
        }
        let wordsOf = spacedWords;
        if (timings?.synced && hasServerWords(language)) {
          // Japanese and Chinese have no spaces: the server says where the words are.
          const tokens = await fetchLyricsTokens(song.spotify_track_id).catch(() => null);
          if (mine !== game.current) {
            return;
          }
          const byLine = new Map(
            (tokens?.lines ?? []).map((line) => [
              lyricLineKey(line.source),
              line.tokens.filter((token) => token.content).map((token) => token.text),
            ]),
          );
          wordsOf = (line) => splitWords(line, byLine.get(lyricLineKey(line)) ?? []);
        }
        const dealt = timings?.synced
          ? buildFillRounds(timings.lines, ROUNDS_PER_GAME, wordsOf)
          : [];
        if (dealt.length > 0) {
          setTrack(song);
          setRounds(dealt);
          setPhase("playing");
          void play(song, dealt[0]);
          return;
        }
      }
      setPhase("unavailable");
    } catch {
      if (mine === game.current) {
        setPhase("unavailable");
      }
    }
  }, [language, play, service]);

  useEffect(() => {
    void newGame();
    return () => {
      // Leaving the game stops the music.
      game.current += 1;
      cancelClipPause();
      pausePlayback().catch(() => {});
    };
  }, [newGame]);

  const choose = useCallback(
    (index: number) => {
      if (!round || picked !== null) {
        return;
      }
      setPicked(index);
      if (index === round.correctIndex) {
        setScore((value) => value + 1);
      }
    },
    [picked, round],
  );

  const next = useCallback(() => {
    if (!track) {
      return;
    }
    const following = rounds[roundIndex + 1];
    if (!following) {
      cancelClipPause();
      pausePlayback().catch(() => {});
      setPhase("done");
      return;
    }
    setPicked(null);
    setRoundIndex(roundIndex + 1);
    void play(track, following);
  }, [play, roundIndex, rounds, track]);

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: Math.max(insets.bottom, 16) }}
    >
      <ScreenHeader title="Missing word" />

      {phase === "loading" ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator color="#ffffff" size="large" />
          <Text className="mt-4 text-[15px] text-[#888888]">Finding a song…</Text>
        </View>
      ) : phase === "unavailable" ? (
        <View className="flex-1 items-center justify-center px-8">
          <FontAwesome5 name="headphones" size={28} color="#888888" />
          <Text className="mt-5 text-center text-[18px] font-bold text-white">
            No song to play yet
          </Text>
          <Text className="mt-2 text-center text-[15px] leading-6 text-[#888888]">
            This game needs a song in the language you are studying that has timed lyrics and
            can be played from Mimic. Add a starter playlist in Settings, or try again later.
          </Text>
          <Pressable
            className="mt-8 border border-white px-8 py-3 active:opacity-80"
            onPress={() => router.back()}
          >
            <Text className="text-[16px] font-bold text-white">Back</Text>
          </Pressable>
        </View>
      ) : phase === "playing" && round && track ? (
        <>
          <View className="px-4">
            <View className="flex-row items-center justify-between">
              <Text className="text-[15px] font-bold text-white">
                {roundIndex + 1} of {rounds.length}
              </Text>
              <Text className="text-[15px] font-bold text-white">Score {score}</Text>
            </View>
            <Text className="mt-2 text-[13px] text-[#888888]" numberOfLines={1}>
              {track.name} — {track.artists.join(", ")}
            </Text>
          </View>

          <ScrollView
            className="flex-1"
            contentContainerStyle={{ flexGrow: 1, justifyContent: "center", padding: 16 }}
            showsVerticalScrollIndicator={false}
          >
            <Pressable
              className="mb-6 flex-row items-center justify-center self-center border border-[#1DB954] px-6 py-3 active:opacity-80 disabled:opacity-50"
              disabled={isStarting}
              onPress={() => void play(track, round)}
              accessibilityRole="button"
              accessibilityLabel="Play the line again"
            >
              {isStarting ? (
                <ActivityIndicator color="#1DB954" size="small" />
              ) : (
                <FontAwesome5 name="redo" size={12} color="#1DB954" />
              )}
              <Text className="ml-3 text-[15px] font-bold text-[#1DB954]">Play again</Text>
            </Pressable>

            <Text className="mb-3 text-center text-[11px] font-bold uppercase tracking-widest text-[#888888]">
              Which word is missing?
            </Text>
            <Text className="mb-6 text-center text-[22px] font-bold leading-9 text-white">
              {round.before}
              <Text className={picked === null ? "text-[#1DB954]" : "text-[#1DB954] underline"}>
                {picked === null ? " ＿＿＿ " : round.answer}
              </Text>
              {round.after}
            </Text>
            {round.options.map((option, index) => {
              const isAnswer = index === round.correctIndex;
              const revealed = picked !== null;
              const border = !revealed
                ? "border-white"
                : isAnswer
                  ? "border-[#1DB954] bg-[#0c1f14]"
                  : index === picked
                    ? "border-[#ef4444]"
                    : "border-[#333333]";
              return (
                <Pressable
                  key={`${roundIndex}-${index}`}
                  className={`mb-3 flex-row items-center border px-4 py-4 active:opacity-80 ${border}`}
                  disabled={revealed}
                  onPress={() => choose(index)}
                  accessibilityRole="button"
                >
                  <Text className="flex-1 text-[19px] font-bold leading-6 text-white">{option}</Text>
                  {revealed && isAnswer ? (
                    <FontAwesome5 name="check" size={14} color="#1DB954" />
                  ) : revealed && index === picked ? (
                    <FontAwesome5 name="times" size={14} color="#ef4444" />
                  ) : null}
                </Pressable>
              );
            })}
          </ScrollView>

          <View className="px-4">
            <Pressable
              className={`items-center py-4 active:opacity-90 ${
                picked === null ? "bg-[#222222]" : "bg-white"
              }`}
              disabled={picked === null}
              onPress={next}
              accessibilityRole="button"
            >
              <Text
                className={`text-[17px] font-bold ${picked === null ? "text-[#666666]" : "text-black"}`}
              >
                {roundIndex + 1 === rounds.length ? "Finish" : "Next"}
              </Text>
            </Pressable>
          </View>
        </>
      ) : (
        <View className="flex-1 justify-center px-6">
          <Text className="text-center text-[11px] font-bold uppercase tracking-widest text-[#888888]">
            Finished
          </Text>
          <Text className="mt-3 text-center text-[64px] font-bold text-white">
            {score}/{rounds.length}
          </Text>
          {track ? (
            <Text className="mt-1 text-center text-[15px] text-[#888888]" numberOfLines={2}>
              {track.name} — {track.artists.join(", ")}
            </Text>
          ) : null}
          <Pressable
            className="mt-10 items-center bg-white py-4 active:opacity-90"
            onPress={() => void newGame()}
            accessibilityRole="button"
          >
            <Text className="text-[17px] font-bold text-black">Another song</Text>
          </Pressable>
          <Pressable
            className="mt-3 items-center border border-white py-4 active:opacity-80"
            onPress={() => router.back()}
            accessibilityRole="button"
          >
            <Text className="text-[17px] font-bold text-white">Done</Text>
          </Pressable>
        </View>
      )}
      <StatusBar style="light" />
    </View>
  );
}
