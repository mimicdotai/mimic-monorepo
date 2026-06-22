import { API_BASE_URL } from "../config";

export type SupportedLanguage = {
  name: string;
  code: string;
  flag_url: string;
};

export function getNativeLanguageName(code: string): string {
  try {
    return new Intl.DisplayNames([code], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}

export async function fetchLanguages(): Promise<SupportedLanguage[]> {
  const response = await fetch(`${API_BASE_URL}/public/languages`);

  if (!response.ok) {
    throw new Error("Failed to load languages.");
  }

  return response.json() as Promise<SupportedLanguage[]>;
}
