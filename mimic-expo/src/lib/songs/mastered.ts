import * as SecureStore from "expo-secure-store";

/**
 * A song is mastered once the learner has cards for nearly all of its words. Not quite
 * all: a few words in most songs (names, sounds like "la la") never get a card.
 */
export const MASTERED_SHARE = 0.9;

export function isMastered(known: number | undefined, total: number | undefined): boolean {
  return Boolean(total) && (known ?? 0) >= Math.ceil((total ?? 0) * MASTERED_SHARE);
}

const STORAGE_KEY = "mastered_songs";

type Song = { spotify_track_id: string; name: string; words_known?: number; words_total?: number };

/**
 * The songs that became mastered since the last look, so they can be celebrated once.
 * The first look on a phone only takes note of what is already mastered.
 */
export async function newlyMastered(songs: Song[]): Promise<Song[]> {
  const mastered = songs.filter((song) => isMastered(song.words_known, song.words_total));
  try {
    const raw = await SecureStore.getItemAsync(STORAGE_KEY);
    const seen = new Set<string>(raw ? (JSON.parse(raw) as string[]) : []);
    const fresh = mastered.filter((song) => !seen.has(song.spotify_track_id));
    if (fresh.length === 0) {
      return [];
    }
    fresh.forEach((song) => seen.add(song.spotify_track_id));
    // Only the latest few hundred are remembered; the store is small.
    await SecureStore.setItemAsync(STORAGE_KEY, JSON.stringify([...seen].slice(-300)));
    return raw === null ? [] : fresh;
  } catch {
    return [];
  }
}
