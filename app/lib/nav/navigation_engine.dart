import 'dart:math' as math;

import '../models.dart';
import 'geo.dart';
import 'phrases_mn.dart';

enum _Stage { far, near, now }

class NavUpdate {
  const NavUpdate({
    required this.nextStepIndex,
    required this.nextStep,
    required this.distanceToNextM,
    required this.remainingM,
    required this.snapped,
    required this.offRoute,
    required this.arrived,
    this.announcement,
  });

  final int nextStepIndex;
  final RouteStep nextStep;
  final double distanceToNextM;
  final double remainingM;

  /// Маршрут дээр буулгасан байрлал.
  final GeoPoint snapped;

  /// Дуугаар хэлэх өгүүлбэр, энэ удаад хэлэх зүйлгүй бол null.
  final String? announcement;
  final bool offRoute;
  final bool arrived;
}

class _Match {
  const _Match(this.segment, this.along, this.distanceM);

  final int segment;
  final double along;
  final double distanceM;
}

/// GPS байршил бүрээр дараагийн маневр, хүртэлх зай, дуут зааврыг тооцно.
///
/// Маневр бүрийг гурван удаа хүртэл хэлнэ:
///   хол (≈500 м):  "500 метрийн дараа баруун тийш эргэнэ үү"
///   ойр (≈150 м):  "150 метрийн дараа баруун тийш эргэнэ үү"
///   одоо (≈30 м):  "Баруун тийш эргэнэ үү: Энхтайваны өргөн чөлөө"
/// Хурд ихсэх тусам эдгээр зай уртасна.
class NavigationEngine {
  NavigationEngine({required this.shape, required this.steps})
      : assert(shape.length >= 2),
        assert(steps.isNotEmpty),
        _cum = cumulativeDistances(shape);

  static const double offRouteM = 40;
  static const int offRouteConfirmations = 3;
  static const double maxUsableAccuracyM = 50;
  static const double arriveM = 25;

  final List<GeoPoint> shape;
  final List<RouteStep> steps;
  final List<double> _cum;

  int _segment = 0;
  double _along = 0;
  int _offCount = 0;
  bool _startAnnounced = false;
  bool _arrived = false;
  final Map<int, Set<_Stage>> _fired = {};

  double get totalM => _cum.last;

  NavUpdate update(GeoPoint position, {double speedMps = 0, double accuracyM = 0}) {
    final match = _match(position);
    if (match.distanceM > offRouteM) {
      // Нарийвчлал муу GPS-ийн үсрэлтээр маршрутаас гарсан гэж үзэхгүй.
      if (accuracyM <= maxUsableAccuracyM) _offCount++;
    } else {
      _offCount = 0;
      _segment = match.segment;
      _along = match.along;
    }
    final offRoute = _offCount >= offRouteConfirmations;

    final nextIndex = _nextStepIndex();
    final next = steps[nextIndex];
    final toNext = math.max(0.0, _cumAt(next.shapeIndex) - _along);

    String? announcement;
    if (!offRoute && !_arrived) {
      announcement = _announce(nextIndex, toNext, speedMps);
      if (next.isDestination && toNext <= arriveM) _arrived = true;
    }

    return NavUpdate(
      nextStepIndex: nextIndex,
      nextStep: next,
      distanceToNextM: toNext,
      remainingM: math.max(0.0, totalM - _along),
      snapped: pointAtDistance(shape, _cum, _along),
      announcement: announcement,
      offRoute: offRoute,
      arrived: _arrived,
    );
  }

  double _cumAt(int shapeIndex) => _cum[shapeIndex.clamp(0, _cum.length - 1)];

  int _nextStepIndex() {
    for (var k = 1; k < steps.length; k++) {
      if (_cumAt(steps[k].shapeIndex) > _along + 1.0) return k;
    }
    return steps.length - 1;
  }

  String? _announce(int k, double toNext, double speedMps) {
    if (!_startAnnounced) {
      _startAnnounced = true;
      return steps.first.text;
    }
    if (k == 0) return null;

    final step = steps[k];
    final fired = _fired.putIfAbsent(k, () => <_Stage>{});
    final nowM = math.max(30.0, speedMps * 3);
    final nearM = math.max(150.0, speedMps * 10);
    final farM = math.max(500.0, speedMps * 30);
    final legM = _cumAt(step.shapeIndex) - _cumAt(steps[k - 1].shapeIndex);

    if (toNext <= nowM) {
      if (fired.contains(_Stage.now)) return null;
      fired.addAll(_Stage.values);
      return step.text;
    }
    if (step.quiet) return null;
    if (toNext <= nearM) {
      if (fired.contains(_Stage.near)) return null;
      fired.addAll(const [_Stage.near, _Stage.far]);
      return '${distanceAhead(toNext)} ${step.action}';
    }
    // Хол зайн сануулгыг зөвхөн урт замын хэсэгт хэлнэ, эс бөгөөс ойрын сануулгатай давхцана.
    if (toNext <= farM && legM > farM + 150 && !fired.contains(_Stage.far)) {
      fired.add(_Stage.far);
      return '${distanceAhead(toNext)} ${step.action}';
    }
    return null;
  }

  _Match _match(GeoPoint p) {
    final lastSegment = shape.length - 2;
    // Эхлээд сүүлийн байрлалын ойролцоо хайна: маршрут өөрийгөө огтолсон үед буруу хэсэгт үсрэхээс сэргийлнэ.
    var best = _bestIn(p, math.max(0, _segment - 2), math.min(lastSegment, _segment + 40));
    if (best.distanceM > offRouteM) {
      final global = _bestIn(p, 0, lastSegment);
      if (global.distanceM < best.distanceM) best = global;
    }
    return best;
  }

  _Match _bestIn(GeoPoint p, int from, int to) {
    var best = const _Match(0, 0, double.infinity);
    for (var i = from; i <= to; i++) {
      final proj = projectOnSegment(p, shape[i], shape[i + 1]);
      if (proj.distanceM < best.distanceM) {
        best = _Match(i, _cum[i] + proj.t * (_cum[i + 1] - _cum[i]), proj.distanceM);
      }
    }
    return best;
  }
}
