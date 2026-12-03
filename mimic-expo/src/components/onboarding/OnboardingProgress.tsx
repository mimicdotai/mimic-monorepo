import { Text, View } from "react-native";

const STEPS = 3;

/** "Step 2 of 3" with a three-part bar, shown at the top of each onboarding screen. */
export function OnboardingProgress({ step }: { step: 1 | 2 | 3 }) {
  return (
    <View accessibilityLabel={`Step ${step} of ${STEPS}`}>
      <View className="flex-row">
        {Array.from({ length: STEPS }, (_, index) => (
          <View
            key={index}
            className={`h-1 flex-1 ${index > 0 ? "ml-1.5" : ""} ${
              index < step ? "bg-[#1DB954]" : "bg-[#333333]"
            }`}
          />
        ))}
      </View>
      <Text className="mt-3 text-[11px] font-bold uppercase tracking-widest text-[#888888]">
        Step {step} of {STEPS}
      </Text>
    </View>
  );
}
