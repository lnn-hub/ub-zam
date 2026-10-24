import '../models.dart';
import '../nav/geo.dart';

class ProbePoint {
  const ProbePoint(this.lat, this.lon, this.time, this.accuracyM);

  final double lat;
  final double lon;

  /// Unix секунд.
  final double time;
  final double accuracyM;

  GeoPoint get point => GeoPoint(lat, lon);

  Map<String, Object> toJson() => {'lat': lat, 'lon': lon, 'time': time, 'accuracy': accuracyM};
}

/// Навигацийн үеийн GPS-ийг бичнэ. Илгээхийн өмнө эхлэл, төгсгөлийн 200 м-ийг
/// утсан дээр нь хасдаг тул хэрэглэгчийн гэр, ажлын байршил серверт хэзээ ч очихгүй.
class TripRecorder {
  static const double trimM = 200;
  static const double maxAccuracyM = 30;
  static const double minIntervalS = 1;
  static const int maxPoints = 4000;

  final List<ProbePoint> _points = [];

  int get length => _points.length;

  void add(GeoPoint p, {required DateTime at, required double accuracyM}) {
    if (accuracyM > maxAccuracyM || _points.length >= maxPoints) return;
    final t = at.millisecondsSinceEpoch / 1000;
    if (_points.isNotEmpty && t - _points.last.time < minIntervalS) return;
    _points.add(ProbePoint(p.lat, p.lon, t, accuracyM));
  }

  /// Бичлэгийг дуусгаж, илгээхэд бэлэн (тайрсан) цэгүүдийг буцаана.
  List<ProbePoint> finish() {
    final out = trimEnds(_points, trimM);
    _points.clear();
    return out;
  }
}

List<ProbePoint> trimEnds(List<ProbePoint> points, double meters) {
  if (points.length < 2) return const [];
  final cum = cumulativeDistances([for (final p in points) p.point]);
  final total = cum.last;
  return [
    for (var i = 0; i < points.length; i++)
      if (cum[i] >= meters && cum[i] <= total - meters) points[i],
  ];
}
