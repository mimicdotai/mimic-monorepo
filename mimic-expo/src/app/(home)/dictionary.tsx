import { FontAwesome5 } from "@expo/vector-icons";
import { router, useFocusEffect } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useCallback, useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { SentenceBuilder } from "../../components/practice/SentenceBuilder";
import { ApiError } from "../../lib/api/client";
import {
  fetchDictionary,
  type Dictionary,
  type DictionaryWord,
} from "../../lib/api/dictionary";
import { useStudyLanguage } from "../../lib/api/languagePreference";
import { FirstTimeTutorial } from "../../components/tutorial/Tutorial";

type Filter = "all" | "new" | "saved";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All words" },
  { key: "new", label: "New to me" },
  { key: "saved", label: "Saved" },
];

type RankedWord = DictionaryWord & { rank: number };

function songCount(songs: number): string {
  return songs === 1 ? "1 song" : `${songs} songs`;
}

/** The words sung most across your songs, each leading to where it is sung. */
const VIEWS = [
  { id: "dictionary", label: "Dictionary" },
  { id: "sentences", label: "Sentence builder" },
] as const;

export default function DictionaryScreen() {
  const insets = useSafeAreaInsets();
  // The tab holds two things to swap between: the dictionary and the sentence builder.
  const [view, setView] = useState<(typeof VIEWS)[number]["id"]>("dictionary");
  const [sentencesOpened, setSentencesOpened] = useState(false);
  const studyLanguage = useStudyLanguage();
  const [dictionary, setDictionary] = useState<Dictionary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      setDictionary(await fetchDictionary(studyLanguage));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/login");
        return;
      }
      setLoadError("Could not load the dictionary.");
    } finally {
      setIsLoading(false);
    }
  }, [studyLanguage]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  const words = useMemo<RankedWord[]>(() => {
    const ranked = (dictionary?.words ?? []).map((word, index) => ({
      ...word,
      rank: index + 1,
    }));
    const wanted = search.trim().toLowerCase();
    return ranked.filter((word) => {
      if (filter === "new" && word.saved) {
        return false;
      }
      if (filter === "saved" && !word.saved) {
        return false;
      }
      if (!wanted) {
        return true;
      }
      return [word.word, word.romanization, word.meaning].some((text) =>
        (text ?? "").toLowerCase().includes(wanted),
      );
    });
  }, [dictionary, filter, search]);

  const openWord = useCallback(
    (word: DictionaryWord) => {
      router.push({
        pathname: "/dictionary/word",
        params: { word: word.word, language: dictionary?.language ?? "" },
      });
    },
    [dictionary?.language],
  );

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <View className="mx-4 mt-4 flex-row border border-white">
        {VIEWS.map((item) => {
          const isActive = item.id === view;
          return (
            <Pressable
              key={item.id}
              className={`flex-1 items-center py-3 active:opacity-80 ${isActive ? "bg-white" : "bg-black"}`}
              onPress={() => {
                setView(item.id);
                if (item.id === "sentences") {
                  setSentencesOpened(true);
                }
              }}
              accessibilityRole="button"
              accessibilityState={{ selected: isActive }}
            >
              <Text
                className={`text-[14px] font-bold ${isActive ? "text-black" : "text-white"}`}
              >
                {item.label}
              </Text>
            </Pressable>
          );
        })}
      </View>

      {/* Made the first time it is opened, then kept, so what was typed stays when swapping. */}
      {sentencesOpened ? (
        <View
          className="mt-2 flex-1"
          style={{ display: view === "sentences" ? "flex" : "none" }}
        >
          <SentenceBuilder />
        </View>
      ) : null}

      <View
        className="flex-1"
        style={{ display: view === "dictionary" ? "flex" : "none" }}
      >
        <View className="mx-4 mt-4">
          <Text className="text-[24px] font-bold text-white">Dictionary</Text>
          <Text className="mt-1 text-[13px] text-[#888888]">
            {dictionary && dictionary.total_songs > 0
              ? `The words sung most in your ${songCount(dictionary.total_songs)}`
              : "The words sung most in your songs"}
          </Text>
        </View>

        <View className="mx-4 mt-4 h-12 flex-row items-center border border-[#333333] px-3">
          <FontAwesome5 name="search" size={14} color="#888888" />
          <TextInput
            className="ml-3 flex-1 text-[16px] text-white"
            value={search}
            onChangeText={setSearch}
            placeholder="Search a word or meaning"
            placeholderTextColor="#666666"
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="search"
          />
          {search ? (
            <Pressable
              className="h-10 w-8 items-center justify-center active:opacity-70"
              onPress={() => setSearch("")}
              accessibilityRole="button"
              accessibilityLabel="Clear search"
            >
              <FontAwesome5 name="times" size={14} color="#888888" />
            </Pressable>
          ) : null}
        </View>

        <View className="mx-4 mt-3 flex-row">
          {FILTERS.map((item, index) => {
            const active = filter === item.key;
            return (
              <Pressable
                key={item.key}
                className={`h-10 flex-1 items-center justify-center border active:opacity-80 ${
                  active ? "border-white bg-white" : "border-[#333333]"
                } ${index > 0 ? "ml-2" : ""}`}
                onPress={() => setFilter(item.key)}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
              >
                <Text
                  className={`text-[13px] font-bold ${active ? "text-black" : "text-white"}`}
                >
                  {item.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {isLoading ? (
          <View className="flex-1 items-center justify-center">
            <ActivityIndicator color="#ffffff" size="large" />
          </View>
        ) : loadError ? (
          <View className="flex-1 items-center justify-center px-6">
            <Text className="mb-4 text-center text-[16px] text-[#888888]">
              {loadError}
            </Text>
            <Pressable
              className="border border-white px-6 py-3 active:opacity-80"
              onPress={() => {
                setIsLoading(true);
                load();
              }}
            >
              <Text className="text-[16px] font-bold text-white">Retry</Text>
            </Pressable>
          </View>
        ) : words.length === 0 ? (
          <View className="flex-1 items-center justify-center px-6">
            <FontAwesome5 name="book-open" size={28} color="#666666" />
            <Text className="mt-4 text-center text-[18px] font-bold text-white">
              {dictionary?.words.length ? "No words match" : "No words yet"}
            </Text>
            <Text className="mt-2 text-center text-[16px] leading-7 text-[#888888]">
              {dictionary?.words.length
                ? "Try another search or filter."
                : "Open a playlist in this language. Once its lyrics are loaded, the words show up here."}
            </Text>
          </View>
        ) : (
          <FlatList
            className="mt-4 flex-1 px-4"
            contentContainerClassName="pb-6"
            data={words}
            keyExtractor={(word) => word.key}
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
            initialNumToRender={14}
            renderItem={({ item }) => (
              <Pressable
                className="mb-2 flex-row items-center border border-[#333333] px-3 py-3 active:opacity-80"
                onPress={() => openWord(item)}
                accessibilityRole="button"
                accessibilityLabel={`${item.word}, in ${songCount(item.songs)}`}
              >
                <Text className="w-9 text-[13px] font-bold text-[#666666]">
                  {item.rank}
                </Text>
                <View className="flex-1 pr-3">
                  <View className="flex-row flex-wrap items-baseline">
                    <Text
                      className={`text-[20px] font-bold ${item.saved ? "text-[#1DB954]" : "text-white"}`}
                    >
                      {item.word}
                    </Text>
                    {item.romanization ? (
                      <Text className="ml-2 text-[13px] text-[#888888]">
                        {item.romanization}
                      </Text>
                    ) : null}
                  </View>
                  {item.kind || item.meaning ? (
                    <Text
                      className="mt-1 text-[14px] text-[#aaaaaa]"
                      numberOfLines={1}
                    >
                      {item.kind ? (
                        <Text className="text-[12px] font-bold uppercase text-[#888888]">
                          {item.kind}
                          {item.meaning ? "  ·  " : ""}
                        </Text>
                      ) : null}
                      {item.meaning}
                    </Text>
                  ) : null}
                </View>
                <View className="items-end">
                  <Text className="text-[13px] font-bold text-white">
                    {songCount(item.songs)}
                  </Text>
                  {item.saved ? (
                    <Text className="mt-1 text-[11px] font-bold text-[#1DB954]">
                      Saved
                    </Text>
                  ) : null}
                </View>
                <FontAwesome5
                  name="chevron-right"
                  size={12}
                  color="#666666"
                  style={{ marginLeft: 10 }}
                />
              </Pressable>
            )}
          />
        )}
      </View>

      <FirstTimeTutorial id="dictionary" />
      <StatusBar style="light" />
    </View>
  );
}
