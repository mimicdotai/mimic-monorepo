import { FontAwesome5 } from "@expo/vector-icons";
import {
  ActivityIndicator,
  Image,
  Modal,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";

import { isMadeInMimic, type Playlist } from "../../lib/api/playlists";

type PlaylistPickerModalProps = {
  visible: boolean;
  playlists: Playlist[];
  selectedPlaylistId: string | null;
  filteredTrackCounts: Record<string, number>;
  languageLabel: string | null;
  isLoading: boolean;
  isLoadingCounts: boolean;
  onClose: () => void;
  onSelect: (playlistId: string) => void;
  /** Open the screen that builds a playlist from tags. */
  onCreate?: () => void;
  /** Remove a playlist that was made in Mimic. */
  onDelete?: (playlist: Playlist) => void;
};

export function PlaylistPickerModal({
  visible,
  playlists,
  selectedPlaylistId,
  filteredTrackCounts,
  languageLabel,
  isLoading,
  isLoadingCounts,
  onClose,
  onSelect,
  onCreate,
  onDelete,
}: PlaylistPickerModalProps) {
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
            <Text className="text-[22px] font-bold text-white">
              Choose playlist
            </Text>
            <Pressable className="p-2 active:opacity-70" onPress={onClose}>
              <FontAwesome5 name="times" size={18} color="#ffffff" />
            </Pressable>
          </View>

          {isLoading ? (
            <View className="items-center py-10">
              <ActivityIndicator color="#ffffff" size="large" />
            </View>
          ) : (
            <ScrollView className="max-h-96">
              {playlists.map((playlist) => {
                const isSelected = playlist.id === selectedPlaylistId;

                return (
                  <Pressable
                    key={playlist.id}
                    className={`mb-3 flex-row items-center border px-4 py-3 active:opacity-90 ${
                      isSelected ? "border-[#1DB954]" : "border-[#333333]"
                    }`}
                    onPress={() => {
                      onSelect(playlist.id);
                      onClose();
                    }}
                  >
                    {playlist.image_url ? (
                      <Image
                        source={{ uri: playlist.image_url }}
                        className="h-12 w-12"
                        resizeMode="cover"
                      />
                    ) : (
                      <View className="h-12 w-12 items-center justify-center bg-[#222222]">
                        <FontAwesome5 name="music" size={16} color="#666666" />
                      </View>
                    )}
                    <View className="ml-4 flex-1">
                      <Text className="text-[16px] font-bold text-white">
                        {playlist.name}
                      </Text>
                      <Text className="mt-0.5 text-[14px] text-[#888888]">
                        {isLoadingCounts
                          ? "Loading…"
                          : filteredTrackCounts[playlist.id] !== undefined
                            ? `${filteredTrackCounts[playlist.id]} songs${
                                languageLabel ? ` in ${languageLabel}` : ""
                              }`
                            : `${playlist.track_count} synced tracks`}
                      </Text>
                    </View>
                    {isSelected ? (
                      <FontAwesome5 name="check" size={16} color="#1DB954" />
                    ) : null}
                    {onDelete && isMadeInMimic(playlist) ? (
                      <Pressable
                        className="ml-2 p-3 active:opacity-70"
                        onPress={() => onDelete(playlist)}
                        accessibilityRole="button"
                        accessibilityLabel={`Delete ${playlist.name}`}
                      >
                        <FontAwesome5 name="trash" size={15} color="#888888" />
                      </Pressable>
                    ) : null}
                  </Pressable>
                );
              })}
            </ScrollView>
          )}
          {onCreate ? (
            <Pressable
              className="mt-2 flex-row items-center justify-center border border-white py-3 active:opacity-80"
              onPress={() => {
                onClose();
                onCreate();
              }}
              accessibilityRole="button"
            >
              <FontAwesome5 name="plus" size={13} color="#ffffff" />
              <Text className="ml-2 text-[15px] font-bold text-white">Generate a playlist</Text>
            </Pressable>
          ) : null}
        </Pressable>
      </Pressable>
    </Modal>
  );
}
