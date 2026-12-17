import { FontAwesome5 } from "@expo/vector-icons";
import { ImageManipulator, SaveFormat } from "expo-image-manipulator";
import * as ImagePicker from "expo-image-picker";
import { router, useLocalSearchParams } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { OnboardingProgress } from "../components/onboarding/OnboardingProgress";
import { ApiError } from "../lib/api/client";
import {
  allowYouTubePlaylists,
  exportGeneratedPlaylist,
  fetchGeneratorOptions,
  generatePlaylist,
  saveGeneratedPlaylist,
  uploadPlaylistCover,
  type GeneratedPlaylist,
  type GeneratorOptions,
  type PlaylistExport,
} from "../lib/api/playlists";
import { saveJpegPicture } from "../lib/media/gallery";
import { useMusicService, type MusicService } from "../lib/music/service";
import { setSelectedPlaylistId } from "../lib/onboarding/preferences";

const SONG_STEP = 5;
// Wide enough to look sharp as a cover, small enough to send quickly.
const COVER_WIDTH = 600;

type CoverKind = "art" | "upload";

const SERVICE_NAMES: Record<MusicService, string> = {
  spotify: "Spotify",
  apple_music: "Apple Music",
  youtube_music: "YouTube Music",
};

/** Tell the person how the copy to their music service went, then carry on. */
function reportExport(outcome: PlaylistExport, onDone: () => void, coverNote = "") {
  const service = SERVICE_NAMES[outcome.service];
  let title = `Saved to ${service}`;
  let message = `The playlist is in Mimic and in your ${service} library.`;
  if (outcome.status === "saved" && outcome.added < outcome.total) {
    message = `${outcome.added} of ${outcome.total} songs could be added to ${service}. All of them are in Mimic.`;
  } else if (outcome.status === "limit") {
    title = "Saved in Mimic only";
    message = `${service} does not take more playlists from Mimic today. Your playlist is in Mimic.`;
  } else if (outcome.status === "needs_permission") {
    title = "Saved in Mimic only";
    message = `Mimic is not allowed to add playlists to ${service}. Sign out and in again to allow it. Your playlist is in Mimic.`;
  } else if (outcome.status === "failed") {
    title = "Saved in Mimic only";
    message = `${service} could not take the playlist right now. Your playlist is in Mimic.`;
  }
  Alert.alert(title, `${message}${coverNote ? `\n\n${coverNote}` : ""}`, [{ text: "OK", onPress: onDone }], {
    cancelable: false,
  });
}

/** Apple Music takes no cover from other apps, so the picture goes to the phone's photos. */
const COVER_SAVED_NOTE =
  "The cover is in your photos. To use it, open the playlist in Apple Music, tap the three dots, then Edit, then the cover.";
const COVER_DENIED_NOTE = "The cover was not saved because Mimic may not add to your photos.";
const COVER_FAILED_NOTE = "The cover could not be saved to your photos.";

async function downloadCover(uri: string | null): Promise<string> {
  if (!uri) {
    return COVER_FAILED_NOTE;
  }
  try {
    return (await saveJpegPicture(uri)) === "saved" ? COVER_SAVED_NOTE : COVER_DENIED_NOTE;
  } catch {
    return COVER_FAILED_NOTE;
  }
}

function goHome() {
  router.replace("/(home)");
}

/** Back to where the person came from; home when this screen was opened in place of another. */
function leave() {
  if (router.canGoBack()) {
    router.back();
  } else {
    goHome();
  }
}

function newSeed(): number {
  return Math.floor(Math.random() * 1_000_000_000);
}

function SectionTitle({ children }: { children: string }) {
  return <Text className="mb-3 mt-7 text-[17px] font-bold text-white">{children}</Text>;
}

