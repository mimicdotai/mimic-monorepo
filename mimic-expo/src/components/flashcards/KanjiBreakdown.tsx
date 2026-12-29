import { useEffect, useState } from "react";
import { Text, View } from "react-native";

import { fetchKanji, type KanjiInfo } from "../../lib/api/dictionary";

function gradeLabel(grade: number | null): string | null {
  if (grade === null) {
    return null;
  }
  if (grade <= 6) {
    return `School year ${grade}`;
  }
  return grade === 8 ? "Secondary school" : "Used in names";
}

/**
 * Each kanji of a Japanese word with its meaning and readings, under the answer of a card.
 * Shows nothing for a word without kanji, another language, or while it loads.
 */
export function KanjiBreakdown({ word, language }: { word: string; language: string }) {
  const [kanji, setKanji] = useState<KanjiInfo[]>([]);

  useEffect(() => {
    let current = true;
    setKanji([]);
    if (language !== "ja") {
      return;
    }
    fetchKanji(word)
      .then((found) => {
        if (current) {
          setKanji(found);
        }
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [word, language]);

  if (kanji.length === 0) {
    return null;
  }

  return (
    <View className="mt-8 w-full border-t border-[#333333] pt-6">
      <Text className="mb-3 text-center text-[11px] font-bold uppercase tracking-wide text-[#888888]">
        Kanji
      </Text>
      {kanji.map((item) => {
        const readings = [...item.on, ...item.kun].join("  ");
        const grade = gradeLabel(item.grade);
        return (
          <View key={item.kanji} className="mb-3 flex-row items-center border border-[#333333] px-3 py-3">
            <Text selectable className="w-14 text-center text-[34px] text-white">{item.kanji}</Text>
            <View className="ml-3 flex-1">
              <Text className="text-[15px] font-bold text-white">{item.meanings.join(", ")}</Text>
              {readings ? (
                <Text selectable className="mt-1 text-[13px] text-[#aaaaaa]">{readings}</Text>
              ) : null}
              {grade || item.strokes ? (
                <Text className="mt-1 text-[11px] uppercase tracking-wide text-[#666666]">
                  {[grade, item.strokes ? `${item.strokes} strokes` : null].filter(Boolean).join(" · ")}
                </Text>
              ) : null}
            </View>
          </View>
        );
      })}
    </View>
  );
}
