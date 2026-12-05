/** How a typed answer compares with a card's meaning. */
export type TypedAnswerGrade = "correct" | "close" | "wrong";

function normalize(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "") // accents: "cafe" matches "café"
    .replace(/\([^)]*\)/g, " ") // notes in brackets are not part of the answer
    .replace(/[^\p{L}\p{N}\s']/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^(to|a|an|the|it|i|you|he|she|we|they)\s+/, "")
    .trim();
}

/** A meaning often lists several answers: "trip, journey", "to call; to invite". */
function alternatives(meaning: string): string[] {
  const parts = meaning
    .split(/[;,/]|\bor\b/i)
    .map(normalize)
    .filter(Boolean);
  const whole = normalize(meaning);
  return whole && !parts.includes(whole) ? [...parts, whole] : parts;
}

function editDistance(first: string, second: string): number {
  const row = Array.from({ length: second.length + 1 }, (_, index) => index);
  for (let i = 1; i <= first.length; i += 1) {
    let diagonal = row[0];
    row[0] = i;
    for (let j = 1; j <= second.length; j += 1) {
      const above = row[j];
      row[j] = Math.min(
        row[j] + 1,
        row[j - 1] + 1,
        diagonal + (first[i - 1] === second[j - 1] ? 0 : 1),
      );
      diagonal = above;
    }
  }
  return row[second.length];
}

/**
 * Grade what was typed against the card's meaning. "correct" is one of the listed meanings;
 * "close" is a small typo, or the main word of a longer meaning; anything else is "wrong".
 * It is a guide for the learner, who still rates the card themselves.
 */
export function gradeTypedAnswer(typed: string, meaning: string): TypedAnswerGrade {
  const answer = normalize(typed);
  if (!answer) {
    return "wrong";
  }
  const wanted = alternatives(meaning);
  if (wanted.includes(answer)) {
    return "correct";
  }
  for (const option of wanted) {
    // One slip for every five letters: "jurney" for "journey".
    const allowed = Math.max(1, Math.floor(option.length / 5));
    if (Math.abs(option.length - answer.length) <= allowed && editDistance(answer, option) <= allowed) {
      return "close";
    }
    // A whole word of a longer meaning ("called" for "can be called that"), or the meaning
    // inside a longer answer.
    if (answer.length >= 3) {
      const words = option.split(" ");
      if (words.length > 1 && words.includes(answer)) {
        return "close";
      }
      if (option.length >= 3 && ` ${answer} `.includes(` ${option} `)) {
        return "close";
      }
    }
  }
  return "wrong";
}
