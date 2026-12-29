import { Text } from "react-native";

import { findSungWord, lineNote } from "../../lib/flashcards/sungWord";

type CardLyricLineProps = {
  lyric: string;
  frontWord: string;
  language: string;
  className?: string;
};

/** A card's lyric line, with the card's word in bold and the ending sung onto it in green. */
export function CardLyricLine({ lyric, frontWord, language, className }: CardLyricLineProps) {
  const sung = findSungWord(lyric, frontWord, language);
  if (!sung) {
    return <Text selectable className={className}>{lyric}</Text>;
  }
  return (
    <Text
      selectable
      className={className}
      accessibilityLabel={lyric}
    >
      {sung.before}
      <Text className="font-bold text-white">{sung.word}</Text>
      {sung.ending ? <Text className="font-bold text-[#1DB954]">{sung.ending}</Text> : null}
      {sung.after}
    </Text>
  );
}

/** What the word means in this lyric line, shown under the answer when the card has such a note. */
export function CardLineNote({ notes }: { notes: string | null | undefined }) {
  const note = lineNote(notes);
  if (!note) {
    return null;
  }
  return (
    <Text className="mt-4 text-center text-[14px] leading-6 text-[#aaaaaa]">
      <Text className="font-bold text-[#1DB954]">In this line: </Text>
      {note}
    </Text>
  );
}
