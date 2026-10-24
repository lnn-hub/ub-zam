import 'package:flutter_test/flutter_test.dart';
import 'package:ub_zam/models.dart';
import 'package:ub_zam/nav/geo.dart';
import 'package:ub_zam/traffic/trip_recorder.dart';

const _lat = 47.91;
const _lon = 106.90;

void main() {
  final mPerDegLon = distanceM(const GeoPoint(_lat, _lon), const GeoPoint(_lat, _lon + 1));
  GeoPoint east(double m) => GeoPoint(_lat, _lon + m / mPerDegLon);
  final t0 = DateTime.utc(2026, 10, 26, 0, 30);

  test('removes the first and last 200 m before upload', () {
    final r = TripRecorder();
    for (var i = 0; i <= 20; i++) {
      r.add(east(i * 50.0), at: t0.add(Duration(seconds: i * 5)), accuracyM: 5);
    }
    final points = r.finish();
    final from = distanceM(const GeoPoint(_lat, _lon), points.first.point);
    final to = distanceM(const GeoPoint(_lat, _lon), points.last.point);
    expect(from, closeTo(200, 1));
    expect(to, closeTo(800, 1));
    expect(points, hasLength(13));
    expect(r.length, 0, reason: 'finish() бичлэгийг цэвэрлэнэ');
  });

  test('skips inaccurate fixes and fixes closer than 1 s apart', () {
    final r = TripRecorder();
    r.add(east(0), at: t0, accuracyM: 5);
    r.add(east(5), at: t0.add(const Duration(milliseconds: 400)), accuracyM: 5);
    r.add(east(10), at: t0.add(const Duration(seconds: 2)), accuracyM: 65);
    r.add(east(20), at: t0.add(const Duration(seconds: 3)), accuracyM: 8);
    expect(r.length, 2);
  });

  test('short trips produce nothing to upload', () {
    final r = TripRecorder();
    for (var i = 0; i <= 6; i++) {
      r.add(east(i * 50.0), at: t0.add(Duration(seconds: i * 5)), accuracyM: 5);
    }
    expect(r.finish(), isEmpty);
  });

  test('serializes unix seconds', () {
    expect(const ProbePoint(1, 2, 1792974600, 5).toJson(),
        {'lat': 1.0, 'lon': 2.0, 'time': 1792974600.0, 'accuracy': 5.0});
  });
}
