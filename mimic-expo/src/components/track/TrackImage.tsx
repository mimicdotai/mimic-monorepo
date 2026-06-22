import { FontAwesome5 } from "@expo/vector-icons";
import { useEffect, useState } from "react";
import {
  Image,
  type ImageResizeMode,
  View,
  type ViewStyle,
} from "react-native";

import { getTrackImageUrl } from "../../lib/api/trackImages";
import { getAccessToken } from "../../lib/auth/token";

type TrackImageProps = {
  spotifyTrackId: string;
  className?: string;
  style?: ViewStyle;
  imageSize?: number;
  fallbackIconSize?: number;
  resizeMode?: ImageResizeMode;
};

export function TrackImage({
  spotifyTrackId,
  className = "h-14 w-14",
  style,
  imageSize = 300,
  fallbackIconSize = 18,
  resizeMode = "cover",
}: TrackImageProps) {
  const [source, setSource] = useState<{
    uri: string;
    headers: Record<string, string>;
  } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;

    setFailed(false);
    setSource(null);

    getAccessToken().then((token) => {
      if (cancelled || !token) {
        return;
      }

      setSource({
        uri: getTrackImageUrl(spotifyTrackId, { size: imageSize }),
        headers: { Authorization: `Bearer ${token}` },
      });
    });

    return () => {
      cancelled = true;
    };
  }, [spotifyTrackId, imageSize]);

  if (!source || failed) {
    return (
      <View
        className={`items-center justify-center bg-[#222222] ${className}`}
        style={style}
      >
        <FontAwesome5 name="music" size={fallbackIconSize} color="#666666" />
      </View>
    );
  }

  return (
    <Image
      source={source}
      className={className}
      style={style}
      resizeMode={resizeMode}
      onError={() => setFailed(true)}
    />
  );
}
