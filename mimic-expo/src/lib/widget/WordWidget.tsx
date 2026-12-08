"use no memo";

// The widget library builds the widget by calling these functions itself, so they must stay
// plain: no hooks, and no fragments (<>…</>), which it cannot read.
import { FlexWidget, TextWidget } from "react-native-android-widget";

/** A word shown on the home-screen widget. */
export type WidgetWord = { word: string; reading: string | null; meaning: string; song: string };

/** The home-screen widget: one of the learner's own words a day. Tapping it opens Mimic. */
export function WordWidget({ word }: { word: WidgetWord | null }) {
  return (
    <FlexWidget
      clickAction="OPEN_APP"
      style={{
        height: "match_parent",
        width: "match_parent",
        backgroundColor: "#000000",
        borderRadius: 20,
        borderWidth: 1,
        borderColor: "#333333",
        padding: 16,
        justifyContent: "center",
      }}
    >
      <TextWidget
        text="WORD OF THE DAY"
        style={{ fontSize: 10, fontWeight: "bold", color: "#1DB954", letterSpacing: 0.1 }}
      />
      {word ? (
        <TextWidget
          text={word.word}
          maxLines={1}
          truncate="END"
          style={{ fontSize: 30, fontWeight: "bold", color: "#ffffff", marginTop: 4 }}
        />
      ) : (
        <TextWidget
          text="Save a word from a song in Mimic and it will show up here."
          maxLines={3}
          style={{ fontSize: 14, color: "#cccccc", marginTop: 6 }}
        />
      )}
      {word?.reading ? (
        <TextWidget
          text={word.reading}
          maxLines={1}
          truncate="END"
          style={{ fontSize: 13, color: "#888888" }}
        />
      ) : null}
      {word ? (
        <TextWidget
          text={word.meaning}
          maxLines={2}
          truncate="END"
          style={{ fontSize: 16, color: "#ffffff", marginTop: 6 }}
        />
      ) : null}
      {word?.song ? (
        <TextWidget
          text={`♪ ${word.song}`}
          maxLines={1}
          truncate="END"
          style={{ fontSize: 11, color: "#777777", marginTop: 6 }}
        />
      ) : null}
    </FlexWidget>
  );
}
