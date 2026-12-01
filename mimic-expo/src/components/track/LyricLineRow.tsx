import { useCallback, useRef, useState } from "react";
import { Text, View, type GestureResponderEvent } from "react-native";

import { wordSelectionId } from "../../lib/lyrics/formatLyrics";

type Token = { text: string; tappable: boolean };
type Rect = { x: number; y: number; width: number; height: number };

const HOLD_MS = 350;
const MOVE_SLOP = 10;

type LyricLineRowProps = {
  tokens: Token[];
  stanzaIndex: number;
  lineIndex: number;
  selectedId: string | null;
  flashcardWords?: Set<string>;
  /** A quick tap on one word. */
  onWordTap: (word: string, tokenIndex: number) => void;
  /** Press and hold without dragging: the whole line. */
  onLineHold: () => void;
  /** Press, hold and drag across words: everything from the first to the last word touched. */
  onRangeSelect: (text: string, startToken: number, endToken: number) => void;
  /** True while a drag is in progress, so the page can stop scrolling under the finger. */
  onDragActiveChange?: (active: boolean) => void;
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
 * One lyric line. Tap a word to select it; press and hold then drag to select several
 * words; press and hold without moving to select the whole line.
 */
export function LyricLineRow({
  tokens,
  stanzaIndex,
  lineIndex,
  selectedId,
  flashcardWords,
  onWordTap,
  onLineHold,
  onRangeSelect,
  onDragActiveChange,
}: LyricLineRowProps) {
  const rowRef = useRef<View>(null);
  const rects = useRef(new Map<number, Rect>());
  const gesture = useRef({
    origin: null as { x: number; y: number } | null,
    startX: 0,
    startY: 0,
    timer: null as ReturnType<typeof setTimeout> | null,
    dragging: false,
    moved: false,
    anchor: -1,
    range: null as [number, number] | null,
  });
  const [dragRange, setDragRange] = useState<[number, number] | null>(null);

  /** The word under a screen point; with `nearest`, the closest word when between words. */
  const tokenAt = useCallback(
    (pageX: number, pageY: number, nearest: boolean): number => {
      const origin = gesture.current.origin;
      if (!origin) {
        return -1;
      }
      const x = pageX - origin.x;
      const y = pageY - origin.y;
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
      return nearest ? best : -1;
    },
    [tokens],
  );

  const clearTimer = () => {
    if (gesture.current.timer) {
      clearTimeout(gesture.current.timer);
      gesture.current.timer = null;
    }
  };

  const endDrag = () => {
    gesture.current.dragging = false;
    gesture.current.range = null;
    setDragRange(null);
    onDragActiveChange?.(false);
  };

  const handleGrant = (event: GestureResponderEvent) => {
    const { pageX, pageY } = event.nativeEvent;
    const state = gesture.current;
    clearTimer();
    state.startX = pageX;
    state.startY = pageY;
    state.moved = false;
    state.dragging = false;
    state.range = null;
    state.origin = null;
    rowRef.current?.measureInWindow((x, y) => {
      state.origin = { x, y };
    });

    state.timer = setTimeout(() => {
      state.timer = null;
      const index = tokenAt(state.startX, state.startY, true);
      if (index < 0) {
        return;
      }
      state.dragging = true;
      state.anchor = index;
      state.range = [index, index];
      setDragRange([index, index]);
      onDragActiveChange?.(true);
    }, HOLD_MS);
  };

  const handleMove = (event: GestureResponderEvent) => {
    const { pageX, pageY } = event.nativeEvent;
    const state = gesture.current;

    if (!state.dragging) {
      if (
        Math.abs(pageX - state.startX) > MOVE_SLOP ||
        Math.abs(pageY - state.startY) > MOVE_SLOP
      ) {
        // The finger is scrolling, not selecting.
        state.moved = true;
        clearTimer();
      }
      return;
    }

    const index = tokenAt(pageX, pageY, true);
    if (index < 0) {
      return;
    }
    const next: [number, number] = [Math.min(state.anchor, index), Math.max(state.anchor, index)];
    if (!state.range || state.range[0] !== next[0] || state.range[1] !== next[1]) {
      state.range = next;
      setDragRange(next);
    }
  };

  const handleRelease = () => {
    const state = gesture.current;
    clearTimer();

    if (state.dragging) {
      const range = state.range;
      endDrag();
      if (!range || range[0] === range[1]) {
        onLineHold();
      } else {
        const text = tokens
          .slice(range[0], range[1] + 1)
          .map((token) => token.text)
          .join("")
          .trim();
        onRangeSelect(text, range[0], range[1]);
      }
      return;
    }

    if (state.moved) {
      return;
    }
    // A tap. Measure again in case the line moved since the touch began.
    rowRef.current?.measureInWindow((x, y) => {
      state.origin = { x, y };
      const index = tokenAt(state.startX, state.startY, false);
      if (index >= 0) {
        onWordTap(tokens[index].text, index);
      }
    });
  };

  const handleTerminate = () => {
    clearTimer();
    if (gesture.current.dragging) {
      endDrag();
    }
  };

  const savedRange = selectedRange(selectedId, stanzaIndex, lineIndex);
  const activeRange = dragRange ?? savedRange;

  return (
    <View
      ref={rowRef}
      className="flex-row flex-wrap items-center"
      onStartShouldSetResponder={() => true}
      onResponderGrant={handleGrant}
      onResponderMove={handleMove}
      onResponderRelease={handleRelease}
      onResponderTerminate={handleTerminate}
      onResponderTerminationRequest={() => !gesture.current.dragging}
    >
      {tokens.map((token, tokenIndex) => {
        const tokenId = wordSelectionId(token.text, stanzaIndex, lineIndex, tokenIndex);
        const inRange =
          activeRange !== null && tokenIndex >= activeRange[0] && tokenIndex <= activeRange[1];
        const isSelected = inRange || (token.tappable && selectedId === tokenId);
        const hasFlashcard =
          token.tappable && flashcardWords?.has(token.text) === true && !isSelected;

        return (
          <View
            key={tokenId}
            className={`${token.tappable ? "px-0.5" : ""} ${
              isSelected
                ? "bg-white/20"
                : hasFlashcard
                  ? "border-b border-[#1DB954]"
                  : ""
            } ${
              inRange && tokenIndex === activeRange?.[0] ? "rounded-l-sm" : ""
            } ${inRange && tokenIndex === activeRange?.[1] ? "rounded-r-sm" : ""} ${
              isSelected && !inRange ? "rounded-sm" : ""
            }`}
            onLayout={(event) => {
              rects.current.set(tokenIndex, event.nativeEvent.layout);
            }}
          >
            <Text
              className={`text-[18px] leading-8 ${
                hasFlashcard ? "text-[#1DB954]" : "text-white"
              }`}
            >
              {token.text}
            </Text>
          </View>
        );
      })}
    </View>
  );
}
