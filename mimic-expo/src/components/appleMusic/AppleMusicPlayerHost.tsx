import { useRef } from "react";
import { View } from "react-native";
import { WebView } from "react-native-webview";

import { API_BASE_URL } from "../../lib/config";
import {
  attachAppleMusicBridge,
  handleAppleMusicMessage,
  useAppleMusicPlayerMounted,
} from "../../lib/appleMusic/player";

const PLAYER_URL = `${API_BASE_URL}/player/apple-music`;

/**
 * Apple's web player in a view nobody sees: it only makes sound. Loaded the first time a line
 * of an Apple Music song is played and kept from then on. Mounted once, at the root.
 */
export function AppleMusicPlayerHost() {
  const mounted = useAppleMusicPlayerMounted();
  const webView = useRef<WebView>(null);

  if (!mounted) {
    return null;
  }

  return (
    <View
      style={{ position: "absolute", left: 0, top: 0, width: 1, height: 1, opacity: 0 }}
      pointerEvents="none"
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <WebView
        ref={webView}
        source={{ uri: PLAYER_URL }}
        javaScriptEnabled
        domStorageEnabled
        // Apple Music songs are copy-protected; the view must be allowed to play them.
        allowsProtectedMedia
        allowsInlineMediaPlayback
        mediaPlaybackRequiresUserAction={false}
        onLoadEnd={() =>
          attachAppleMusicBridge({
            run: (script) => webView.current?.injectJavaScript(script),
          })
        }
        onMessage={(event) => handleAppleMusicMessage(event.nativeEvent.data)}
      />
    </View>
  );
}
