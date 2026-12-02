import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text, View } from "react-native";

import { formatTimestamp, pauseSpotify, playLineClip } from "../../lib/spotify/playMoment";
import { useLineLoop } from "../../lib/spotify/useLineLoop";

type LineClipControlsProps = {
  spotifyTrackId: string;
  /** When the lyric line starts and (if known) ends, in ms. */
  startMs: number;
  endMs: number | null;
};

/**
 * Hear a card's lyric line in the real song: play it once, repeat it three times, or pause.
 * Each play stops by itself when the line is over.
 */
export function LineClipControls({ spotifyTrackId, startMs, endMs }: LineClipControlsProps) {
  const loop = useLineLoop(spotifyTrackId);
  const isLooping = loop.loopingStartMs === startMs;
  const button =
    "h-12 flex-row items-center justify-center border px-4 active:opacity-80";

  return (
    <View className="mt-6 w-full">
      <View className="flex-row">
        <Pressable
          className={`${button} flex-1 border-[#1DB954]`}
          onPress={() => {
            loop.stopLoop();
            void playLineClip(spotifyTrackId, startMs, endMs);
          }}
          accessibilityRole="button"
          accessibilityLabel={`Play the line from ${formatTimestamp(startMs)}`}
        >
          <FontAwesome5 name="play" size={11} color="#1DB954" />
          <Text className="ml-3 text-[14px] font-bold text-[#1DB954]" numberOfLines={1}>
            Play line {formatTimestamp(startMs)}
          </Text>
        </Pressable>
        <Pressable
          className={`${button} ml-2 border-[#1DB954] ${isLooping ? "bg-[#1DB954]" : ""}`}
          onPress={() =>
            isLooping ? loop.stopLoop() : void loop.startLoop(startMs, endMs)
          }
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
      <Pressable
        className={`${button} mt-2 border-[#555555]`}
        onPress={() => {
          loop.stopLoop();
          void pauseSpotify();
        }}
        accessibilityRole="button"
      >
        <FontAwesome5 name="pause" size={11} color="#cccccc" />
        <Text className="ml-3 text-[14px] font-bold text-[#cccccc]">Pause Spotify</Text>
      </Pressable>
    </View>
  );
}
