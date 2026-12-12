import * as Speech from "expo-speech";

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
      .then(() => {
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
