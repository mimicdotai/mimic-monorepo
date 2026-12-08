import "expo-router/entry";

import { registerWidgetTaskHandler } from "react-native-android-widget";

import { widgetTaskHandler } from "./src/lib/widget/wordOfTheDay";

// The home-screen widget is drawn by this handler, also when the app is not open.
registerWidgetTaskHandler(widgetTaskHandler);
