import { useEffect, useRef, type ReactNode } from "react";
import {
  AccessibilityInfo,
  Animated,
  Easing,
  Text,
  View,
  type ViewStyle,
} from "react-native";

/** The small moving pictures of the tutorial: each shows its step being done, on a loop. */
export type DemoKind =
  | "songs"
  | "search"
  | "bar"
  | "tabs"
  | "tap"
  | "drag"
  | "play"
  | "save"
  | "colours"
  | "decks"
  | "flip"
  | "rate"
  | "return"
  | "days"
  | "dictionary"
  | "lookup"
  | "sentence"
  | "link";

const W = 256;
const H = 150;
const GREEN = "#1DB954";
type P = Animated.Value;

/** 0 to 1 over and over. With Reduce Motion on it rests near the end, where the step is done. */
function useLoop(duration: number): P {
  const p = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    let stopped = false;
    AccessibilityInfo.isReduceMotionEnabled()
      .catch(() => false)
      .then((reduce) => {
        if (stopped) {
          return;
        }
        if (reduce) {
          p.setValue(0.9);
          return;
        }
        loop = Animated.loop(
          Animated.timing(p, {
            toValue: 1,
            duration,
            easing: Easing.linear,
            useNativeDriver: true,
          }),
        );
        loop.start();
      });
    return () => {
      stopped = true;
      loop?.stop();
    };
  }, [p, duration]);
  return p;
}

/** Hidden until `from`, shown by `to`, gone again as the loop ends. */
const on = (p: P, from: number, to: number) =>
  p.interpolate({
    inputRange: [0, from, to, 0.95, 1],
    outputRange: [0, 0, 1, 1, 0],
  });
/** Shown from the start, hidden by `to`. */
const off = (p: P, from: number, to: number) =>
  p.interpolate({
    inputRange: [0, from, to, 0.95, 1],
    outputRange: [1, 1, 0, 0, 1],
  });

function Box({
  x,
  y,
  w,
  h,
  style,
  children,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  style?: ViewStyle;
  children?: ReactNode;
}) {
  return (
    <View
      style={[
        {
          position: "absolute",
          left: x,
          top: y,
          width: w,
          height: h,
          alignItems: "center",
          justifyContent: "center",
        },
        style,
      ]}
    >
      {children}
    </View>
  );
}

/** A layer over a box that fades in: a highlight, a fill, a new label. */
function Layer({
  opacity,
  style,
  children,
}: {
  opacity: Animated.AnimatedInterpolation<number>;
  style?: ViewStyle;
  children?: ReactNode;
}) {
  return (
    <Animated.View
      style={[
        {
          position: "absolute",
          left: 0,
          top: 0,
          right: 0,
          bottom: 0,
          alignItems: "center",
          justifyContent: "center",
          opacity,
        },
        style,
      ]}
    >
      {children}
    </Animated.View>
  );
}

/** The finger: moves between the points given, and dips when it presses. */
function Finger({
  p,
  path,
}: {
  p: P;
  path: { at: number; x: number; y: number; press?: boolean }[];
}) {
  const at = [0, ...path.map((point) => point.at), 1];
  const xs = [
    path[0].x,
    ...path.map((point) => point.x),
    path[path.length - 1].x,
  ];
  const ys = [
    path[0].y,
    ...path.map((point) => point.y),
    path[path.length - 1].y,
  ];
  const scale = [1, ...path.map((point) => (point.press ? 0.7 : 1)), 1];
  return (
    <Animated.View
      style={{
        position: "absolute",
        left: -11,
        top: -11,
        width: 22,
        height: 22,
        borderRadius: 11,
        backgroundColor: "#ffffff",
        opacity: 0.85,
        transform: [
          { translateX: p.interpolate({ inputRange: at, outputRange: xs }) },
          { translateY: p.interpolate({ inputRange: at, outputRange: ys }) },
          { scale: p.interpolate({ inputRange: at, outputRange: scale }) },
        ],
      }}
    />
  );
}

