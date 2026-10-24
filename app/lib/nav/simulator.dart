import 'dart:math' as math;

import '../models.dart';
import 'geo.dart';

/// Эмулятор дээр навигацийг турших: маршрутын дагуу тогтмол хурдаар "явна".
class RouteSimulator {
  RouteSimulator(this.shape, {this.speedMps = 12}) : _cum = cumulativeDistances(shape);

  final List<GeoPoint> shape;
  final double speedMps;
  final List<double> _cum;
  double _distance = 0;

  bool get finished => _distance >= _cum.last;

  GeoPoint advance(double seconds) {
    _distance = math.min(_cum.last, _distance + speedMps * seconds);
    return pointAtDistance(shape, _cum, _distance);
  }
}
