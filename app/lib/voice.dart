import 'package:flutter_tts/flutter_tts.dart';

/// Дуут заавар.
///
/// Ихэнх Android утсанд монгол (mn-MN) дуу хоолой суугаагүй байдаг. Тэр үед [available]
/// false болж, заавар зөвхөн дэлгэцэнд томоор гарна. Дараагийн алхам: "300 метрийн
/// дараа", "баруун тийш эргэнэ үү" гэх мэт хэллэгүүдийг урьдчилан бичүүлж (эсвэл монгол
/// TTS үйлчилгээгээр үүсгэж) аппад хадгалаад, энд залгаж тоглуулна.
class Voice {
  final FlutterTts _tts = FlutterTts();
  bool available = false;

  Future<void> init() async {
    try {
      final ok = await _tts.isLanguageAvailable('mn-MN');
      available = ok == true || ok == 1;
      if (available) {
        await _tts.setLanguage('mn-MN');
        await _tts.setSpeechRate(0.5);
      }
    } catch (_) {
      available = false;
    }
  }

  Future<void> say(String text) async {
    if (!available) return;
    await _tts.stop();
    await _tts.speak(text);
  }

  Future<void> stop() => _tts.stop();
}