const label = (size: number, color = "#ffffff", bold = true) => ({
  fontSize: size,
  color,
  fontWeight: bold ? ("700" as const) : ("400" as const),
});
/** When each tab's name shows while the marker rests on it. */
const TAB_FADES = [
  { inputRange: [0, 0.21, 0.25, 1], outputRange: [1, 1, 0, 0] },
  {
    inputRange: [0, 0.25, 0.29, 0.46, 0.5, 1],
    outputRange: [0, 0, 1, 1, 0, 0],
  },
  {
    inputRange: [0, 0.5, 0.54, 0.71, 0.75, 1],
    outputRange: [0, 0, 1, 1, 0, 0],
  },
  { inputRange: [0, 0.75, 0.79, 1], outputRange: [0, 0, 1, 1] },
];
const LINE = ["夜の", "窓に", "言葉が", "とける"];
const chipX = (index: number) => 6 + index * 62;
const outline: ViewStyle = { borderWidth: 1, borderColor: "#3a3a3a" };

/** A made-up lyric line as four words, each with a highlight that can be switched on. */
function Lyric({
  p,
  lit,
  color = GREEN,
  y = 22,
}: {
  p: P;
  lit: (index: number) => Animated.AnimatedInterpolation<number> | null;
  color?: string | string[];
  y?: number;
}) {
  return (
    <>
      {LINE.map((word, index) => {
        const opacity = lit(index);
        const tint = Array.isArray(color) ? color[index] : color;
        return (
          <Box key={word} x={chipX(index)} y={y} w={56} h={36} style={outline}>
            <Text style={label(16)}>{word}</Text>
            {opacity ? (
              <Layer
                opacity={opacity}
                style={{
                  borderWidth: 2,
                  borderColor: tint,
                  backgroundColor: "#000000",
                }}
              >
                <Text style={label(16, tint)}>{word}</Text>
              </Layer>
            ) : null}
          </Box>
        );
      })}
      <Box x={0} y={y + 42} w={W} h={18}>
        <Text style={label(11, "#9a9a9a", false)}>
          The words melt into the night window
        </Text>
      </Box>
    </>
  );
}

function Rows({ texts, y = 44 }: { texts: string[]; y?: number }) {
  return (
    <>
      {texts.map((text, index) => (
        <Box
          key={text}
          x={12}
          y={y + index * 32}
          w={W - 24}
          h={28}
          style={{ ...outline, alignItems: "flex-start", paddingLeft: 10 }}
        >
          <Text style={label(12)}>{text}</Text>
        </Box>
      ))}
    </>
  );
}

