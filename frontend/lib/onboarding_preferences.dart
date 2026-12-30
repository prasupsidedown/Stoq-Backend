import 'package:shared_preferences/shared_preferences.dart';

const _onboardingSeenKey = 'stoq.onboarding_seen';

Future<bool> hasSeenOnboarding() async {
  try {
    final preferences = await SharedPreferences.getInstance();
    return preferences.getBool(_onboardingSeenKey) ?? false;
  } on Exception {
    return false;
  }
}

Future<void> markOnboardingSeen() async {
  try {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool(_onboardingSeenKey, true);
  } on Exception {
    // Storage can be unavailable; login should still open.
  }
}
