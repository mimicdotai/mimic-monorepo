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

/** Languages a voice was found for; a missing one is looked up again, as it may be added. */
const languagesWithVoice = new Set<string>();

/**
 * Whether the phone lists a voice for the locale. Android reads a language it has no voice
 * for with the phone's own language instead of failing, so this is asked before speaking.
 * A phone that lists no voices at all is given the benefit of the doubt.
 */
async function hasVoiceFor(locale: string): Promise<boolean> {
  const wanted = locale.split("-")[0].toLowerCase();
  if (languagesWithVoice.has(wanted)) {
    return true;
  }
  // Norwegian voices go by "nb" or "no" depending on the phone.
  const accepted = wanted === "nb" || wanted === "no" ? ["nb", "no"] : [wanted];
  let voices: Speech.Voice[] = [];
  try {
    voices = await Speech.getAvailableVoicesAsync();
  } catch {
    return true;
  }
  if (voices.length === 0) {
    return true;
  }
  const found = voices.some((voice) =>
    accepted.includes(voice.language.split(/[-_]/)[0].toLowerCase()),
  );
  if (found) {
    languagesWithVoice.add(wanted);
  }
  return found;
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
      .then(() => (locale ? hasVoiceFor(locale) : true))
      .then((hasVoice) => {
        if (!hasVoice) {
          reject(new MissingVoiceError("No voice for this language"));
          return;
        }
        Speech.speak(trimmed, {
          language: locale,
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
