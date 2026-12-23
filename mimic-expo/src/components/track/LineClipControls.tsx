import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text, View } from "react-native";

import {
  formatTimestamp,
  pauseSpotify,
  playLineClip,
  useLinePlaying,
  type SpokenLine,
} from "../../lib/spotify/playMoment";
import { useLineLoop } from "../../lib/spotify/useLineLoop";

type LineClipControlsProps = {
  spotifyTrackId: string;
  /** When the lyric line starts and (if known) ends, in ms. */
  startMs: number;
  endMs: number | null;
  /** The line itself, read aloud when the song cannot be played inside the app. */
  spoken?: SpokenLine;
};

/**
 * Hear a card's lyric line in the real song: play it once or repeat it three times.
 * Each play stops by itself when the line is over.
 */
export function LineClipControls({ spotifyTrackId, startMs, endMs, spoken }: LineClipControlsProps) {
  const loop = useLineLoop(spotifyTrackId);
  const isLooping = loop.loopingStartMs === startMs;
  const isPlaying = useLinePlaying(spotifyTrackId, startMs) && !isLooping;
  const button =
    "h-12 flex-row items-center justify-center border px-4 active:opacity-80";

  return (
    <View className="mt-6 w-full">
      <View className="flex-row">
        <Pressable
          className={`${button} flex-1 border-[#1DB954]`}
          onPress={() => {
            loop.stopLoop();
            if (isPlaying) {
              void pauseSpotify();
              return;
            }
            void playLineClip(spotifyTrackId, startMs, endMs, spoken);
          }}
          accessibilityRole="button"
          accessibilityLabel={
            isPlaying ? "Pause the line" : `Play the line from ${formatTimestamp(startMs)}`
          }
        >
          <FontAwesome5 name={isPlaying ? "pause" : "play"} size={11} color="#1DB954" />
          <Text className="ml-3 text-[14px] font-bold text-[#1DB954]" numberOfLines={1}>
            {isPlaying ? "Pause" : `Play line ${formatTimestamp(startMs)}`}
          </Text>
        </Pressable>
        <Pressable
          className={`${button} ml-2 border-[#1DB954] ${isLooping ? "bg-[#1DB954]" : ""}`}
          onPress={() => {
            if (isLooping) {
              // Stopping the repeat also stops the music.
              loop.stopLoop();
              void pauseSpotify();
            } else {
              void loop.startLoop(startMs, endMs);
            }
          }}
          accessibilityRole="button"
          accessibilityLabel={isLooping ? "Stop repeating" : "Repeat the line three times"}
        >
          <FontAwesome5
            name={isLooping ? "stop" : "redo"}
            size={11}
            color={isLooping ? "#000000" : "#1DB954"}
          />
          <Text
            className={`ml-2 text-[14px] font-bold ${
              isLooping ? "text-black" : "text-[#1DB954]"
            }`}
          >
            {isLooping ? `${loop.round}/${loop.repeats}` : `Loop ×${loop.repeats}`}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}
