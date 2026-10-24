import 'package:flutter_test/flutter_test.dart';
import 'package:ub_zam/models.dart';
import 'package:ub_zam/nav/geo.dart';
import 'package:ub_zam/nav/navigation_engine.dart';
import 'package:ub_zam/nav/phrases_mn.dart';
import 'package:ub_zam/nav/simulator.dart';

const _lat = 47.91;
const _lon = 106.90;
final _mPerDegLat = earthRadiusM * 3.141592653589793 / 180;

/// 1 км зүүн тийш, дараа нь зүүн гар тийш эргээд 600 м хойш. 50 м тутамд цэгтэй.
({List<GeoPoint> shape, List<RouteStep> steps}) _lShapedRoute() {
  final start = const GeoPoint(_lat, _lon);
  final east = distanceM(start, const GeoPoint(_lat, _lon + 0.01)) / 0.01; // 1° уртрагийн метр
  final shape = <GeoPoint>[
    for (var m = 0; m <= 1000; m += 50) GeoPoint(_lat, _lon + m / east),
    for (var m = 50; m <= 600; m += 50) GeoPoint(_lat + m / _mPerDegLat, _lon + 1000 / east),
  ];
  const corner = 20;
  final steps = [
    RouteStep(
      index: 0, type: 1, action: 'зүүн зүг рүү хөдөлнө үү', text: 'Зүүн зүг рүү хөдөлнө үү',
      listText: '', lengthM: 1000, shapeIndex: 0, location: shape[0],
    ),
    RouteStep(
      index: 1, type: 15, action: 'зүүн тийш эргэнэ үү', text: 'Зүүн тийш эргэнэ үү: Сөүлийн гудамж',
      listText: '', lengthM: 600, shapeIndex: corner, location: shape[corner],
    ),
    RouteStep(
      index: 2, type: 4, action: 'зорьсон газартаа хүрнэ', text: 'Та зорьсон газартаа ирлээ',
      listText: '', lengthM: 0, shapeIndex: shape.length - 1, location: shape.last,
    ),
  ];
  return (shape: shape, steps: steps);
}

void main() {
  group('phrases_mn', () {
    test('distanceAhead', () {
      expect(distanceAhead(300), '300 метрийн дараа');
      expect(distanceAhead(148), '150 метрийн дараа');
      expect(distanceAhead(1240), '1 километр 200 метрийн дараа');
      expect(distanceAhead(2000), '2 километрийн дараа');
      expect(distanceLabel(1240), '1.2 км');
      expect(distanceLabel(260), '250 м');
    });
  });

  group('NavigationEngine', () {
    test('announces each maneuver far, near and at the turn, then arrives', () {
      final r = _lShapedRoute();
      final engine = NavigationEngine(shape: r.shape, steps: r.steps);
      final sim = RouteSimulator(r.shape, speedMps: 10);
      final spoken = <String>[];
      var arrived = false;
      while (!arrived) {
        final u = engine.update(sim.advance(1), speedMps: 10, accuracyM: 5);
        if (u.announcement != null) spoken.add(u.announcement!);
        arrived = u.arrived;
        if (sim.finished && !arrived) fail('Маршрутын төгсгөлд хүрсэн ч arrived болоогүй');
      }
      expect(spoken, [
        'Зүүн зүг рүү хөдөлнө үү',
        '500 метрийн дараа зүүн тийш эргэнэ үү',
        '150 метрийн дараа зүүн тийш эргэнэ үү',
        'Зүүн тийш эргэнэ үү: Сөүлийн гудамж',
        // 600 м-ийн хэсэгт хол зайн сануулга хэлэхгүй
        '150 метрийн дараа зорьсон газартаа хүрнэ',
        'Та зорьсон газартаа ирлээ',
      ]);
    });

    test('reports distance to the next maneuver', () {
      final r = _lShapedRoute();
      final engine = NavigationEngine(shape: r.shape, steps: r.steps);
      final u = engine.update(r.shape[10]); // 500 м явсан
      expect(u.nextStepIndex, 1);
      expect(u.distanceToNextM, closeTo(500, 2));
      expect(u.remainingM, closeTo(1100, 3));
    });

    test('detects leaving the route after 3 good fixes', () {
      final r = _lShapedRoute();
      final engine = NavigationEngine(shape: r.shape, steps: r.steps);
      engine.update(r.shape[2]);
      final away = GeoPoint(r.shape[3].lat - 100 / _mPerDegLat, r.shape[3].lon); // 100 м урагш
      expect(engine.update(away, accuracyM: 5).offRoute, isFalse);
      expect(engine.update(away, accuracyM: 5).offRoute, isFalse);
      expect(engine.update(away, accuracyM: 5).offRoute, isTrue);
      expect(engine.update(r.shape[4]).offRoute, isFalse);
    });

    test('ignores inaccurate GPS jumps', () {
      final r = _lShapedRoute();
      final engine = NavigationEngine(shape: r.shape, steps: r.steps);
      final away = GeoPoint(r.shape[3].lat - 100 / _mPerDegLat, r.shape[3].lon);
      for (var i = 0; i < 5; i++) {
        expect(engine.update(away, accuracyM: 80).offRoute, isFalse);
      }
    });
  });
}
