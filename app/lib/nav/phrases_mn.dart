/// Зайг монголоор хэлэх. backend/app/instructions_mn.py-тэй ижил дүрэмтэй.
library;

/// Хэлэхэд эвтэйхэн болгож тоймлох: 10, 50, 100 эсвэл 1000 м-ээр.
int roundDistanceM(double meters) {
  final m = meters < 0 ? 0.0 : meters;
  final int step;
  if (m < 100) {
    step = 10;
  } else if (m < 500) {
    step = 50;
  } else if (m < 10000) {
    step = 100;
  } else {
    step = 1000;
  }
  final rounded = (m / step + 0.5).floor() * step;
  return rounded < 10 ? 10 : rounded;
}

/// "300 метрийн дараа", "1 километр 200 метрийн дараа", "2 километрийн дараа".
String distanceAhead(double meters) {
  final r = roundDistanceM(meters);
  final km = r ~/ 1000;
  final rest = r % 1000;
  if (km == 0) return '$rest метрийн дараа';
  if (rest == 0) return '$km километрийн дараа';
  return '$km километр $rest метрийн дараа';
}

/// Дэлгэцэнд: "300 м", "1.2 км".
String distanceLabel(double meters) {
  if (meters < 1000) return '${roundDistanceM(meters)} м';
  return '${(meters / 1000).toStringAsFixed(1)} км';
}

String capitalizeFirst(String s) => s.isEmpty ? s : s[0].toUpperCase() + s.substring(1);
