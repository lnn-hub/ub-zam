import 'dart:math' as math;

import '../models.dart';

const double earthRadiusM = 6371000.0;
const double _metersPerDegree = earthRadiusM * math.pi / 180;

double _rad(double deg) => deg * math.pi / 180;

double distanceM(GeoPoint a, GeoPoint b) {
  final dLat = _rad(b.lat - a.lat);
  final dLon = _rad(b.lon - a.lon);
  final h = math.pow(math.sin(dLat / 2), 2) +
      math.cos(_rad(a.lat)) * math.cos(_rad(b.lat)) * math.pow(math.sin(dLon / 2), 2);
  return 2 * earthRadiusM * math.asin(math.sqrt(h));
}

class SegmentProjection {
  const SegmentProjection(this.t, this.distanceM);

  /// Хэрчим дээрх байрлал: 0 = a, 1 = b.
  final double t;

  /// Цэгээс хэрчим хүртэлх зай.
  final double distanceM;
}

/// `p` цэгийг a→b хэрчим дээр буулгана. Хотын доторх богино хэрчимд
/// хавтгай ойролцоолол хангалттай нарийвчлалтай.
SegmentProjection projectOnSegment(GeoPoint p, GeoPoint a, GeoPoint b) {
  final cosLat = math.cos(_rad(a.lat));
  final bx = (b.lon - a.lon) * cosLat * _metersPerDegree;
  final by = (b.lat - a.lat) * _metersPerDegree;
  final px = (p.lon - a.lon) * cosLat * _metersPerDegree;
  final py = (p.lat - a.lat) * _metersPerDegree;
  final len2 = bx * bx + by * by;
  final t = len2 == 0 ? 0.0 : ((px * bx + py * by) / len2).clamp(0.0, 1.0);
  final dx = px - t * bx;
  final dy = py - t * by;
  return SegmentProjection(t, math.sqrt(dx * dx + dy * dy));
}

/// Цэг бүр хүртэлх хуримтлагдсан зай (эхний цэг = 0).
List<double> cumulativeDistances(List<GeoPoint> shape) {
  final out = List<double>.filled(shape.length, 0);
  for (var i = 1; i < shape.length; i++) {
    out[i] = out[i - 1] + distanceM(shape[i - 1], shape[i]);
  }
  return out;
}

GeoPoint interpolate(GeoPoint a, GeoPoint b, double t) =>
    GeoPoint(a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t);

/// Маршрутын эхнээс `distance` метрийн зайд орших цэг.
GeoPoint pointAtDistance(List<GeoPoint> shape, List<double> cum, double distance) {
  if (distance <= 0) return shape.first;
  if (distance >= cum.last) return shape.last;
  var lo = 0;
  var hi = cum.length - 1;
  while (hi - lo > 1) {
    final mid = (lo + hi) ~/ 2;
    if (cum[mid] <= distance) {
      lo = mid;
    } else {
      hi = mid;
    }
  }
  final segment = cum[hi] - cum[lo];
  return interpolate(shape[lo], shape[hi], segment == 0 ? 0 : (distance - cum[lo]) / segment);
}
