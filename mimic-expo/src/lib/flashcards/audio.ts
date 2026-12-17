import * as Speech from "expo-speech";
import { Alert, Linking, Platform } from "react-native";

// The phone's own text-to-speech voices, keyed by the app's study-language codes.
const SPEECH_LOCALES: Record<string, string> = {
  ja: "ja-JP",
  it: "it-IT",
  fr: "fr-FR",
  ne: "ne-NP",
  no: "nb-NO",
  es: "es-ES",
  pt: "pt-PT",
  de: "de-DE",
  ru: "ru-RU",
  uk: "uk-UA",
  ko: "ko-KR",
  nl: "nl-NL",
  pl: "pl-PL",
  tr: "tr-TR",
  vi: "vi-VN",
  sv: "sv-SE",
  da: "da-DK",
  id: "id-ID",
  fi: "fi-FI",
  zh: "zh-CN",
};

/** The phone has no voice for the language, so nothing sensible can be said. */
export class MissingVoiceError extends Error {}

/** The voice picked for each language; a missing one is looked up again, as it may be added. */
const pickedVoices = new Map<string, Speech.Voice>();

/**
 * The phone's voice for the locale: null when it lists voices but none for the language, and
 * undefined when it lists no voices at all (it is then given the benefit of the doubt).
 *
 * Android reads a language it has no voice for with the phone's own language instead of
 * failing, so this is asked before speaking. The voice is also named when speaking: some
 * engines (Samsung's) do not understand a language given as "ja-JP" and would otherwise
 * fall back to the phone's language.
 */
async function voiceFor(locale: string): Promise<Speech.Voice | null | undefined> {
  const [wanted, region = ""] = locale.toLowerCase().split("-");
  const picked = pickedVoices.get(wanted);
  if (picked) {
    return picked;
  }
  // Norwegian voices go by "nb" or "no" depending on the phone.
  const accepted = wanted === "nb" || wanted === "no" ? ["nb", "no"] : [wanted];
  let voices: Speech.Voice[] = [];
  try {
    voices = await Speech.getAvailableVoicesAsync();
  } catch {
    return undefined;
  }
  if (voices.length === 0) {
    return undefined;
  }
  const parts = (voice: Speech.Voice) => voice.language.toLowerCase().split(/[-_]/);
  const fitting = voices.filter((voice) => accepted.includes(parts(voice)[0]));
  if (fitting.length === 0) {
    return null;
  }
  // Best first: the right country, then a voice kept on the phone over one fetched online.
  const score = (voice: Speech.Voice) =>
    (parts(voice)[1] === region ? 4 : 0) +
    (/network/i.test(voice.identifier) ? 0 : 2) +
    (/local/i.test(voice.identifier) ? 1 : 0);
  const best = fitting.reduce((a, b) => (score(b) > score(a) ? b : a));
  pickedVoices.set(wanted, best);
  return best;
}

/** Tell the person why nothing was said, with a way to the phone's voice settings. */
export function reportSpeechFailure(): void {
  Alert.alert(
    "No voice for this language",
    Platform.OS === "android"
      ? "Your phone has no voice for this language. Open the text-to-speech settings, choose the engine's settings, then install the voice data for the language."
      : "Your phone has no voice for this language. Add one in Settings, under Accessibility, Spoken Content, Voices.",
    [
      { text: "Not now", style: "cancel" },
      {
        text: "Open settings",
        onPress: () => {
          const open =
            Platform.OS === "android"
              ? Linking.sendIntent("com.android.settings.TTS_SETTINGS")
              : Linking.openSettings();
          open.catch(() => Linking.openSettings().catch(() => {}));
        },
      },
    ],
  );
}

/**
 * Read text aloud with the device's built-in voice for the given study language.
 * Resolves when speaking ends or is interrupted; rejects if the device cannot speak it.
 */
export function speakText(text: string, language?: string | null): Promise<void> {
  const trimmed = text.trim();
  if (!trimmed) {
    return Promise.resolve();
  }

  const code = (language ?? "").trim().toLowerCase();
  const locale = SPEECH_LOCALES[code] ?? (code || undefined);

  return new Promise((resolve, reject) => {
    // Speech queues by default; stop first so a new tap replaces what is playing.
    Speech.stop()
      .catch(() => undefined)
      .then(() => (locale ? voiceFor(locale) : undefined))
      .then((voice) => {
        if (voice === null) {
          reject(new MissingVoiceError("No voice for this language"));
          return;
        }
        // Android builds its language from the whole text given, so "ja-JP" is not a
        // language it knows. The bare code is, and the voice carries the country.
        const android = Platform.OS === "android";
        Speech.speak(trimmed, {
          language: android && locale ? (voice?.language ?? locale).split(/[-_]/)[0] : locale,
          voice: android ? voice?.identifier : undefined,
          onDone: () => resolve(),
          onStopped: () => resolve(),
          onError: (error) => reject(error),
        });
      });
  });
}

export async function stopActiveAudio(): Promise<void> {
  await Speech.stop().catch(() => undefined);
}