/** A row of equal boxes where exactly one is picked. */
function Choice<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <View className="flex-row">
      {options.map((option, index) => {
        const isPicked = option.value === value;
        return (
          <Pressable
            key={option.value}
            className={`flex-1 items-center border py-3 active:opacity-80 ${index > 0 ? "ml-2" : ""} ${
              isPicked ? "border-white bg-white" : "border-[#333333]"
            }`}
            onPress={() => onChange(option.value)}
            accessibilityRole="button"
            accessibilityState={{ selected: isPicked }}
          >
            <Text className={`text-[15px] font-bold ${isPicked ? "text-black" : "text-white"}`}>
              {option.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** Ask Mimic to build a playlist: pick tags, level, length and a cover, then look it over. */
export default function GeneratePlaylistScreen() {
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ onboarding?: string }>();
  const isOnboarding = params.onboarding === "1";

  const [options, setOptions] = useState<GeneratorOptions | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [level, setLevel] = useState("new");
  const [count, setCount] = useState(15);
  const [coverKind, setCoverKind] = useState<CoverKind>("art");
  const [coverLanguage, setCoverLanguage] = useState<string | null>(null);
  const [upload, setUpload] = useState<{ coverId: string; uri: string } | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [result, setResult] = useState<GeneratedPlaylist | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [alsoSave, setAlsoSave] = useState(false);
  const [saveCover, setSaveCover] = useState(false);
  const musicService = useMusicService();
  const serviceName = SERVICE_NAMES[musicService];

  useEffect(() => {
    let cancelled = false;
    fetchGeneratorOptions()
      .then((data) => {
        if (cancelled) {
          return;
        }
        setOptions(data);
        setCount(data.default_songs);
        setLevel(data.levels[0]?.value ?? "new");
        setCoverLanguage(data.covers[0]?.language ?? null);
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }
        Alert.alert(
          "Could not load",
          "Making a playlist is not available right now. Please try again later.",
        );
        leave();
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const toggleTag = useCallback((tag: string) => {
    setPicked((current) =>
      current.includes(tag) ? current.filter((item) => item !== tag) : [...current, tag],
    );
  }, []);

  const generate = useCallback(async () => {
    if (isGenerating) {
      return;
    }
    setIsGenerating(true);
    try {
      setResult(await generatePlaylist({ tags: picked, level, count, seed: newSeed() }));
    } catch (error) {
      Alert.alert(
        "Could not make the playlist",
        error instanceof ApiError && error.status === 404
          ? error.message.startsWith("Still looking")
            ? `Mimic is still looking for songs in this language. Please try again in a minute.\n\n${error.message}`
            : `Mimic could not find songs with lyrics in this language.\n\n${error.message}`
          : "Something went wrong. Please try again.",
      );
    } finally {
      setIsGenerating(false);
    }
  }, [count, isGenerating, level, picked]);

  const pickPhoto = useCallback(async () => {
    if (isUploading) {
      return;
    }
    try {
      const chosen = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        allowsEditing: true,
        aspect: [1, 1],
        quality: 1,
      });
      if (chosen.canceled || !chosen.assets?.length) {
        return;
      }
      setIsUploading(true);
      const image = await ImageManipulator.manipulate(chosen.assets[0].uri)
        .resize({ width: COVER_WIDTH })
        .renderAsync();
      const saved = await image.saveAsync({ format: SaveFormat.JPEG, compress: 0.7, base64: true });
      if (!saved.base64) {
        throw new Error("The picture could not be read");
      }
      const cover = await uploadPlaylistCover(saved.base64);
      setUpload({ coverId: cover.cover_id, uri: saved.uri });
    } catch {
      Alert.alert("Could not use that picture", "Please try another one.");
    } finally {
      setIsUploading(false);
    }
  }, [isUploading]);

  const save = useCallback(async () => {
    if (!result || isSaving) {
      return;
    }
    setIsSaving(true);
    try {
      const useUpload = coverKind === "upload" && upload !== null;
      const saved = await saveGeneratedPlaylist({
        track_ids: result.tracks.map((track) => track.spotify_track_id),
        tags: picked,
        cover_id: useUpload ? upload.coverId : null,
        cover_language: useUpload ? null : coverLanguage,
        also_save_to_service: alsoSave,
      });
      // Home opens on the playlist that was just made.
      await setSelectedPlaylistId(saved.playlist.id);
      const artCover =
        options?.covers.find((cover) => cover.language === coverLanguage)?.image_url ?? null;
      const coverNote =
        saveCover && musicService === "apple_music"
          ? await downloadCover(useUpload ? upload.uri : artCover)
          : "";
      const outcome = saved.export;
      if (!outcome) {
        if (coverNote) {
          Alert.alert("Added to Mimic", coverNote, [{ text: "OK", onPress: goHome }], {
            cancelable: false,
          });
        } else {
          goHome();
        }
        return;
      }
      if (outcome.status !== "needs_permission" || outcome.service !== "youtube_music") {
        reportExport(outcome, goHome, coverNote);
        return;
      }
      // Google asks once, on its own page, before Mimic may add playlists.
      const allowAndExport = async () => {
        setIsSaving(true);
        try {
          const answer = await allowYouTubePlaylists();
          if (answer.type === "granted") {
            reportExport(await exportGeneratedPlaylist(saved.playlist.id), goHome);
            return;
          }
          Alert.alert(
            "Saved in Mimic only",
            answer.type === "error"
              ? `${answer.message} Your playlist is in Mimic.`
              : "Your playlist is in Mimic. It was not added to YouTube Music.",
            [{ text: "OK", onPress: goHome }],
            { cancelable: false },
          );
        } catch {
          Alert.alert(
            "Saved in Mimic only",
            "YouTube Music could not be reached. Your playlist is in Mimic.",
            [{ text: "OK", onPress: goHome }],
            { cancelable: false },
          );
        } finally {
          setIsSaving(false);
        }
      };
      Alert.alert(
        "Allow adding playlists",
        "Your playlist is in Mimic. To also put it in YouTube Music, Google will ask you to let Mimic add playlists to your account.",
        [
          { text: "Not now", style: "cancel", onPress: goHome },
          { text: "Continue", onPress: () => void allowAndExport() },
        ],
        { cancelable: false },
      );
    } catch (error) {
      Alert.alert(
        "Could not add the playlist",
        error instanceof ApiError && error.status === 400
          ? error.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setIsSaving(false);
    }
  }, [alsoSave, coverKind, coverLanguage, isSaving, musicService, options, picked, result, saveCover, upload]);

  if (!options) {
    return (
      <View className="flex-1 items-center justify-center bg-black">
        <ActivityIndicator color="#ffffff" size="large" />
        <StatusBar style="light" />
      </View>
    );
  }

  const artUrl =
    options.covers.find((cover) => cover.language === coverLanguage)?.image_url ?? null;
  const coverUri = coverKind === "upload" && upload ? upload.uri : artUrl;
  const levelHint = options.levels.find((item) => item.value === level)?.hint ?? "";

  if (result) {
    const fitsNote =
      result.searching && result.tracks.length < count
        ? `Mimic found ${result.tracks.length} songs so far and is still looking for more. Tap "Generate again" in a minute for a longer list.`
        : picked.length > 0 && result.matched < result.tracks.length
          ? `${result.matched} of ${result.tracks.length} songs fit your tags. Mimic knows ${result.pool_size} ${options.language_name} songs so far, so the rest are picked for your level.`
          : null;
    return (
      <View
        className="flex-1 bg-black"
        style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
      >
        <ScrollView
          className="flex-1 px-5"
          contentContainerClassName="pb-4 pt-4"
          showsVerticalScrollIndicator={false}
        >
          <Pressable
            className="flex-row items-center py-2 active:opacity-70"
            onPress={() => setResult(null)}
            accessibilityRole="button"
          >
            <FontAwesome5 name="chevron-left" size={13} color="#cccccc" />
            <Text className="ml-2 text-[15px] font-bold text-[#cccccc]">Change my choices</Text>
          </Pressable>
          <Text className="mt-3 text-[28px] font-bold leading-9 text-white">
            Your playlist is ready
          </Text>
          <Text className="mt-2 text-[16px] leading-6 text-[#888888]">
            Made for you. Swap it for a new mix if it does not feel right.
          </Text>

          <View className="mt-6 border border-white p-4">
            <View className="flex-row">
              {coverUri ? (
                <Image
                  source={{ uri: coverUri }}
                  className="h-[84px] w-[84px] rounded-sm"
                  resizeMode="cover"
                  accessibilityLabel="Playlist cover"
                />
              ) : (
                <View className="h-[84px] w-[84px] items-center justify-center rounded-sm bg-[#222222]">
                  <FontAwesome5 name="music" size={24} color="#888888" />
                </View>
              )}
              <View className="ml-4 flex-1">
                <Text className="text-[18px] font-bold text-white" numberOfLines={2}>
                  {result.name}
                </Text>
                <Text className="mt-1 text-[14px] leading-5 text-[#cccccc]">
                  {result.tracks.length} songs · about {result.new_words} new words
                </Text>
              </View>
            </View>
            {picked.length > 0 ? (
              <View className="mt-3 flex-row flex-wrap">
                {picked.map((tag) => (
                  <View key={tag} className="mb-2 mr-2 border border-[#555555] px-2 py-1">
                    <Text className="text-[12px] font-bold text-[#cccccc]">{tag}</Text>
                  </View>
                ))}
              </View>
            ) : null}
          </View>
          {fitsNote ? (
            <Text className="mt-3 text-[13px] leading-5 text-[#888888]">{fitsNote}</Text>
          ) : null}

          <View className="mt-3">
            {result.tracks.map((track) => (
              <View key={track.spotify_track_id} className="flex-row items-center py-2.5">
                {track.image_url ? (
                  <Image
                    source={{ uri: track.image_url }}
                    className="h-12 w-12 rounded-sm"
                    resizeMode="cover"
                  />
                ) : (
                  <View className="h-12 w-12 rounded-sm border border-[#333333] bg-[#161616]" />
                )}
                <View className="ml-4 flex-1">
                  <Text className="text-[16px] text-white" numberOfLines={1}>
                    {track.name}
                  </Text>
                  <Text className="text-[13px] text-[#888888]" numberOfLines={1}>
                    {track.artists.join(", ")}
                  </Text>
                </View>
              </View>
            ))}
          </View>
        </ScrollView>

        <View className="px-5 pb-4">
          <Pressable
            className="mb-3 flex-row items-center py-2 active:opacity-80"
            disabled={isSaving}
            onPress={() => setAlsoSave((current) => !current)}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: alsoSave }}
          >
            <View
              className={`h-6 w-6 items-center justify-center border ${
                alsoSave ? "border-white bg-white" : "border-[#888888]"
              }`}
            >
              {alsoSave ? <FontAwesome5 name="check" size={13} color="#000000" /> : null}
            </View>
            <Text className="ml-3 flex-1 text-[15px] text-white">
              Also save it to my {serviceName} library
            </Text>
          </Pressable>
          {musicService === "apple_music" ? (
            <Pressable
              className="mb-3 flex-row items-center py-2 active:opacity-80"
              disabled={isSaving}
              onPress={() => setSaveCover((current) => !current)}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: saveCover }}
            >
              <View
                className={`h-6 w-6 items-center justify-center border ${
                  saveCover ? "border-white bg-white" : "border-[#888888]"
                }`}
              >
                {saveCover ? <FontAwesome5 name="check" size={13} color="#000000" /> : null}
              </View>
              <View className="ml-3 flex-1">
                <Text className="text-[15px] text-white">Download the cover to my photos</Text>
                <Text className="mt-1 text-[13px] text-[#888888]">
                  Apple Music does not let Mimic set the cover, so you add it there yourself.
                </Text>
              </View>
            </Pressable>
          ) : null}
          <Pressable
            className="items-center bg-[#1DB954] py-4 active:opacity-90"
            disabled={isSaving || isGenerating}
            onPress={save}
            accessibilityRole="button"
          >
            {isSaving ? (
              <ActivityIndicator color="#000000" />
            ) : (
              <Text className="text-[18px] font-bold text-black">Add this playlist</Text>
            )}
          </Pressable>
          <Pressable
            className="mt-3 items-center border border-white py-4 active:opacity-80"
            disabled={isSaving || isGenerating}
            onPress={generate}
            accessibilityRole="button"
          >
            {isGenerating ? (
              <ActivityIndicator color="#ffffff" />
            ) : (
              <Text className="text-[18px] font-bold text-white">Generate again</Text>
            )}
          </Pressable>
        </View>
        <StatusBar style="light" />
      </View>
    );
  }

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
    >
      <ScrollView
        className="flex-1 px-5"
        contentContainerClassName="pb-6 pt-4"
        showsVerticalScrollIndicator={false}
      >
        {isOnboarding ? <OnboardingProgress step={3} /> : null}
        <Pressable
          className={`flex-row items-center py-2 active:opacity-70 ${isOnboarding ? "mt-3" : ""}`}
          onPress={leave}
          accessibilityRole="button"
        >
          <FontAwesome5 name="chevron-left" size={13} color="#cccccc" />
          <Text className="ml-2 text-[15px] font-bold text-[#cccccc]">Back</Text>
        </Pressable>
        <Text className="mt-3 text-[28px] font-bold leading-9 text-white">Generate a playlist</Text>
        <Text className="mt-2 text-[16px] leading-6 text-[#888888]">
          Tell Mimic what you like. We pick {options.language_name} songs you can learn from.
        </Text>

        {options.tag_groups.map((group) => (
          <View key={group.name}>
            <SectionTitle>{group.name}</SectionTitle>
            <View className="flex-row flex-wrap">
              {group.tags.map((tag) => {
                const isPicked = picked.includes(tag);
                return (
                  <Pressable
                    key={tag}
                    className={`mb-2 mr-2 min-h-[44px] justify-center border px-4 active:opacity-80 ${
                      isPicked ? "border-white bg-white" : "border-[#333333]"
                    }`}
                    onPress={() => toggleTag(tag)}
                    accessibilityRole="button"
                    accessibilityState={{ selected: isPicked }}
                  >
                    <Text
                      className={`text-[15px] font-bold ${isPicked ? "text-black" : "text-white"}`}
                    >
                      {tag}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ))}

        <SectionTitle>{`Your ${options.language_name}`}</SectionTitle>
        <Choice
          options={options.levels.map((item) => ({ value: item.value, label: item.label }))}
          value={level}
          onChange={setLevel}
        />
        <Text className="mt-2 text-[13px] leading-5 text-[#888888]">{levelHint}</Text>

        <View className="mt-7 flex-row items-center justify-between">
          <Text className="text-[17px] font-bold text-white">Number of songs</Text>
          <View className="flex-row items-center">
            <Pressable
              className="h-11 w-11 items-center justify-center border border-[#333333] active:opacity-70"
              disabled={count <= options.min_songs}
              onPress={() => setCount((value) => Math.max(options.min_songs, value - SONG_STEP))}
              accessibilityRole="button"
              accessibilityLabel="Fewer songs"
            >
              <FontAwesome5
                name="minus"
                size={13}
                color={count <= options.min_songs ? "#555555" : "#ffffff"}
              />
            </Pressable>
            <Text className="w-14 text-center text-[17px] font-bold text-white">{count}</Text>
            <Pressable
              className="h-11 w-11 items-center justify-center border border-[#333333] active:opacity-70"
              disabled={count >= options.max_songs}
              onPress={() => setCount((value) => Math.min(options.max_songs, value + SONG_STEP))}
              accessibilityRole="button"
              accessibilityLabel="More songs"
            >
              <FontAwesome5
                name="plus"
                size={13}
                color={count >= options.max_songs ? "#555555" : "#ffffff"}
              />
            </Pressable>
          </View>
        </View>

        <SectionTitle>Playlist cover</SectionTitle>
        <Choice<CoverKind>
          options={[
            { value: "art", label: "Mimic art" },
            { value: "upload", label: "Upload my own" },
          ]}
          value={coverKind}
          onChange={setCoverKind}
        />
        {coverKind === "art" ? (
          <>
            <View className="-mr-2 mt-3 flex-row flex-wrap">
              {options.covers.map((cover) => {
                const isPicked = cover.language === coverLanguage;
                return (
                  <View key={cover.language} className="mb-2 w-1/3 pr-2">
                    <Pressable
                      className={`border-2 active:opacity-80 ${
                        isPicked ? "border-[#1DB954]" : "border-transparent"
                      }`}
                      onPress={() => setCoverLanguage(cover.language)}
                      accessibilityRole="button"
                      accessibilityLabel={`Cover ${cover.language.toUpperCase()}`}
                      accessibilityState={{ selected: isPicked }}
                    >
                      <Image
                        source={{ uri: cover.image_url }}
                        className="aspect-square w-full bg-[#161616]"
                        style={{ opacity: isPicked ? 1 : 0.75 }}
                        resizeMode="cover"
                      />
                    </Pressable>
                  </View>
                );
              })}
            </View>
            <Text className="mt-1 text-[13px] leading-5 text-[#888888]">
              Pick one of the covers drawn for Mimic.
            </Text>
          </>
        ) : (
          <View className="mt-3 flex-row items-center">
            {upload ? (
              <Image source={{ uri: upload.uri }} className="h-24 w-24" resizeMode="cover" />
            ) : (
              <View className="h-24 w-24 items-center justify-center border border-[#333333] bg-[#161616]">
                <FontAwesome5 name="image" size={22} color="#888888" />
              </View>
            )}
            <View className="ml-4 flex-1">
              <Pressable
                className="items-center border border-white py-3 active:opacity-80"
                disabled={isUploading}
                onPress={pickPhoto}
                accessibilityRole="button"
              >
                {isUploading ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text className="text-[15px] font-bold text-white">
                    {upload ? "Choose another photo" : "Choose a photo"}
                  </Text>
                )}
              </Pressable>
              <Text className="mt-2 text-[13px] leading-5 text-[#888888]">
                A square picture from your phone works best.
              </Text>
            </View>
          </View>
        )}
      </ScrollView>

      <View className="px-5 pb-4 pt-2">
        <Pressable
          className="items-center bg-[#1DB954] py-4 active:opacity-90"
          disabled={isGenerating || isUploading}
          onPress={generate}
          accessibilityRole="button"
        >
          {isGenerating ? (
            <ActivityIndicator color="#000000" />
          ) : (
            <Text className="text-[18px] font-bold text-black">Generate playlist</Text>
          )}
        </Pressable>
        {isGenerating ? (
          <Text className="mt-2 text-center text-[13px] text-[#888888]">
            Finding songs. The first time can take up to a minute.
          </Text>
        ) : null}
      </View>
      <StatusBar style="light" />
    </View>
  );
}
