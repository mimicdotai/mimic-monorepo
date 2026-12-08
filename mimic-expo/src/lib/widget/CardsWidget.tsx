"use no memo";

// The widget library builds the widget by calling these functions itself, so they must stay
// plain: no hooks, and no fragments (<>…</>), which it cannot read.
import { FlexWidget, TextWidget } from "react-native-android-widget";

/** What the "cards left" widget shows. ``remaining`` is null when today's count is not known. */
export type CardsLeft = { remaining: number | null; reviewed: number };

/** The home-screen widget with how many cards are left to review today. Tapping opens Mimic. */
export function CardsWidget({ cards }: { cards: CardsLeft }) {
  const done = cards.remaining === 0;
  return (
    <FlexWidget
      clickAction="OPEN_APP"
      style={{
        height: "match_parent",
        width: "match_parent",
        backgroundColor: "#000000",
        borderRadius: 20,
        borderWidth: 1,
        borderColor: done ? "#1DB954" : "#333333",
        padding: 16,
        justifyContent: "center",
      }}
    >
      <TextWidget
        text="TODAY'S CARDS"
        style={{ fontSize: 10, fontWeight: "bold", color: "#1DB954", letterSpacing: 0.1 }}
      />
      {cards.remaining === null ? (
        <TextWidget
          text="Open Mimic to see today's cards."
          maxLines={3}
          style={{ fontSize: 14, color: "#cccccc", marginTop: 6 }}
        />
      ) : (
        <TextWidget
          text={done ? "✓" : String(cards.remaining)}
          maxLines={1}
          style={{
            fontSize: 44,
            fontWeight: "bold",
            color: done ? "#1DB954" : "#ffffff",
            marginTop: 2,
          }}
        />
      )}
      {cards.remaining !== null ? (
        <TextWidget
          text={
            done
              ? cards.reviewed > 0
                ? "All done for today"
                : "Nothing due today"
              : cards.remaining === 1
                ? "card left to review"
                : "cards left to review"
          }
          maxLines={1}
          style={{ fontSize: 14, color: "#ffffff" }}
        />
      ) : null}
      {cards.remaining !== null && cards.reviewed > 0 && !done ? (
        <TextWidget
          text={`${cards.reviewed} reviewed today`}
          maxLines={1}
          style={{ fontSize: 11, color: "#777777", marginTop: 6 }}
        />
      ) : null}
    </FlexWidget>
  );
}
