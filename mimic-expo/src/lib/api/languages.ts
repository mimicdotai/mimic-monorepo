import { API_BASE_URL } from "../config";

export type SupportedLanguage = {
  name: string;
  code: string;
  flag_url: string;
};

const NATIVE_NAMES: Record<string, string> = {
  ja: "日本語",
  it: "Italiano",
  fr: "Français",
  ne: "नेपाली",
  no: "Norsk",
  es: "Español",
  pt: "Português",
  de: "Deutsch",
  ru: "Русский",
  uk: "Українська",
  ko: "한국어",
  nl: "Nederlands",
  pl: "Polski",
  tr: "Türkçe",
  vi: "Tiếng Việt",
  sv: "Svenska",
  da: "Dansk",
  id: "Bahasa Indonesia",
  fi: "Suomi",
  zh: "中文",
};

/** The language's own name for itself, or nothing when it is not known (never the bare code). */
export function getNativeLanguageName(code: string): string {
  const known = NATIVE_NAMES[code.toLowerCase()];
  if (known) {
    return known;
  }
  try {
    const name = new Intl.DisplayNames([code], { type: "language" }).of(code);
    return name && name.toLowerCase() !== code.toLowerCase() ? name : "";
  } catch {
    return "";
  }
}

export async function fetchLanguages(): Promise<SupportedLanguage[]> {
  const response = await fetch(`${API_BASE_URL}/public/languages`);

  if (!response.ok) {
    throw new Error("Failed to load languages.");
  }

  return response.json() as Promise<SupportedLanguage[]>;
}
