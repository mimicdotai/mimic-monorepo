import {
  ActivityIndicator,
  Modal,
  Pressable,
  Text,
  TextInput,
  View,
} from "react-native";

import type { FlashcardSelectionType } from "../../lib/api/flashcards";

/** The name box: for a new deck, or for renaming the deck with this id. */
export type DeckForm = {
  deckId: string | null;
  name: string;
  type: FlashcardSelectionType;
};

type DeckFormModalProps = {
  form: DeckForm | null;
  onChange: (form: DeckForm) => void;
  onCancel: () => void;
  onSave: () => void;
  isSaving: boolean;
  /** Hide the words/phrases choice where the screen already decides it. */
  fixedType?: boolean;
};

export function DeckFormModal({
  form,
  onChange,
  onCancel,
  onSave,
  isSaving,
  fixedType = false,
}: DeckFormModalProps) {
  return (
    <Modal visible={form !== null} transparent animationType="fade" onRequestClose={onCancel}>
      <View className="flex-1 justify-center bg-black/80 px-6">
        <View className="border border-[#333333] bg-black p-4">
          <Text className="text-[18px] font-bold text-white">
            {form?.deckId ? "Rename deck" : "New deck"}
          </Text>
          <TextInput
            className="mt-4 border border-[#333333] px-3 py-3 text-[16px] text-white"
            placeholder="Deck name, e.g. Hard verbs"
            placeholderTextColor="#666666"
            value={form?.name ?? ""}
            onChangeText={(name) => form && onChange({ ...form, name })}
            maxLength={40}
            autoFocus
          />
          {form && !form.deckId ? (
            <>
              {fixedType ? null : (
                <>
                  <Text className="mb-2 mt-4 text-[13px] text-[#888888]">What goes in it</Text>
                  <View className="flex-row border border-white">
                    {(
                      [
                        { type: "word", label: "Words" },
                        { type: "verse", label: "Phrases" },
                      ] as const
                    ).map((option) => {
                      const active = form.type === option.type;
                      return (
                        <Pressable
                          key={option.type}
                          className={`flex-1 items-center py-3 active:opacity-80 ${
                            active ? "bg-white" : "bg-black"
                          } ${option.type === "verse" ? "border-l border-white" : ""}`}
                          onPress={() => onChange({ ...form, type: option.type })}
                          accessibilityRole="button"
                          accessibilityState={{ selected: active }}
                        >
                          <Text
                            className={`text-[15px] font-bold ${active ? "text-black" : "text-white"}`}
                          >
                            {option.label}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>
                </>
              )}
              <Text className="mt-3 text-[13px] leading-5 text-[#888888]">
                Put cards in it from a card's edit screen, under Deck.
              </Text>
            </>
          ) : null}
          <View className="mt-5 flex-row">
            <Pressable
              className="mr-3 flex-1 items-center border border-[#333333] py-3 active:opacity-80"
              onPress={onCancel}
            >
              <Text className="text-[15px] font-bold text-white">Cancel</Text>
            </Pressable>
            <Pressable
              className="flex-1 items-center bg-white py-3 active:opacity-90 disabled:opacity-50"
              disabled={isSaving || !form?.name.trim()}
              onPress={onSave}
            >
              {isSaving ? (
                <ActivityIndicator color="#000000" />
              ) : (
                <Text className="text-[15px] font-bold text-black">Save</Text>
              )}
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}
