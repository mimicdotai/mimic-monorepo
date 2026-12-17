import { Asset as DownloadedAsset } from "expo-asset";
import { Asset as LibraryAsset, requestPermissionsAsync } from "expo-media-library";

export type SaveResult = "saved" | "denied";

/** Copy a picture file on the phone into its photo gallery. */
export async function savePictureFile(fileUri: string): Promise<SaveResult> {
  try {
    // Recent Android versions let an app add its own pictures without asking.
    await LibraryAsset.create(fileUri);
    return "saved";
  } catch (error) {
    // Older Android versions need the storage permission first.
    let granted = false;
    try {
      granted = (await requestPermissionsAsync(true, ["photo"])).granted;
    } catch {
      // Nothing to ask for on this Android version: the first failure is the real one.
      throw error;
    }
    if (!granted) {
      return "denied";
    }
    await LibraryAsset.create(fileUri);
    return "saved";
  }
}

/** Save a JPEG picture into the photo gallery, fetching it first when it is on the web. */
export async function saveJpegPicture(uri: string): Promise<SaveResult> {
  if (uri.startsWith("file:")) {
    return savePictureFile(uri);
  }
  const fetched = new DownloadedAsset({ name: "mimic-cover", type: "jpg", uri });
  await fetched.downloadAsync();
  if (!fetched.localUri?.startsWith("file:")) {
    throw new Error("Picture file is not available");
  }
  return savePictureFile(fetched.localUri);
}
