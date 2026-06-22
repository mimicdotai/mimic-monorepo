import { Modal, Pressable, Text, View } from "react-native";

import type { Flashcard } from "../../lib/api/flashcards";

type FlashcardPreviewModalProps = {
  card: Flashcard | null;
  visible: boolean;
  onClose: () => void;
};

export function FlashcardPreviewModal({
  card,
  visible,
  onClose,
}: FlashcardPreviewModalProps) {
  if (!card) {
    return null;
  }

  const readingLabel = card.reading ? `(${card.reading})` : "";
  const isPhrase = card.selection_type === "verse";

  return (
    <Modal
      animationType="fade"
      transparent
      visible={visible}
      onRequestClose={onClose}
    >
      <Pressable
        className="flex-1 items-center justify-center bg-black/80 px-6"
        onPress={onClose}
      >
        <Pressable
          className="w-full border border-[#333333] bg-black px-5 py-6"
          onPress={(event) => event.stopPropagation()}
        >
          <Text className="mb-4 text-[11px] font-bold text-[#888888]">FRONT</Text>
          <Text
            className={`text-center font-bold text-white ${
              isPhrase ? "text-[22px] leading-8" : "text-[32px]"
            }`}
          >
            {card.front_word}
          </Text>
          {!isPhrase && readingLabel ? (
            <Text className="mt-2 text-center text-[16px] text-[#888888]">
              {readingLabel}
            </Text>
          ) : null}

          <View className="my-6 h-px bg-[#333333]" />

          <Text className="mb-4 text-[11px] font-bold text-[#888888]">BACK</Text>
          <Text className="text-center text-[24px] font-bold text-white">
            {card.meaning}
          </Text>

          <Text className="mt-6 text-[14px] leading-6 text-[#888888]">
            {card.example_lyric}
          </Text>
          <Text className="mt-2 text-[14px] leading-6 text-[#cccccc]">
            {card.example_translation}
          </Text>

          <Pressable
            className="mt-8 items-center border border-white py-4 active:opacity-80"
            onPress={onClose}
          >
            <Text className="text-[16px] font-bold text-white">Close</Text>
          </Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}
