import * as Notifications from "expo-notifications";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

/** A notification once a day, at a time the learner picks, to come back and review. */
export type DailyReminder = { enabled: boolean; hour: number; minute: number };

export const DEFAULT_REMINDER: DailyReminder = { enabled: false, hour: 19, minute: 0 };
/** The times offered; a short list is quicker to pick from on a phone than a clock. */
export const REMINDER_TIMES: { hour: number; minute: number }[] = [
  { hour: 8, minute: 0 },
  { hour: 12, minute: 30 },
  { hour: 17, minute: 0 },
  { hour: 19, minute: 0 },
  { hour: 21, minute: 0 },
];

const STORAGE_KEY = "daily_reminder";
const CHANNEL_ID = "daily-reminder";

export function formatReminderTime(time: { hour: number; minute: number }): string {
  return `${String(time.hour).padStart(2, "0")}:${String(time.minute).padStart(2, "0")}`;
}

/** The reminder as last saved on this phone. It is a per-device choice, so it stays here. */
export async function loadReminder(): Promise<DailyReminder> {
  try {
    const raw = await SecureStore.getItemAsync(STORAGE_KEY);
    if (!raw) {
      return DEFAULT_REMINDER;
    }
    const saved = JSON.parse(raw) as Partial<DailyReminder>;
    const hour = Number(saved.hour);
    const minute = Number(saved.minute);
    if (!Number.isInteger(hour) || hour < 0 || hour > 23 || !Number.isInteger(minute) || minute < 0 || minute > 59) {
      return DEFAULT_REMINDER;
    }
    return { enabled: saved.enabled === true, hour, minute };
  } catch {
    return DEFAULT_REMINDER;
  }
}

async function ensurePermission(): Promise<boolean> {
  if (Platform.OS === "android") {
    // Android only asks for permission once the app has a notification channel.
    await Notifications.setNotificationChannelAsync(CHANNEL_ID, {
      name: "Daily reminder",
      importance: Notifications.AndroidImportance.DEFAULT,
    });
  }
  const current = await Notifications.getPermissionsAsync();
  if (current.granted) {
    return true;
  }
  if (!current.canAskAgain) {
    return false;
  }
  return (await Notifications.requestPermissionsAsync()).granted;
}

/**
 * Save the reminder and (re)schedule it. Returns "denied" when notifications are not
 * allowed for the app, in which case the reminder is saved as off.
 */
export async function saveReminder(reminder: DailyReminder): Promise<"saved" | "denied"> {
  await Notifications.cancelAllScheduledNotificationsAsync();
  let enabled = reminder.enabled;
  if (enabled && !(await ensurePermission())) {
    enabled = false;
  }
  if (enabled) {
    await Notifications.scheduleNotificationAsync({
      content: {
        title: "Time for today's cards",
        body: "A few minutes with your songs keeps your streak going.",
      },
      trigger: {
        type: Notifications.SchedulableTriggerInputTypes.DAILY,
        hour: reminder.hour,
        minute: reminder.minute,
        channelId: CHANNEL_ID,
      },
    });
  }
  await SecureStore.setItemAsync(STORAGE_KEY, JSON.stringify({ ...reminder, enabled }));
  return reminder.enabled && !enabled ? "denied" : "saved";
}
