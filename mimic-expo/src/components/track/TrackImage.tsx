import { FontAwesome5 } from "@expo/vector-icons";
import { useEffect, useState } from "react";
import {
  Image,
  type ImageResizeMode,
  View,
  type ViewStyle,
} from "react-native";

import { fetchTrackImageUrl } from "../../lib/api/trackImages";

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
  const [source, setSource] = useState<{ uri: string } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;

    setFailed(false);
    setSource(null);

    fetchTrackImageUrl(spotifyTrackId, imageSize)
      .then((uri) => {
        if (!cancelled) {
          setSource({ uri });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setFailed(true);
        }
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