function Scene({ kind, p }: { kind: DemoKind; p: P }) {
  switch (kind) {
    case "songs":
      return (
        <>
          <Box
            x={12}
            y={10}
            w={W - 24}
            h={26}
            style={{ backgroundColor: "#ffffff" }}
          >
            <Text style={label(12, "#000000")}>My playlist ▾</Text>
          </Box>
          <Rows texts={["Night Window", "Paper Moon", "Slow Train Home"]} />
          <Box x={12} y={76} w={W - 24} h={28}>
            <Layer
              opacity={on(p, 0.45, 0.55)}
              style={{
                backgroundColor: GREEN,
                alignItems: "flex-start",
                paddingLeft: 10,
              }}
            >
              <Text style={label(12, "#000000")}>Paper Moon ›</Text>
            </Layer>
          </Box>
          <Finger
            p={p}
            path={[
              { at: 0.1, x: 210, y: 130 },
              { at: 0.4, x: 190, y: 92 },
              { at: 0.5, x: 190, y: 92, press: true },
              { at: 0.6, x: 190, y: 92 },
            ]}
          />
        </>
      );
    case "search":
      return (
        <>
          <Box
            x={12}
            y={10}
            w={W - 24}
            h={28}
            style={{
              ...outline,
              borderColor: "#ffffff",
              alignItems: "flex-start",
              paddingLeft: 10,
            }}
          >
            <Text style={label(12, "#666666", false)}>
              Search songs or lyrics
            </Text>
            <Layer
              opacity={on(p, 0.2, 0.3)}
              style={{
                backgroundColor: "#000000",
                alignItems: "flex-start",
                paddingLeft: 10,
              }}
            >
              <Text style={label(12)}>moon</Text>
            </Layer>
          </Box>
          <Rows texts={["Night Window", "Paper Moon", "Slow Train Home"]} />
          <Box x={12} y={44} w={W - 24} h={28}>
            <Layer
              opacity={on(p, 0.35, 0.5)}
              style={{ backgroundColor: "#000000" }}
            />
          </Box>
          <Box x={12} y={108} w={W - 24} h={28}>
            <Layer
              opacity={on(p, 0.35, 0.5)}
              style={{ backgroundColor: "#000000" }}
            />
          </Box>
          <Box x={12} y={76} w={W - 24} h={28}>
            <Layer
              opacity={on(p, 0.4, 0.5)}
              style={{ borderWidth: 2, borderColor: GREEN }}
            />
          </Box>
        </>
      );
    case "bar":
      return (
        <>
          <Box
            x={16}
            y={30}
            w={W - 32}
            h={84}
            style={{
              backgroundColor: "#ffffff",
              alignItems: "flex-start",
              paddingLeft: 14,
            }}
          >
            <Text style={label(15, "#000000")}>Daily Flashcards</Text>
            <View
              style={{
                marginTop: 10,
                width: 150,
                height: 8,
                backgroundColor: "#cccccc",
              }}
            >
              <Animated.View
                style={{
                  width: 150,
                  height: 8,
                  backgroundColor: GREEN,
                  transform: [
                    {
                      translateX: p.interpolate({
                        inputRange: [0, 0.15, 0.75, 1],
                        outputRange: [-75, -75, 0, 0],
                      }),
                    },
                    {
                      scaleX: p.interpolate({
                        inputRange: [0, 0.15, 0.75, 1],
                        outputRange: [0.001, 0.001, 1, 1],
                      }),
                    },
                  ],
                }}
              />
            </View>
          </Box>
          <Box x={186} y={54} w={54} h={30}>
            <Layer opacity={off(p, 0.4, 0.45)}>
              <Text style={label(15, "#000000")}>0/5</Text>
            </Layer>
            <Layer
              opacity={p.interpolate({
                inputRange: [0, 0.4, 0.45, 0.7, 0.75, 1],
                outputRange: [0, 0, 1, 1, 0, 0],
              })}
            >
              <Text style={label(15, "#000000")}>3/5</Text>
            </Layer>
            <Layer opacity={on(p, 0.7, 0.75)}>
              <Text style={label(15, "#000000")}>5/5</Text>
            </Layer>
          </Box>
        </>
      );
    case "tabs": {
      const names = ["Home", "Vocabulary", "Dictionary", "Settings"];
      return (
        <>
          <Box x={0} y={24} w={W} h={50}>
            {names.map((name, index) => (
              <Layer key={name} opacity={p.interpolate(TAB_FADES[index])}>
                <Text style={label(20)}>{name}</Text>
              </Layer>
            ))}
          </Box>
          {names.map((name, index) => (
            <Box
              key={name}
              x={index * 64}
              y={100}
              w={64}
              h={40}
              style={{ borderTopWidth: 1, borderColor: "#3a3a3a" }}
            >
              <Text style={label(9, "#9a9a9a")}>{name}</Text>
            </Box>
          ))}
          <Animated.View
            style={{
              position: "absolute",
              left: 0,
              top: 100,
              width: 64,
              height: 3,
              backgroundColor: GREEN,
              transform: [
                {
                  translateX: p.interpolate({
                    inputRange: [0, 0.24, 0.25, 0.49, 0.5, 0.74, 0.75, 1],
                    outputRange: [0, 0, 64, 64, 128, 128, 192, 192],
                  }),
                },
              ],
            }}
          />
        </>
      );
    }
    case "tap":
      return (
        <>
          <Lyric
            p={p}
            lit={(index) => (index === 2 ? on(p, 0.35, 0.42) : null)}
          />
          <Box x={64} y={92} w={128} h={44}>
            <Layer
              opacity={on(p, 0.42, 0.52)}
              style={{ backgroundColor: "#ffffff" }}
            >
              <Text style={label(14, "#000000")}>言葉 · word</Text>
            </Layer>
          </Box>
          <Finger
            p={p}
            path={[
              { at: 0.08, x: 60, y: 130 },
              { at: 0.3, x: chipX(2) + 28, y: 48 },
              { at: 0.38, x: chipX(2) + 28, y: 48, press: true },
              { at: 0.46, x: chipX(2) + 28, y: 48 },
            ]}
          />
        </>
      );
    case "drag":
      return (
        <>
          <Lyric
            p={p}
            lit={(index) =>
              index === 0
                ? null
                : on(p, 0.2 + index * 0.13, 0.26 + index * 0.13)
            }
          />
          <Box x={48} y={96} w={160} h={36}>
            <Layer
              opacity={on(p, 0.66, 0.74)}
              style={{ backgroundColor: "#ffffff" }}
            >
              <Text style={label(12, "#000000")}>
                the words melt into the window
              </Text>
            </Layer>
          </Box>
          <Finger
            p={p}
            path={[
              { at: 0.1, x: chipX(1) + 28, y: 100 },
              { at: 0.25, x: chipX(1) + 28, y: 48, press: true },
              { at: 0.62, x: chipX(3) + 40, y: 48, press: true },
              { at: 0.7, x: chipX(3) + 40, y: 60 },
            ]}
          />
        </>
      );
    case "play":
      return (
        <>
          <Lyric
            p={p}
            y={14}
            lit={(index) =>
              p.interpolate({
                inputRange: [
                  0,
                  0.28 + index * 0.14,
                  0.32 + index * 0.14,
                  0.42 + index * 0.14,
                  Math.min(0.46 + index * 0.14, 0.94),
                  1,
                ],
                outputRange: [0, 0, 1, 1, 0, 0],
              })
            }
          />
          <Box
            x={58}
            y={96}
            w={140}
            h={38}
            style={{ borderWidth: 1, borderColor: GREEN }}
          >
            <Text style={label(13, GREEN)}>▶ Play line</Text>
            <Layer
              opacity={p.interpolate({
                inputRange: [0, 0.18, 0.24, 0.9, 0.95, 1],
                outputRange: [0, 0, 1, 1, 0, 0],
              })}
              style={{ backgroundColor: GREEN }}
            >
              <Text style={label(13, "#000000")}>❚❚ Playing</Text>
            </Layer>
          </Box>
          <Finger
            p={p}
            path={[
              { at: 0.05, x: 220, y: 140 },
              { at: 0.16, x: 150, y: 116 },
              { at: 0.22, x: 150, y: 116, press: true },
              { at: 0.3, x: 220, y: 140 },
            ]}
          />
        </>
      );
    case "save":
      return (
        <>
          <Box
            x={64}
            y={10}
            w={128}
            h={34}
            style={{ backgroundColor: "#ffffff" }}
          >
            <Text style={label(13, "#000000")}>言葉 · word</Text>
          </Box>
          <Box
            x={48}
            y={52}
            w={160}
            h={36}
            style={{ borderWidth: 1, borderColor: "#ffffff" }}
          >
            <Text style={label(13)}>+ Create flash card</Text>
          </Box>
          <Animated.View
            style={{
              position: "absolute",
              left: 58,
              top: 96,
              width: 140,
              height: 44,
              backgroundColor: GREEN,
              alignItems: "center",
              justifyContent: "center",
              opacity: on(p, 0.42, 0.52),
              transform: [
                {
                  translateY: p.interpolate({
                    inputRange: [0, 0.42, 0.55, 1],
                    outputRange: [30, 30, 0, 0],
                  }),
                },
              ],
            }}
          >
            <Text style={label(13, "#000000")}>✓ Saved to Vocabulary</Text>
          </Animated.View>
          <Finger
            p={p}
            path={[
              { at: 0.08, x: 220, y: 130 },
              { at: 0.3, x: 150, y: 72 },
              { at: 0.38, x: 150, y: 72, press: true },
              { at: 0.46, x: 220, y: 130 },
            ]}
          />
        </>
      );
    case "colours":
      return (
        <>
          <Lyric
            p={p}
            color={["#4da3ff", "#ff9f43", GREEN, "#ff5a5a"]}
            lit={(index) => on(p, 0.12 + index * 0.15, 0.2 + index * 0.15)}
          />
          {["noun", "particle", "saved", "verb"].map((name, index) => (
            <Box key={name} x={chipX(index)} y={96} w={56} h={20}>
              <Layer opacity={on(p, 0.16 + index * 0.15, 0.24 + index * 0.15)}>
                <Text
                  style={label(
                    10,
                    ["#4da3ff", "#ff9f43", GREEN, "#ff5a5a"][index],
                  )}
                >
                  {name}
                </Text>
              </Layer>
            </Box>
          ))}
        </>
      );
    case "decks":
      return (
        <>
          <Box
            x={12}
            y={56}
            w={112}
            h={80}
            style={{ borderWidth: 1, borderColor: "#ffffff" }}
          >
            <Text style={label(13)}>Vocabulary</Text>
            <Text style={label(10, "#9a9a9a", false)}>single words</Text>
          </Box>
          <Box
            x={132}
            y={56}
            w={112}
            h={80}
            style={{ borderWidth: 1, borderColor: "#ffffff" }}
          >
            <Text style={label(13)}>Phrases</Text>
            <Text style={label(10, "#9a9a9a", false)}>whole lines</Text>
          </Box>
          <Animated.View
            style={{
              position: "absolute",
              left: 40,
              top: 8,
              width: 56,
              height: 28,
              backgroundColor: GREEN,
              alignItems: "center",
              justifyContent: "center",
              opacity: p.interpolate({
                inputRange: [0, 0.05, 0.3, 0.4, 1],
                outputRange: [0, 1, 1, 0, 0],
              }),
              transform: [
                {
                  translateY: p.interpolate({
                    inputRange: [0, 0.1, 0.35, 1],
                    outputRange: [0, 0, 60, 60],
                  }),
                },
              ],
            }}
          >
            <Text style={label(13, "#000000")}>言葉</Text>
          </Animated.View>
          <Animated.View
            style={{
              position: "absolute",
              left: 142,
              top: 8,
              width: 92,
              height: 28,
              backgroundColor: GREEN,
              alignItems: "center",
              justifyContent: "center",
              opacity: p.interpolate({
                inputRange: [0, 0.45, 0.5, 0.75, 0.85, 1],
                outputRange: [0, 0, 1, 1, 0, 0],
              }),
              transform: [
                {
                  translateY: p.interpolate({
                    inputRange: [0, 0.55, 0.8, 1],
                    outputRange: [0, 0, 60, 60],
                  }),
                },
              ],
            }}
          >
            <Text style={label(12, "#000000")}>夜の窓に言葉が</Text>
          </Animated.View>
        </>
      );
    case "flip":
      return (
        <>
          <Box x={48} y={8} w={160} h={78} style={outline}>
            <Text style={label(28)}>言葉</Text>
            <Layer
              opacity={on(p, 0.45, 0.55)}
              style={{ backgroundColor: "#000000" }}
            >
              <Text style={label(10, GREEN)}>ANSWER</Text>
              <Text style={label(22)}>word</Text>
            </Layer>
          </Box>
          <Box
            x={48}
            y={98}
            w={160}
            h={38}
            style={{ backgroundColor: "#ffffff" }}
          >
            <Text style={label(13, "#000000")}>Show answer</Text>
          </Box>
          <Finger
            p={p}
            path={[
              { at: 0.1, x: 225, y: 140 },
              { at: 0.32, x: 150, y: 118 },
              { at: 0.42, x: 150, y: 118, press: true },
              { at: 0.5, x: 225, y: 140 },
            ]}
          />
        </>
      );
    case "rate": {
      const buttons = [
        ["Again", "#ff4444"],
        ["Hard", "#4da3ff"],
        ["Good", GREEN],
        ["Easy", "#9b59b6"],
      ];
      return (
        <>
          <Animated.View
            style={{
              position: "absolute",
              left: 48,
              top: 8,
              width: 160,
              height: 70,
              borderWidth: 1,
              borderColor: "#3a3a3a",
              alignItems: "center",
              justifyContent: "center",
              transform: [
                {
                  translateX: p.interpolate({
                    inputRange: [0, 0.45, 0.6, 1],
                    outputRange: [0, 0, -280, -280],
                  }),
                },
              ],
            }}
          >
            <Text style={label(22)}>word</Text>
          </Animated.View>
          <Animated.View
            style={{
              position: "absolute",
              left: 48,
              top: 8,
              width: 160,
              height: 70,
              borderWidth: 1,
              borderColor: "#3a3a3a",
              alignItems: "center",
              justifyContent: "center",
              transform: [
                {
                  translateX: p.interpolate({
                    inputRange: [0, 0.5, 0.65, 1],
                    outputRange: [280, 280, 0, 0],
                  }),
                },
              ],
            }}
          >
            <Text style={label(26)}>約束</Text>
          </Animated.View>
          {buttons.map(([name, color], index) => (
            <Box
              key={name}
              x={6 + index * 62}
              y={92}
              w={56}
              h={44}
              style={{ backgroundColor: color }}
            >
              <Text style={label(12, "#000000")}>{name}</Text>
            </Box>
          ))}
          <Finger
            p={p}
            path={[
              { at: 0.1, x: 230, y: 145 },
              { at: 0.3, x: 6 + 2 * 62 + 28, y: 116 },
              { at: 0.4, x: 6 + 2 * 62 + 28, y: 116, press: true },
              { at: 0.5, x: 230, y: 145 },
            ]}
          />
        </>
      );
    }
    case "return": {
      const stops = ["1 min", "1 day", "4 days", "2 weeks"];
      return (
        <>
          <Box
            x={28}
            y={69}
            w={200}
            h={2}
            style={{ backgroundColor: "#3a3a3a" }}
          />
          {stops.map((name, index) => (
            <Box key={name} x={index * 64} y={84} w={64} h={40}>
              <View
                style={{
                  position: "absolute",
                  top: -20,
                  width: 2,
                  height: 12,
                  backgroundColor: "#666666",
                }}
              />
              <Text style={label(11, "#9a9a9a")}>{name}</Text>
              <Layer
                opacity={on(p, 0.12 + index * 0.2, 0.18 + index * 0.2)}
                style={{ backgroundColor: "#000000" }}
              >
                <Text style={label(11, GREEN)}>{name}</Text>
              </Layer>
            </Box>
          ))}
          <Animated.View
            style={{
              position: "absolute",
              left: 10,
              top: 46,
              width: 44,
              height: 26,
              backgroundColor: GREEN,
              alignItems: "center",
              justifyContent: "center",
              transform: [
                {
                  translateX: p.interpolate({
                    inputRange: [0, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 1],
                    outputRange: [0, 0, 64, 64, 128, 128, 192, 192],
                  }),
                },
              ],
            }}
          >
            <Text style={label(12, "#000000")}>言葉</Text>
          </Animated.View>
          <Box x={0} y={12} w={W} h={20}>
            <Text style={label(11, "#9a9a9a", false)}>
              each time you know it, it waits longer
            </Text>
          </Box>
        </>
      );
    }
    case "days":
      return (
        <>
          {["M", "T", "W", "T", "F", "S", "S"].map((day, index) => (
            <Box
              key={index}
              x={9 + index * 34}
              y={36}
              w={30}
              h={44}
              style={outline}
            >
              <Text style={label(12, "#9a9a9a")}>{day}</Text>
              <Layer
                opacity={on(p, 0.08 + index * 0.1, 0.13 + index * 0.1)}
                style={{ backgroundColor: GREEN }}
              >
                <Text style={label(12, "#000000")}>✓</Text>
              </Layer>
            </Box>
          ))}
          <Box x={0} y={96} w={W} h={24}>
            <Layer opacity={on(p, 0.75, 0.82)}>
              <Text style={label(14, GREEN)}>7 day streak</Text>
            </Layer>
          </Box>
        </>
      );
    case "dictionary":
      return (
        <>
          {[
            ["言葉", 1],
            ["夜", 0.7],
            ["窓", 0.45],
            ["約束", 0.3],
          ].map(([word, size], index) => (
            <Box
              key={word as string}
              x={12}
              y={10 + index * 33}
              w={W - 24}
              h={28}
              style={{ alignItems: "flex-start" }}
            >
              <Text style={[label(14), { width: 52 }]}>{word}</Text>
              <Animated.View
                style={{
                  position: "absolute",
                  left: 56,
                  top: 9,
                  width: 170 * (size as number),
                  height: 10,
                  backgroundColor: index === 0 ? GREEN : "#666666",
                  transform: [
                    {
                      translateX: p.interpolate({
                        inputRange: [
                          0,
                          0.1 + index * 0.08,
                          0.4 + index * 0.08,
                          1,
                        ],
                        outputRange: [
                          -85 * (size as number),
                          -85 * (size as number),
                          0,
                          0,
                        ],
                      }),
                    },
                    {
                      scaleX: p.interpolate({
                        inputRange: [
                          0,
                          0.1 + index * 0.08,
                          0.4 + index * 0.08,
                          1,
                        ],
                        outputRange: [0.001, 0.001, 1, 1],
                      }),
                    },
                  ],
                }}
              />
            </Box>
          ))}
        </>
      );
    case "lookup":
      return (
        <>
          <Box
            x={12}
            y={10}
            w={W - 24}
            h={28}
            style={{
              ...outline,
              borderColor: "#ffffff",
              alignItems: "flex-start",
              paddingLeft: 10,
            }}
          >
            <Text style={label(12, "#666666", false)}>
              Search a word or meaning
            </Text>
            <Layer
              opacity={on(p, 0.15, 0.25)}
              style={{
                backgroundColor: "#000000",
                alignItems: "flex-start",
                paddingLeft: 10,
              }}
            >
              <Text style={label(12)}>promise</Text>
            </Layer>
          </Box>
          <Box x={12} y={48} w={W - 24} h={40}>
            <Layer
              opacity={on(p, 0.3, 0.4)}
              style={{
                borderWidth: 1,
                borderColor: "#ffffff",
                alignItems: "flex-start",
                paddingLeft: 10,
              }}
            >
              <Text style={label(15)}>約束 · promise</Text>
            </Layer>
          </Box>
          <Box x={12} y={96} w={112} h={34}>
            <Layer
              opacity={on(p, 0.62, 0.7)}
              style={{ borderWidth: 1, borderColor: GREEN }}
            >
              <Text style={label(11, GREEN)}>In 3 songs</Text>
            </Layer>
          </Box>
          <Box x={132} y={96} w={112} h={34}>
            <Layer
              opacity={on(p, 0.66, 0.74)}
              style={{ backgroundColor: "#ffffff" }}
            >
              <Text style={label(11, "#000000")}>+ Make a card</Text>
            </Layer>
          </Box>
          <Finger
            p={p}
            path={[
              { at: 0.3, x: 220, y: 140 },
              { at: 0.48, x: 180, y: 68 },
              { at: 0.56, x: 180, y: 68, press: true },
              { at: 0.64, x: 220, y: 140 },
            ]}
          />
        </>
      );
    case "sentence":
    case "link": {
      const tiles = ["私は", "行き", "たい"];
      const linked = kind === "link";
      return (
        <>
          <Box
            x={12}
            y={8}
            w={W - 24}
            h={28}
            style={{
              ...outline,
              borderColor: "#ffffff",
              alignItems: "flex-start",
              paddingLeft: 10,
            }}
          >
            <Text style={label(12, "#666666", false)}>Type in English</Text>
            <Layer
              opacity={on(p, 0.08, 0.16)}
              style={{
                backgroundColor: "#000000",
                alignItems: "flex-start",
                paddingLeft: 10,
              }}
            >
              <Text style={label(12)}>I want to go</Text>
            </Layer>
          </Box>
          {tiles.map((tile, index) => (
            <Box key={tile} x={28 + index * 68} y={48} w={62} h={40}>
              <Layer
                opacity={on(p, 0.2 + index * 0.1, 0.27 + index * 0.1)}
                style={{
                  borderWidth: 1,
                  borderColor: linked && index === 1 ? GREEN : "#ffffff",
                }}
              >
                <Text
                  style={label(15, linked && index === 1 ? GREEN : "#ffffff")}
                >
                  {tile}
                </Text>
              </Layer>
            </Box>
          ))}
          <Box x={38} y={98} w={180} h={36}>
            <Layer
              opacity={on(p, linked ? 0.7 : 0.55, linked ? 0.78 : 0.63)}
              style={{ backgroundColor: linked ? GREEN : "#ffffff" }}
            >
              <Text style={label(12, "#000000")}>
                {linked ? "Sung in “Paper Moon” ›" : "I · go · want to"}
              </Text>
            </Layer>
          </Box>
          {linked ? (
            <Finger
              p={p}
              path={[
                { at: 0.4, x: 225, y: 140 },
                { at: 0.56, x: 28 + 68 + 31, y: 72 },
                { at: 0.64, x: 28 + 68 + 31, y: 72, press: true },
                { at: 0.72, x: 225, y: 140 },
              ]}
            />
          ) : null}
        </>
      );
    }
  }
}

/** One step's moving picture. It is decoration for the text under it, so screen readers skip it. */
export function TutorialDemo({ kind }: { kind: DemoKind }) {
  const p = useLoop(kind === "tabs" ? 6000 : 4200);
  return (
    <View
      style={{
        width: W,
        height: H,
        alignSelf: "center",
        borderWidth: 1,
        borderColor: "#2c2c2c",
        overflow: "hidden",
        backgroundColor: "#000000",
      }}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <Scene kind={kind} p={p} />
    </View>
  );
}
