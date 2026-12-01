import { useCallback, useEffect, useRef, useState } from "react";
import type { ScrollView } from "react-native";

/** No real drag lasts this long; after it the page scrolls again whatever happened. */
const MAX_LOCK_MS = 20_000;

/**
 * Lets a gesture inside a ScrollView stop the page from scrolling while it runs.
 *
 * The change is applied to the native view straight away, because waiting for a re-render
 * would let the first finger movements scroll the page, and is also kept in state so later
 * renders agree with it.
 */
export function useScrollLock() {
  const scrollRef = useRef<ScrollView>(null);
  const [locked, setLocked] = useState(false);

  const release = useRef<ReturnType<typeof setTimeout> | null>(null);

  const setScrollLocked = useCallback((next: boolean) => {
    if (release.current) {
      clearTimeout(release.current);
      release.current = null;
    }
    scrollRef.current?.setNativeProps({ scrollEnabled: !next });
    setLocked(next);
    if (next) {
      // A lost "finger lifted" must never leave the page stuck.
      release.current = setTimeout(() => {
        release.current = null;
        scrollRef.current?.setNativeProps({ scrollEnabled: true });
        setLocked(false);
      }, MAX_LOCK_MS);
    }
  }, []);

  useEffect(
    () => () => {
      if (release.current) {
        clearTimeout(release.current);
      }
    },
    [],
  );

  return { scrollRef, scrollEnabled: !locked, setScrollLocked };
}
