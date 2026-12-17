import { Asset as BundledAsset } from "expo-asset";

import { savePictureFile, type SaveResult } from "../media/gallery";

export type Wallpaper = {
  /** The streak day drawn into the picture, which is also what unlocks it. */
  day: number;
  image: number;
  thumb: number;
};

export const WALLPAPERS: Wallpaper[] = [
  { day: 1, image: require("../../../assets/wallpapers/day-01.png"), thumb: require("../../../assets/wallpapers/day-01-thumb.jpg") },
  { day: 2, image: require("../../../assets/wallpapers/day-02.png"), thumb: require("../../../assets/wallpapers/day-02-thumb.jpg") },
  { day: 3, image: require("../../../assets/wallpapers/day-03.png"), thumb: require("../../../assets/wallpapers/day-03-thumb.jpg") },
  { day: 4, image: require("../../../assets/wallpapers/day-04.png"), thumb: require("../../../assets/wallpapers/day-04-thumb.jpg") },
  { day: 5, image: require("../../../assets/wallpapers/day-05.png"), thumb: require("../../../assets/wallpapers/day-05-thumb.jpg") },
  { day: 6, image: require("../../../assets/wallpapers/day-06.png"), thumb: require("../../../assets/wallpapers/day-06-thumb.jpg") },
  { day: 7, image: require("../../../assets/wallpapers/day-07.png"), thumb: require("../../../assets/wallpapers/day-07-thumb.jpg") },
  { day: 8, image: require("../../../assets/wallpapers/day-08.png"), thumb: require("../../../assets/wallpapers/day-08-thumb.jpg") },
  { day: 9, image: require("../../../assets/wallpapers/day-09.png"), thumb: require("../../../assets/wallpapers/day-09-thumb.jpg") },
  { day: 10, image: require("../../../assets/wallpapers/day-10.png"), thumb: require("../../../assets/wallpapers/day-10-thumb.jpg") },
  { day: 11, image: require("../../../assets/wallpapers/day-11.png"), thumb: require("../../../assets/wallpapers/day-11-thumb.jpg") },
  { day: 12, image: require("../../../assets/wallpapers/day-12.png"), thumb: require("../../../assets/wallpapers/day-12-thumb.jpg") },
  { day: 13, image: require("../../../assets/wallpapers/day-13.png"), thumb: require("../../../assets/wallpapers/day-13-thumb.jpg") },
  { day: 14, image: require("../../../assets/wallpapers/day-14.png"), thumb: require("../../../assets/wallpapers/day-14-thumb.jpg") },
  { day: 15, image: require("../../../assets/wallpapers/day-15.png"), thumb: require("../../../assets/wallpapers/day-15-thumb.jpg") },
  { day: 16, image: require("../../../assets/wallpapers/day-16.png"), thumb: require("../../../assets/wallpapers/day-16-thumb.jpg") },
  { day: 17, image: require("../../../assets/wallpapers/day-17.png"), thumb: require("../../../assets/wallpapers/day-17-thumb.jpg") },
  { day: 18, image: require("../../../assets/wallpapers/day-18.png"), thumb: require("../../../assets/wallpapers/day-18-thumb.jpg") },
  { day: 19, image: require("../../../assets/wallpapers/day-19.png"), thumb: require("../../../assets/wallpapers/day-19-thumb.jpg") },
  { day: 20, image: require("../../../assets/wallpapers/day-20.png"), thumb: require("../../../assets/wallpapers/day-20-thumb.jpg") },
];

/** One wallpaper is earned for every day the user opens the app; the first is there at once. */
export function isWallpaperUnlocked(wallpaper: Wallpaper, daysActive: number): boolean {
  return wallpaper.day === WALLPAPERS[0].day || daysActive >= wallpaper.day;
}

/** Days in the app, falling back to the best streak for servers that do not count them yet. */
export function rewardDays(streak: {
  days_active?: number;
  longest_streak?: number;
  current_streak: number;
} | null): number {
  if (!streak) {
    return 0;
  }
  return streak.days_active ?? Math.max(streak.longest_streak ?? 0, streak.current_streak);
}

export type { SaveResult };

/**
 * A real file holding the wallpaper. In an installed Android app a bundled picture is an app
 * resource known only by name, and expo-asset reports that name as if it were the file, so the
 * copy into a file has to be asked for explicitly.
 */
async function wallpaperFileUri(wallpaper: Wallpaper): Promise<string> {
  const bundled = BundledAsset.fromModule(wallpaper.image);
  if (bundled.localUri?.startsWith("file:")) {
    return bundled.localUri;
  }
  const copy = new BundledAsset({
    name: bundled.name,
    type: bundled.type,
    hash: bundled.hash,
    uri: bundled.uri,
  });
  await copy.downloadAsync();
  if (!copy.localUri?.startsWith("file:")) {
    throw new Error("Wallpaper file is not available");
  }
  return copy.localUri;
}

/** Copy a wallpaper into the phone's photo gallery. */
export async function saveWallpaper(wallpaper: Wallpaper): Promise<SaveResult> {
  return savePictureFile(await wallpaperFileUri(wallpaper));
}
