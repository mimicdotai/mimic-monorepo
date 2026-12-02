import { FontAwesome5 } from "@expo/vector-icons";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { ActivityIndicator, Alert, Image, Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader, SectionLabel } from "../../components/settings/ScreenHeader";
import {
  fetchLanguagePreference,
  updateLanguagePreference,
  useStudyLanguage,
} from "../../lib/api/languagePreference";
import {
  fetchLanguages,
  getNativeLanguageName,
  type SupportedLanguage,
} from "../../lib/api/languages";

function LanguageRow({
  name,
  nativeName,
  flagUrl,
  selected,
  disabled = false,
  note,
  onPress,
}: {
  name: string;
  nativeName: string;
  flagUrl?: string;
  selected: boolean;
  disabled?: boolean;
  note?: string;
  onPress?: () => void;
}) {
  return (
    <Pressable
      className={`mb-3 flex-row items-center border px-4 py-3 active:opacity-70 ${
        selected ? "border-[#1DB954] bg-[#0c1f14]" : "border-white"
      } ${disabled ? "opacity-50" : ""}`}
      disabled={disabled}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected, disabled }}
    >
      {flagUrl ? (
        <Image source={{ uri: flagUrl }} className="h-8 w-12 rounded-sm" resizeMode="cover" />
      ) : (
        <View className="h-8 w-12 items-center justify-center rounded-sm bg-[#222222]">
          <FontAwesome5 name="globe" size={14} color="#888888" />
        </View>
      )}
      <View className="ml-4 flex-1">
        <Text className="text-[17px] font-bold text-white">{name}</Text>
        <Text className="text-[13px] text-[#888888]">{nativeName}</Text>
      </View>
      {selected ? <FontAwesome5 name="check" size={16} color="#1DB954" /> : null}
      {note ? <Text className="text-[12px] font-bold text-[#888888]">{note}</Text> : null}
    </Pressable>
  );
}

export default function LanguagesScreen() {
  const insets = useSafeAreaInsets();
  const studyLanguage = useStudyLanguage();
  const [languages, setLanguages] = useState<SupportedLanguage[] | null>(null);
  const [savingCode, setSavingCode] = useState<string | null>(null);

  useEffect(() => {
    fetchLanguages()
      .then(setLanguages)
      .catch(() => setLanguages([]));
    fetchLanguagePreference().catch(() => {});
  }, []);

  const handleSelect = async (code: string) => {
    if (code === studyLanguage || savingCode) {
      return;
    }
    setSavingCode(code);
    try {
      await updateLanguagePreference(code);
    } catch {
      Alert.alert("Could not switch", "Your language was not changed. Please try again.");
    } finally {
      setSavingCode(null);
    }
  };

  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Languages" />
      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
        showsVerticalScrollIndicator={false}
      >
        <SectionLabel hint="Tap a language to make it active. The whole app switches.">
          I'm learning
        </SectionLabel>
        {languages === null ? (
          <View className="items-center py-10">
            <ActivityIndicator color="#ffffff" />
          </View>
        ) : (
          languages.map((language) => (
            <LanguageRow
              key={language.code}
              name={language.name}
              nativeName={getNativeLanguageName(language.code)}
              flagUrl={language.flag_url}
              selected={(savingCode ?? studyLanguage) === language.code}
              onPress={() => handleSelect(language.code)}
            />
          ))
        )}

        <SectionLabel hint="Translations and meanings are shown in this language.">
          I speak
        </SectionLabel>
        <LanguageRow
          name="English"
          nativeName="English"
          flagUrl="https://flagcdn.com/w160/gb.png"
          selected
        />
        <LanguageRow
          name="Spanish"
          nativeName="Español"
          flagUrl="https://flagcdn.com/w160/es.png"
          selected={false}
          disabled
          note="Coming soon"
        />
      </ScrollView>
      <StatusBar style="light" />
    </View>
  );
}
