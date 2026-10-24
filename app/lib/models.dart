/// Backend-ийн /route хариуны загварууд. Flutter-ээс хамааралгүй.
library;

class GeoPoint {
  const GeoPoint(this.lat, this.lon);

  final double lat;
  final double lon;

  @override
  String toString() => 'GeoPoint($lat, $lon)';
}

double _d(Object? v) => (v as num).toDouble();

class RouteStep {
  const RouteStep({
    required this.index,
    required this.type,
    required this.action,
    required this.text,
    required this.listText,
    required this.lengthM,
    required this.shapeIndex,
    required this.location,
    this.street,
    this.quiet = false,
    this.landmark,
  });

  factory RouteStep.fromJson(Map<String, dynamic> j) => RouteStep(
        index: j['index'] as int,
        type: j['type'] as int,
        action: j['action'] as String,
        text: j['text'] as String,
        listText: j['list_text'] as String,
        street: j['street'] as String?,
        lengthM: j['length_m'] as int,
        shapeIndex: j['shape_index'] as int,
        location: GeoPoint(_d(j['lat']), _d(j['lon'])),
        quiet: j['quiet'] as bool? ?? false,
        landmark: j['landmark'] as String?,
      );

  /// Valhalla-гийн маневрын төрөл (10 = баруун, 15 = зүүн, 4–6 = хүрэх цэг ...).
  final int type;
  final int index;

  /// "баруун тийш эргэнэ үү" — "300 метрийн дараа"-гийн ард залгана.
  final String action;

  /// Дэлгэцэнд: "Баруун тийш эргэнэ үү: Энхтайваны өргөн чөлөө".
  final String text;

  /// Жагсаалтад: "300 метр яваад баруун тийш эргэнэ үү".
  final String listText;
  final String? street;

  /// Энэ маневраас дараагийнх хүртэлх зай.
  final int lengthM;
  final int shapeIndex;
  final GeoPoint location;

  /// "Шулуун яв" төрлийн маневр — урьдчилж хэлэхгүй.
  final bool quiet;
  final String? landmark;

  bool get isDestination => type >= 4 && type <= 6;
}

class RestrictionInfo {
  const RestrictionInfo({
    required this.plateDigit,
    required this.restrictedToday,
    required this.activeNow,
    required this.message,
    this.hours,
  });

  factory RestrictionInfo.fromJson(Map<String, dynamic> j) => RestrictionInfo(
        plateDigit: j['plate_digit'] as int,
        restrictedToday: j['restricted_today'] as bool,
        activeNow: j['active_now'] as bool,
        hours: j['hours'] as String?,
        message: j['message'] as String,
      );

  final int plateDigit;
  final bool restrictedToday;
  final bool activeNow;
  final String? hours;
  final String message;
}

class RouteResult {
  const RouteResult({
    required this.distanceKm,
    required this.durationMin,
    required this.shape,
    required this.steps,
    required this.avoidedZone,
    required this.warnings,
    this.restriction,
  });

  factory RouteResult.fromJson(Map<String, dynamic> j) => RouteResult(
        distanceKm: _d(j['distance_km']),
        durationMin: _d(j['duration_min']),
        shape: [
          for (final p in j['shape'] as List) GeoPoint(_d((p as List)[0]), _d(p[1])),
        ],
        steps: [
          for (final s in j['steps'] as List) RouteStep.fromJson(s as Map<String, dynamic>),
        ],
        restriction: j['restriction'] == null
            ? null
            : RestrictionInfo.fromJson(j['restriction'] as Map<String, dynamic>),
        avoidedZone: j['avoided_zone'] as bool? ?? false,
        warnings: [for (final w in j['warnings'] as List? ?? const []) w as String],
      );

  final double distanceKm;

  /// Түгжрэлгүй үеийн хугацаа.
  final double durationMin;
  final List<GeoPoint> shape;
  final List<RouteStep> steps;
  final RestrictionInfo? restriction;
  final bool avoidedZone;
  final List<String> warnings;
}
