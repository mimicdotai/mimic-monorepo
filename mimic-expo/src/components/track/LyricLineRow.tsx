import { useEffect, useRef, useState } from "react";
import {
  Pressable,
  Text,
  Vibration,
  View,
  type GestureResponderEvent,
} from "react-native";
import { knownWordKey } from "../../lib/flashcards/useLyricsFlashcardCreation";

import { wordSelectionId } from "../../lib/lyrics/formatLyrics";
import { wordEaseColor, wordTypeColor } from "../../lib/lyrics/wordTypes";

type Token = { text: string; tappable: boolean; kind?: string | null; ease?: string | null };
type Rect = { x: number; y: number; width: number; height: number };

/** How long a finger rests on a word before dragging starts to select. */
const HOLD_MS = 400;
/** Finger travel (px) that counts as a deliberate drag rather than a wobble. */
const MOVE_SLOP = 8;

type Drag = {
  anchor: number;
  startPageX: number;
  startPageY: number;
  /** Where the finger went down, in this row's own coordinates. */
  startX: number;
  startY: number;
  range: [number, number];
  moved: boolean;
};

type LyricLineRowProps = {
  tokens: Token[];
  stanzaIndex: number;
  lineIndex: number;
  selectedId: string | null;
  flashcardWords?: Set<string>;
  /** Words (as compared between songs) that have a card from another song. */
  knownWords?: ReadonlySet<string>;
  /** One word: a tap, or a drag that ended back on the word it started on. */
  onWordTap: (word: string, tokenIndex: number) => void;
  /** Press and hold without dragging: the whole line. */
  onLineHold: () => void;
  /** Press, hold and drag across words: everything from the first to the last word touched. */
  onRangeSelect: (text: string, startToken: number, endToken: number) => void;
  /** True while a drag is in progress, so the page can stop scrolling under the finger. */
  onDragActiveChange?: (active: boolean) => void;
  /** Colour each word by its class (noun, verb, ...) where the class is known. */
  showWordTypes?: boolean;
  /** Colour by how easy the word is to look up; takes the place of the type colours. */
  showWordEase?: boolean;
};

function selectedRange(
  selectedId: string | null,
  stanzaIndex: number,
  lineIndex: number,
): [number, number] | null {
  const match = selectedId?.match(/^range:(\d+)-(\d+):(\d+)-(\d+)$/);
  if (!match || Number(match[1]) !== stanzaIndex || Number(match[2]) !== lineIndex) {
    return null;
  }
  return [Number(match[3]), Number(match[4])];
}

/**
 * One lyric line. Tap a word to select it; press and hold a word, then drag, to select
 * several; press and hold without moving to select the whole line.
 *
 * Each word is its own button, so taps and holds are detected by the platform. Once a hold
 * starts a drag, the finger is followed by how far it has travelled from where it went down,
 * which needs no knowledge of where the line sits on the screen.
 */
