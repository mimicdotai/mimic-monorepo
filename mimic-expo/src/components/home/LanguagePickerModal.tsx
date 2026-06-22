import { FontAwesome5 } from "@expo/vector-icons";
import {
  Image,
  Modal,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";

import {
  getNativeLanguageName,
  type SupportedLanguage,
} from "../../lib/api/languages";

type LanguagePickerModalProps = {
  visible: boolean;
  languages: SupportedLanguage[];
  selectedCode: string | null;
  onClose: () => void;
  onSelect: (code: string) => void;
};

export function LanguagePickerModal({
  visible,
  languages,
  selectedCode,
  onClose,
  onSelect,
}: LanguagePickerModalProps) {
  return (
    <Modal
      animationType="slide"
      transparent
      visible={visible}
      onRequestClose={onClose}
    >
      <Pressable className="flex-1 justify-end bg-black/70" onPress={onClose}>
        <Pressable
          className="border border-[#333333] bg-black px-6 pb-8 pt-6"
          onPress={(event) => event.stopPropagation()}
        >
          <View className="mb-6 flex-row items-center justify-between">
            <Text className="text-[22px] font-bold text-white">I'm learning</Text>
            <Pressable className="p-2 active:opacity-70" onPress={onClose}>
              <FontAwesome5 name="times" size={18} color="#ffffff" />
            </Pressable>
          </View>

          <ScrollView className="max-h-80">
            {languages.map((language) => {
              const isSelected = language.code === selectedCode;

              return (
                <Pressable
                  key={language.code}
                  className={`mb-3 border px-4 py-4 active:opacity-90 ${
                    isSelected ? "border-[#1DB954]" : "border-[#333333]"
                  }`}
                  onPress={() => {
                    onSelect(language.code);
                    onClose();
                  }}
                >
                  <View className="flex-row items-center">
                    <Image
                      source={{ uri: language.flag_url }}
                      className="mr-3 h-8 w-10"
                      resizeMode="cover"
                    />
                    <View className="flex-1">
                      <Text className="text-[17px] font-bold text-white">
                        {language.name} {getNativeLanguageName(language.code)}
                      </Text>
                    </View>
                    {isSelected ? (
                      <FontAwesome5 name="check" size={18} color="#1DB954" />
                    ) : null}
                  </View>
                </Pressable>
              );
            })}
          </ScrollView>

          <Pressable className="mt-4 items-center py-3 active:opacity-70">
            <Text className="text-[16px] font-bold text-white">
              + Manage languages
            </Text>
          </Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}
