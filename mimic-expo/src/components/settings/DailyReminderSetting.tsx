import { useEffect, useState } from "react";
import { Alert, Pressable, Switch, Text, View } from "react-native";

import {
  type DailyReminder,
  DEFAULT_REMINDER,
  formatReminderTime,
  loadReminder,
  REMINDER_TIMES,
  saveReminder,
} from "../../lib/reminders/dailyReminder";

/** The daily reminder: a switch, and when it is on, the time to be reminded at. */
export function DailyReminderSetting() {
  const [reminder, setReminder] = useState<DailyReminder>(DEFAULT_REMINDER);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadReminder().then((saved) => {
      if (!cancelled) {
        setReminder(saved);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const change = async (next: DailyReminder) => {
    if (isSaving) {
      return;
    }
    setIsSaving(true);
    setReminder(next);
    try {
      if ((await saveReminder(next)) === "denied") {
        setReminder({ ...next, enabled: false });
        Alert.alert(
          "Notifications are off",
          "Allow notifications for Mimic in your phone's settings, then turn the reminder on again.",
        );
      }
    } catch {
      setReminder({ ...next, enabled: false });
      Alert.alert("Could not set the reminder", "Please try again.");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <View className="mb-3 border border-white px-4 py-4">
      <View className="flex-row items-center">
        <View className="flex-1 pr-3">
          <Text className="text-[17px] font-bold text-white">Daily reminder</Text>
          <Text className="mt-1 text-[13px] text-[#888888]">
            A notification once a day to review your cards
          </Text>
        </View>
        <Switch
          value={reminder.enabled}
          onValueChange={(enabled) => void change({ ...reminder, enabled })}
          trackColor={{ false: "#333333", true: "#1DB954" }}
          thumbColor="#ffffff"
          accessibilityLabel="Daily reminder"
        />
      </View>
      {reminder.enabled ? (
        <View className="mt-4 flex-row flex-wrap" accessibilityLabel="Reminder time">
          {REMINDER_TIMES.map((time) => {
            const label = formatReminderTime(time);
            const selected = time.hour === reminder.hour && time.minute === reminder.minute;
            return (
              <Pressable
                key={label}
                className={`mb-2 mr-2 border px-3 py-2 active:opacity-80 ${
                  selected ? "border-white bg-white" : "border-[#444444]"
                }`}
                onPress={() => void change({ ...reminder, ...time })}
                accessibilityRole="radio"
                accessibilityState={{ selected }}
                accessibilityLabel={`Remind me at ${label}`}
              >
                <Text className={`text-[14px] font-bold ${selected ? "text-black" : "text-white"}`}>
                  {label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}
