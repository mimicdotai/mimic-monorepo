import { FontAwesome5 } from "@expo/vector-icons";
import { router } from "expo-router";
import { Pressable, Text, View } from "react-native";

/** Back arrow with a centred title, used by the screens opened from Settings. */
export function ScreenHeader({ title }: { title: string }) {
  return (
    <View className="flex-row items-center px-4 py-3">
      <Pressable
        className="h-10 w-10 items-center justify-center active:opacity-70"
        onPress={() => router.back()}
        accessibilityRole="button"
        accessibilityLabel="Back"
      >
        <FontAwesome5 name="arrow-left" size={20} color="#ffffff" />
      </Pressable>
      <Text className="flex-1 text-center text-[19px] font-bold text-white">{title}</Text>
      <View className="h-10 w-10" />
    </View>
  );
}

export function SectionLabel({ children, hint }: { children: string; hint?: string }) {
  return (
    <View className="mb-2 mt-6">
      <Text className="text-[11px] font-bold uppercase tracking-widest text-[#888888]">
        {children}
      </Text>
      {hint ? <Text className="mt-1 text-[13px] text-[#777777]">{hint}</Text> : null}
    </View>
  );
}
