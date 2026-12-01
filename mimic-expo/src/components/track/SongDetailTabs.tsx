import { FontAwesome5 } from "@expo/vector-icons";
import { Pressable, Text, View } from "react-native";

export type SongDetailTab = "meaning" | "lyrics" | "flashcards";

const TABS: { id: SongDetailTab; label: string }[] = [
  { id: "lyrics", label: "Lyrics" },
  { id: "meaning", label: "Meaning" },
  { id: "flashcards", label: "Flash cards" },
];

type SongDetailTabsProps = {
  activeTab: SongDetailTab;
  onTabChange: (tab: SongDetailTab) => void;
};

export function SongDetailTabs({ activeTab, onTabChange }: SongDetailTabsProps) {
  return (
    <View className="flex-row border border-white">
      {TABS.map((tab) => {
        const isActive = tab.id === activeTab;

        return (
          <Pressable
            key={tab.id}
            className={`flex-1 items-center py-3 active:opacity-80 ${
              isActive ? "bg-white" : "bg-black"
            }`}
            onPress={() => onTabChange(tab.id)}
          >
            <Text
              className={`text-[14px] font-bold ${
                isActive ? "text-black" : "text-white"
              }`}
            >
              {tab.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}
