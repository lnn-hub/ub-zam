import 'package:shared_preferences/shared_preferences.dart';

class SettingsStore {
  static const _plateDigitKey = 'plate_digit';
  static const _shareTrafficKey = 'share_traffic';

  Future<int?> plateDigit() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getInt(_plateDigitKey);
  }

  Future<void> setPlateDigit(int digit) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt(_plateDigitKey, digit);
  }

  /// null = хэрэглэгчээс хараахан асуугаагүй.
  Future<bool?> shareTraffic() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(_shareTrafficKey);
  }

  Future<void> setShareTraffic(bool value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_shareTrafficKey, value);
  }
}