export function LyricLineRow({
  tokens,
  stanzaIndex,
  lineIndex,
  selectedId,
  flashcardWords,
  knownWords,
  onWordTap,
  onLineHold,
  onRangeSelect,
  onDragActiveChange,
  showWordTypes = false,
  showWordEase = false,
}: LyricLineRowProps) {
  const rects = useRef(new Map<number, Rect>());
  const drag = useRef<Drag | null>(null);
  const [dragRange, setDragRange] = useState<[number, number] | null>(null);

  // If the line goes away in the middle of a drag, give the page its scrolling back.
  const dragActiveChange = useRef(onDragActiveChange);
  useEffect(() => {
    dragActiveChange.current = onDragActiveChange;
  });
  useEffect(
    () => () => {
      if (drag.current) {
        drag.current = null;
        dragActiveChange.current?.(false);
      }
    },
    [],
  );

  /** The word at a point of this row, or the closest one when the point is between words. */
  const wordAt = (x: number, y: number): number => {
    let best = -1;
    let bestDistance = Infinity;
    for (const [index, rect] of rects.current) {
      if (!tokens[index]?.tappable) {
        continue;
      }
      const dx = x < rect.x ? rect.x - x : x > rect.x + rect.width ? x - rect.x - rect.width : 0;
      const dy = y < rect.y ? rect.y - y : y > rect.y + rect.height ? y - rect.y - rect.height : 0;
      if (dx === 0 && dy === 0) {
        return index;
      }
      // Prefer words on the same wrapped row as the finger.
      const distance = dx + dy * 4;
      if (distance < bestDistance) {
        bestDistance = distance;
        best = index;
      }
    }
    return best;
  };

  const beginDrag = (tokenIndex: number, event: GestureResponderEvent) => {
    const rect = rects.current.get(tokenIndex);
    if (!rect) {
      onLineHold();
      return;
    }
    // The hold reports where the finger first went down, relative to the word it is on.
    const { pageX, pageY, locationX, locationY } = event.nativeEvent;
    const inside = (value: number, size: number) =>
      Number.isFinite(value) && value >= 0 && value <= size ? value : size / 2;

    drag.current = {
      anchor: tokenIndex,
      startPageX: pageX,
      startPageY: pageY,
      startX: rect.x + inside(locationX, rect.width),
      startY: rect.y + inside(locationY, rect.height),
      range: [tokenIndex, tokenIndex],
      moved: false,
    };
    setDragRange([tokenIndex, tokenIndex]);
    onDragActiveChange?.(true);
    // A short buzz says "now drag".
    Vibration.vibrate(15);
  };

  const handleTouchMove = (event: GestureResponderEvent) => {
    const state = drag.current;
    if (!state) {
      return;
    }
    const dx = event.nativeEvent.pageX - state.startPageX;
    const dy = event.nativeEvent.pageY - state.startPageY;
    if (!state.moved) {
      if (Math.hypot(dx, dy) <= MOVE_SLOP) {
        return;
      }
      state.moved = true;
    }

    const index = wordAt(state.startX + dx, state.startY + dy);
    if (index < 0) {
      return;
    }
    const next: [number, number] = [
      Math.min(state.anchor, index),
      Math.max(state.anchor, index),
    ];
    if (state.range[0] !== next[0] || state.range[1] !== next[1]) {
      state.range = next;
      setDragRange(next);
    }
  };

  const finishDrag = (commit: boolean) => {
    const state = drag.current;
    if (!state) {
      return;
    }
    drag.current = null;
    setDragRange(null);
    onDragActiveChange?.(false);
    if (!commit) {
      return;
    }

    const [start, end] = state.range;
    if (start !== end) {
      const text = tokens
        .slice(start, end + 1)
        .map((token) => token.text)
        .join("")
        .trim();
      onRangeSelect(text, start, end);
    } else if (state.moved) {
      onWordTap(tokens[start].text, start);
    } else {
      onLineHold();
    }
  };

  const activeRange = dragRange ?? selectedRange(selectedId, stanzaIndex, lineIndex);

  return (
    <View
      className="flex-row flex-wrap items-center"
      onTouchMove={handleTouchMove}
      onTouchEnd={() => finishDrag(true)}
      onTouchCancel={() => finishDrag(false)}
    >
      {tokens.map((token, tokenIndex) => {
        const tokenId = wordSelectionId(token.text, stanzaIndex, lineIndex, tokenIndex);
        const inRange =
          activeRange !== null && tokenIndex >= activeRange[0] && tokenIndex <= activeRange[1];

        if (!token.tappable) {
          return (
            <Text
              key={tokenId}
              className={`text-[18px] leading-8 text-white ${inRange ? "bg-white/20" : ""}`}
            >
              {token.text}
            </Text>
          );
        }

        const isSelected = inRange || selectedId === tokenId;
        const typeColor = showWordEase
          ? wordEaseColor(token.ease)
          : showWordTypes
            ? wordTypeColor(token.kind)
            : undefined;
        const hasFlashcard = flashcardWords?.has(token.text) === true && !isSelected;
        // A card from another song: marked more faintly than one saved from this song.
        const knownElsewhere =
          !hasFlashcard &&
          !isSelected &&
          knownWords !== undefined &&
          knownWords.size > 0 &&
          knownWords.has(knownWordKey(token.text));
        const corners = !inRange
          ? "rounded-sm"
          : `${tokenIndex === activeRange?.[0] ? "rounded-l-sm" : ""} ${
              tokenIndex === activeRange?.[1] ? "rounded-r-sm" : ""
            }`;

        return (
          <Pressable
            key={tokenId}
            className={`px-0.5 active:opacity-80 ${corners} ${
              isSelected
                ? "bg-white/20"
                : hasFlashcard
                  ? "border-b border-[#1DB954]"
                  : knownElsewhere
                    ? "border-b border-[#1DB954]/50"
                    : ""
            }`}
            delayLongPress={HOLD_MS}
            // Short words are small targets; let a near miss above or below still count.
            hitSlop={{ top: 6, bottom: 6 }}
            onLayout={(event) => {
              const { x, y, width, height } = event.nativeEvent.layout;
              rects.current.set(tokenIndex, { x, y, width, height });
            }}
            onPress={() => onWordTap(token.text, tokenIndex)}
            onLongPress={(event) => beginDrag(tokenIndex, event)}
          >
            <Text
              className={`text-[18px] leading-8 ${
                hasFlashcard && !typeColor ? "text-[#1DB954]" : "text-white"
              }`}
              // A saved word keeps its green underline; the colour then shows its class.
              style={typeColor ? { color: typeColor } : undefined}
            >
              {token.text}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}
