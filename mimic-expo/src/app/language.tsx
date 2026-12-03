import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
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

import {
  fetchLanguages,
  getNativeLanguageName,
  type SupportedLanguage,
} from "../lib/api/languages";
import { fetchLanguagePreference, updateLanguagePreference } from "../lib/api/languagePreference";
import { ApiError } from "../lib/api/client";
import { getAccessToken } from "../lib/auth/token";
import { OnboardingProgress } from "../components/onboarding/OnboardingProgress";

function LanguageOption({
  language,
  isSelected,
  onSelect,
}: {
  language: SupportedLanguage;
  isSelected: boolean;
  onSelect: () => void;
}) {
  return (
    <Pressable
      className={`mb-3 flex-row items-center border px-4 py-3 active:opacity-80 ${
        isSelected ? "border-[#1DB954] bg-[#0c1f14]" : "border-white"
      }`}
      onPress={onSelect}
      accessibilityRole="radio"
      accessibilityState={{ selected: isSelected }}
    >
      <Image
        source={{ uri: language.flag_url }}
        className="h-8 w-12 rounded-sm"
        resizeMode="cover"
        accessibilityLabel={`${language.name} flag`}
      />
      <View className="ml-4 flex-1">
        <Text className="text-[17px] font-bold text-white">{language.name}</Text>
        <Text className="mt-0.5 text-[13px] text-[#888888]">
          {getNativeLanguageName(language.code)}
        </Text>
      </View>
      {isSelected ? <FontAwesome5 name="check" size={16} color="#1DB954" /> : null}
    </Pressable>
  );
}

export default function LanguageScreen() {
  const insets = useSafeAreaInsets();
  const [languages, setLanguages] = useState<SupportedLanguage[]>([]);
  const [selectedCode, setSelectedCode] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isContinuing, setIsContinuing] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      const token = await getAccessToken();
      if (!token) {
        router.replace("/login");
        return;
      }

      try {
        const [data, preference] = await Promise.all([
          fetchLanguages(),
          fetchLanguagePreference(),
        ]);

        if (!cancelled) {
          setLanguages(data);
          setSelectedCode(preference.language);
          setLoadError(null);
        }
      } catch (error) {
        if (!cancelled) {
          if (error instanceof ApiError && error.status === 401) {
            router.replace("/login");
            return;
          }

          setLoadError("Could not load languages. Please try again.");
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    load();

    return () => {
      cancelled = true;
    };
  }, []);

  const handleContinue = useCallback(async () => {
    if (!selectedCode || isContinuing) {
      return;
    }

    setIsContinuing(true);

    try {
      await updateLanguagePreference(selectedCode);
      // Next onboarding step; it forwards to the app when there is nothing to suggest.
      router.replace({ pathname: "/starter-playlist", params: { onboarding: "1" } });
    } catch (error) {
      if (error instanceof ApiError && error.status === 400) {
        Alert.alert("Invalid language", "Please choose a supported language.");
        return;
      }

      Alert.alert("Save failed", "Could not save your language preference.");
    } finally {
      setIsContinuing(false);
    }
  }, [isContinuing, selectedCode]);

  const canContinue = selectedCode !== null && !isContinuing;

  return (
    <View
      className="flex-1 bg-black"
      style={{ paddingTop: insets.top, paddingBottom: insets.bottom }}
    >
      <View className="flex-1 px-6 pt-6">
        <OnboardingProgress step={2} />
        <Text className="mt-6 text-[28px] font-bold leading-9 text-white">
          What do you want to learn?
        </Text>
        <Text className="mt-2 text-[16px] leading-6 text-[#888888]">
          Pick one to start. You can add or switch languages any time.
        </Text>

        {isLoading ? (
          <View className="flex-1 items-center justify-center">
            <ActivityIndicator color="#ffffff" size="large" />
          </View>
        ) : loadError ? (
          <View className="flex-1 items-center justify-center">
            <Text className="mb-4 text-center text-[16px] text-[#888888]">
              {loadError}
            </Text>
            <Pressable
              className="border border-white px-6 py-3 active:opacity-90"
              onPress={() => {
                setIsLoading(true);
                setLoadError(null);
                fetchLanguages()
                  .then(setLanguages)
                  .catch(() =>
                    setLoadError("Could not load languages. Please try again."),
                  )
                  .finally(() => setIsLoading(false));
              }}
            >
              <Text className="text-[16px] font-bold text-white">Retry</Text>
            </Pressable>
          </View>
        ) : (
          <ScrollView
            className="mt-6 flex-1"
            contentContainerClassName="pb-4"
            showsVerticalScrollIndicator={false}
          >
            {languages.map((language) => (
              <LanguageOption
                key={language.code}
                language={language}
                isSelected={selectedCode === language.code}
                onSelect={() => setSelectedCode(language.code)}
              />
            ))}
          </ScrollView>
        )}
      </View>

      <View className="px-6 pb-6">
        <Pressable
          className={`items-center py-4 active:opacity-90 ${
            canContinue ? "bg-white" : "bg-[#222222]"
          }`}
          disabled={!canContinue}
          onPress={handleContinue}
        >
          {isContinuing ? (
            <ActivityIndicator color={canContinue ? "#000000" : "#666666"} />
          ) : (
            <Text
              className={`text-[17px] font-bold ${
                canContinue ? "text-black" : "text-[#666666]"
              }`}
            >
              Continue
            </Text>
          )}
        </Pressable>
      </View>

      <StatusBar style="light" />
    </View>
  );
}
