import 'package:shared_preferences/shared_preferences.dart';

class SettingsStore {
  static const _plateDigitKey = 'plate_digit';

  Future<int?> plateDigit() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getInt(_plateDigitKey);
  }

  Future<void> setPlateDigit(int digit) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt(_plateDigitKey, digit);
  }
}
