import { FontAwesome5 } from "@expo/vector-icons";
import { StatusBar } from "expo-status-bar";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "../components/settings/ScreenHeader";
import {
  TUTORIALS,
  TutorialModal,
  type TutorialId,
} from "../components/tutorial/Tutorial";

/** Every tutorial, to open again at any time. */
export default function TutorialScreen() {
  const insets = useSafeAreaInsets();
  const [open, setOpen] = useState<TutorialId | null>(null);
  return (
    <View className="flex-1 bg-black" style={{ paddingTop: insets.top }}>
      <ScreenHeader title="Tutorial" />
      <ScrollView
        className="flex-1 px-4"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
      >
        <Text className="mb-4 mt-2 text-[15px] leading-6 text-[#888888]">
          Each part of the app, explained in a few steps. They also show by
          themselves the first time you open that part.
        </Text>
        {(Object.keys(TUTORIALS) as TutorialId[]).map((id) => (
          <Pressable
            key={id}
            className="mb-3 flex-row items-center border border-white px-4 py-4 active:opacity-80"
            onPress={() => setOpen(id)}
            accessibilityRole="button"
          >
            <View className="flex-1 pr-3">
              <Text className="text-[17px] font-bold text-white">
                {TUTORIALS[id].name}
              </Text>
              <Text className="mt-1 text-[13px] text-[#888888]">
                {TUTORIALS[id].steps.length} steps
              </Text>
            </View>
            <FontAwesome5 name="chevron-right" size={14} color="#ffffff" />
          </Pressable>
        ))}
      </ScrollView>
      {open ? (
        <TutorialModal id={open} visible onClose={() => setOpen(null)} />
      ) : null}
      <StatusBar style="light" />
    </View>
  );
}
