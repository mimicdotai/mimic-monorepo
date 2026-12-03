import { FontAwesome5 } from "@expo/vector-icons";
import { useRef } from "react";
import { Pressable, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { WebView } from "react-native-webview";

import { API_BASE_URL } from "../../lib/config";
import {
  attachYouTubeBridge,
  closeYouTubePlayer,
  handleYouTubeMessage,
  useYouTubePlayerMounted,
  useYouTubePlayerVisible,
} from "../../lib/youtube/player";

const PLAYER_URL = `${API_BASE_URL}/player/youtube`;
/** YouTube asks for a player of at least 200 by 200 points. */
const MIN_PLAYER_HEIGHT = 200;

/**
 * The app's YouTube player: a panel at the top of the screen that appears while a line of a
 * YouTube Music song plays, and goes away when the line ends or with its close button.
 * Mounted once, at the root.
 */
export function YouTubePlayerHost() {
  const mounted = useYouTubePlayerMounted();
  const visible = useYouTubePlayerVisible();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const webView = useRef<WebView>(null);

  if (!mounted) {
    return null;
  }

  const height = Math.max(Math.round((width * 9) / 16), MIN_PLAYER_HEIGHT);

  return (
    // Put away between lines by moving it off the screen: the page stays loaded, so the
    // next line starts at once. It is always paused while it is off the screen.
    <View
      className="absolute left-0 right-0 z-50 border-b border-white bg-black"
      style={{ top: visible ? 0 : -(height + insets.top + 100), paddingTop: insets.top }}
      pointerEvents={visible ? "auto" : "none"}
      accessibilityElementsHidden={!visible}
      importantForAccessibility={visible ? "auto" : "no-hide-descendants"}
    >
      <View style={{ height }}>
        <WebView
          ref={webView}
          source={{ uri: PLAYER_URL }}
          style={{ flex: 1, backgroundColor: "#000000" }}
          javaScriptEnabled
          domStorageEnabled
          allowsInlineMediaPlayback
          allowsFullscreenVideo={false}
          mediaPlaybackRequiresUserAction={false}
          onLoadEnd={() =>
            attachYouTubeBridge({
              run: (script) => webView.current?.injectJavaScript(script),
            })
          }
          onMessage={(event) => handleYouTubeMessage(event.nativeEvent.data)}
        />
      </View>
      <Pressable
        className="absolute right-2 h-10 w-10 items-center justify-center bg-black/80 active:opacity-70"
        style={{ top: insets.top + 8 }}
        onPress={closeYouTubePlayer}
        accessibilityRole="button"
        accessibilityLabel="Close the YouTube player"
      >
        <FontAwesome5 name="times" size={16} color="#ffffff" />
      </Pressable>
    </View>
  );
}
