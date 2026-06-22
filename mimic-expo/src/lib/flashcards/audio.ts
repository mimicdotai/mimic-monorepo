import {
  createAudioPlayer,
  setAudioModeAsync,
  type AudioPlayer,
} from "expo-audio";

let activePlayer: AudioPlayer | null = null;
let statusSubscription: { remove: () => void } | null = null;
let audioModeConfigured = false;

async function ensureAudioMode(): Promise<void> {
  if (audioModeConfigured) {
    return;
  }

  await setAudioModeAsync({
    playsInSilentMode: true,
    interruptionMode: "duckOthers",
  });
  audioModeConfigured = true;
}

function releaseActivePlayer(): void {
  if (statusSubscription) {
    statusSubscription.remove();
    statusSubscription = null;
  }

  if (activePlayer) {
    activePlayer.pause();
    activePlayer.remove();
    activePlayer = null;
  }
}

export async function playAudioUrl(url: string): Promise<void> {
  await ensureAudioMode();
  releaseActivePlayer();

  const player = createAudioPlayer(url);
  activePlayer = player;

  statusSubscription = player.addListener("playbackStatusUpdate", (status) => {
    if (status.didJustFinish) {
      releaseActivePlayer();
    }
  });

  player.play();
}

export async function stopActiveAudio(): Promise<void> {
  releaseActivePlayer();
}
