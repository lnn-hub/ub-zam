import 'dart:async';

import 'package:flutter/foundation.dart' show kDebugMode;
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import '../api.dart';
import '../config.dart';
import '../models.dart';
import '../nav/navigation_engine.dart';
import '../nav/simulator.dart';
import '../settings_store.dart';
import '../theme.dart';
import '../traffic/trip_recorder.dart';
import '../voice.dart';
import '../widgets/maneuver_icon.dart';
import '../widgets/nav_banner.dart';
import '../widgets/restriction_views.dart';
import '../widgets/route_card.dart';
import 'search_screen.dart';

LatLng _ll(GeoPoint p) => LatLng(p.lat, p.lon);

/// Release build дээр "Туршилтаар явуулах" товчийг харуулах: --dart-define=SIMULATE=true
const bool _simulateButton = bool.fromEnvironment('SIMULATE');

/// Нүүр дэлгэц: газрын зураг, хайлт, маршрут, алхам алхмаар навигаци.
///
/// Эхлэл нь хэрэглэгчийн одоогийн байршил. Газрын зураг дээр дарвал очих газар,
/// удаан дарвал эхлэлийг гараар сонгоно (GPS-гүй үед эсвэл өөр газраас тооцох бол).
class MapScreen extends StatefulWidget {
  const MapScreen({super.key});

  @override
  State<MapScreen> createState() => _MapScreenState();
}

class _MapScreenState extends State<MapScreen> {
  final _map = MapController();
  final _api = Api();
  final _voice = Voice();
  final _settings = SettingsStore();

  // Байршил
  StreamSubscription<Position>? _positionSub;
  GeoPoint? _myPos;
  bool _locationDenied = false;

  // Маршрут
  GeoPoint? _customStart;
  Place? _destination;
  RouteResult? _route;
  bool _loading = false;
  bool _waitingForFix = false;
  String? _error;

  // Тохиргоо
  int? _plateDigit;
  bool? _shareTraffic;
  RestrictionInfo? _today;

  // Түгжрэлийн давхарга
  bool _showTraffic = false;
  List<TrafficSegment> _traffic = const [];
  Timer? _trafficDebounce;
  Timer? _trafficRefresh;

  // Навигаци
  NavigationEngine? _engine;
  NavUpdate? _nav;
  GeoPoint? _navPos;
  TripRecorder? _recorder;
  Timer? _simTimer;
  bool _simulated = false;
  bool _follow = true;
  bool _rerouting = false;
  DateTime _lastReroute = DateTime.fromMillisecondsSinceEpoch(0);

  bool get _navigating => _engine != null;
  GeoPoint? get _start => _customStart ?? _myPos;

  @override
  void initState() {
    super.initState();
    _voice.init();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _loadSettings();
      _startLocation();
    });
  }

  @override
  void dispose() {
    _trafficDebounce?.cancel();
    _trafficRefresh?.cancel();
    _positionSub?.cancel();
    _stopTracking();
    _voice.stop();
    super.dispose();
  }

  // ---------- Тохиргоо ----------

  Future<void> _loadSettings() async {
    final digit = await _settings.plateDigit();
    final share = await _settings.shareTraffic();
    if (!mounted) return;
    setState(() {
      _plateDigit = digit;
      _shareTraffic = share;
    });
    if (digit == null) {
      await _askPlateDigit();
    } else {
      _loadToday();
    }
  }

  Future<void> _loadToday() async {
    final digit = _plateDigit;
    if (digit == null) return;
    try {
      final info = await _api.restriction(digit);
      if (mounted) setState(() => _today = info);
    } on ApiException {
      // Сервергүй үед тэмдэг харагдахгүй, бусад нь хэвийн ажиллана.
    }
  }

  Future<void> _askPlateDigit() async {
    final picked = await showDialog<int>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Машины дугаарын сүүлийн цифр'),
        content: Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (var d = 0; d <= 9; d++)
              ChoiceChip(
                label: Text('$d', style: const TextStyle(fontSize: 18)),
                selected: _plateDigit == d,
                onSelected: (_) => Navigator.pop(ctx, d),
              ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Болих')),
        ],
      ),
    );
    if (picked == null || !mounted) return;
    await _settings.setPlateDigit(picked);
    setState(() => _plateDigit = picked);
    _loadToday();
    if (_destination != null && !_navigating) _fetchRoute();
  }

  Future<bool> _askShareTraffic() async {
    final saved = _shareTraffic ?? await _settings.shareTraffic();
    if (saved != null) return saved;
    if (!mounted) return false;
    final agreed = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Түгжрэлийн мэдээлэл хуваалцах уу?'),
        content: const Text(
          'Таны явсан замын хурдыг нэргүйгээр илгээж, бүх жолоочид түгжрэлгүй замыг олоход тусална.\n\n'
          '• Зөвхөн навигаци ажиллаж байхад бичнэ\n'
          '• Аяллын эхний, сүүлийн 200 м-ийг таны утсан дээр хасна\n'
          '• Нэр, утасны дугаар, аяллын мөрийг хадгалахгүй, зөвхөн замын хурд үлдэнэ\n\n'
          'Цэснээс хэзээ ч унтрааж болно.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Үгүй')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Зөвшөөрөх')),
        ],
      ),
    );
    final value = agreed ?? false;
    await _setShareTraffic(value);
    return value;
  }

  Future<void> _setShareTraffic(bool value) async {
    await _settings.setShareTraffic(value);
    if (!value) _recorder = null; // одоо бичиж буй аяллыг ч илгээхгүй
    if (mounted) setState(() => _shareTraffic = value);
  }

  // ---------- Байршил ----------

  Future<void> _startLocation() async {
    if (_positionSub != null) return;
    final ok = await _ensureLocationPermission();
    if (!mounted) return;
    if (!ok) {
      setState(() => _locationDenied = true);
      return;
    }
    setState(() => _locationDenied = false);
    _positionSub = Geolocator.getPositionStream(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.bestForNavigation,
        distanceFilter: 3,
      ),
    ).listen(_onGps, onError: (Object _) {});
  }

  Future<bool> _ensureLocationPermission() async {
    if (!await Geolocator.isLocationServiceEnabled()) return false;
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    return permission == LocationPermission.whileInUse || permission == LocationPermission.always;
  }

  void _onGps(Position pos) {
    if (!mounted) return;
    final p = GeoPoint(pos.latitude, pos.longitude);
    final first = _myPos == null;
    _myPos = p;

    if (_navigating && !_simulated) {
      _recorder?.add(p, at: pos.timestamp, accuracyM: pos.accuracy);
      _onNavPosition(p, speedMps: pos.speed < 0 ? 0 : pos.speed, accuracyM: pos.accuracy);
      return;
    }
    setState(() {});
    if (first && _destination == null) _map.move(_ll(p), 15);
    if (_waitingForFix) {
      _waitingForFix = false;
      _fetchRoute();
    }
  }

  void _recenter() {
    if (_navigating) {
      setState(() => _follow = true);
      final p = _navPos;
      if (p != null) _map.move(_ll(p), 17);
      return;
    }
    final p = _myPos;
    if (p == null) {
      _showSnack(_locationDenied
          ? 'Байршлын зөвшөөрөл өгөөгүй байна. Тохиргооноос зөвшөөрнө үү.'
          : 'Байршил тогтоож байна…');
      if (_locationDenied) _startLocation();
      return;
    }
    _map.move(_ll(p), 16);
  }

  // ---------- Түгжрэлийн давхарга ----------

  void _toggleTraffic() {
    setState(() => _showTraffic = !_showTraffic);
    _trafficRefresh?.cancel();
    if (_showTraffic) {
      _loadTraffic();
      _trafficRefresh = Timer.periodic(const Duration(minutes: 2), (_) => _loadTraffic());
    } else {
      setState(() => _traffic = const []);
    }
  }

  void _onCameraMoved() {
    if (!_showTraffic) return;
    _trafficDebounce?.cancel();
    _trafficDebounce = Timer(const Duration(milliseconds: 700), _loadTraffic);
  }

  Future<void> _loadTraffic() async {
    final b = _map.camera.visibleBounds;
    // Хэт холоос харж байвал (серверийн хязгаар 0.6°) ачаалахгүй.
    if (b.north - b.south > 0.6 || b.east - b.west > 0.6) return;
    try {
      final segs = await _api.trafficMap(south: b.south, west: b.west, north: b.north, east: b.east);
      if (mounted && _showTraffic) setState(() => _traffic = segs);
    } on ApiException {
      // Давхарга түр харагдахгүй, бусад нь хэвийн.
    }
  }

  // ---------- Маршрут ----------

  void _onTap(TapPosition _, LatLng p) {
    if (_navigating) return;
    _selectDestination(Place(name: 'Сонгосон цэг', point: GeoPoint(p.latitude, p.longitude)));
  }

  void _onLongPress(TapPosition _, LatLng p) {
    if (_navigating) return;
    setState(() => _customStart = GeoPoint(p.latitude, p.longitude));
    _showSnack('Эхлэх цэгийг сонголоо.');
    if (_destination != null) _fetchRoute();
  }

  void _selectDestination(Place place) {
    setState(() {
      _destination = place;
      _route = null;
      _error = null;
    });
    _fetchRoute();
  }

  Future<void> _openSearch() async {
    final place = await Navigator.push<Place>(
      context,
      MaterialPageRoute(builder: (_) => SearchScreen(api: _api, near: _start)),
    );
    if (place == null || !mounted) return;
    _map.move(_ll(place.point), 15);
    _selectDestination(place);
  }

  void _clearRoute() {
    setState(() {
      _destination = null;
      _route = null;
      _error = null;
      _customStart = null;
      _waitingForFix = false;
    });
  }

  Future<RouteResult?> _fetchRoute({GeoPoint? from}) async {
    final dest = _destination;
    if (dest == null) return null;
    final start = from ?? _start;
    if (start == null) {
      setState(() {
        _waitingForFix = !_locationDenied;
        _error = _locationDenied
            ? 'Таны байршил тодорхойгүй байна. Эхлэх цэгээ газрын зураг дээр удаан дарж сонгоно уу.'
            : null;
      });
      return null;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final route = await _api.route(start: start, end: dest.point, plateDigit: _plateDigit);
      if (mounted) setState(() => _route = route);
      return route;
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
      return null;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _showSteps() {
    final route = _route;
    if (route == null) return;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (_) => ListView(
        children: [
          for (final s in route.steps)
            ListTile(leading: Icon(maneuverIcon(s.type)), title: Text(s.listText)),
        ],
      ),
    );
  }

  // ---------- Навигаци ----------

  Future<void> _startNavigation({bool simulate = false}) async {
    final route = _route;
    if (route == null || route.shape.length < 2) return;
    if (!simulate && _positionSub == null) {
      await _startLocation();
      if (_positionSub == null) {
        _showSnack('Навигаци ажиллахад байршлын зөвшөөрөл хэрэгтэй.');
        return;
      }
    }
    // Туршилтын (симуляци) аяллыг хэзээ ч бичихгүй: хуурамч хурд түгжрэлийн өгөгдлийг бохирдуулна.
    final record = !simulate && await _askShareTraffic();
    if (!mounted) return;
    _recorder = record ? TripRecorder() : null;
    setState(() {
      _engine = NavigationEngine(shape: route.shape, steps: route.steps);
      _nav = null;
      _navPos = simulate ? route.shape.first : _myPos;
      _simulated = simulate;
      _follow = true;
    });
    WakelockPlus.enable();
    if (!_voice.available) {
      _showSnack('Утсанд монгол дуу хоолой суугаагүй тул заавар зөвхөн дэлгэцэнд гарна.');
    }
    if (simulate) {
      final sim = RouteSimulator(route.shape, speedMps: 12);
      _simTimer = Timer.periodic(const Duration(seconds: 1), (_) {
        _onNavPosition(sim.advance(1), speedMps: sim.speedMps, accuracyM: 5);
        if (sim.finished) _simTimer?.cancel();
      });
    } else if (_myPos != null) {
      _onNavPosition(_myPos!, speedMps: 0, accuracyM: 10);
    }
  }

  void _onNavPosition(GeoPoint p, {required double speedMps, required double accuracyM}) {
    final engine = _engine;
    if (engine == null || !mounted) return;
    final update = engine.update(p, speedMps: speedMps, accuracyM: accuracyM);
    final shown = update.offRoute ? p : update.snapped;
    setState(() {
      _nav = update;
      _navPos = shown;
    });
    if (_follow) {
      final zoom = _map.camera.zoom;
      _map.move(_ll(shown), zoom < 16 ? 16 : zoom);
    }
    final text = update.announcement;
    if (text != null) _voice.say(text);
    if (update.arrived) {
      _stopTracking();
    } else if (update.offRoute && !_simulated) {
      _reroute(p);
    }
  }

  Future<void> _reroute(GeoPoint from) async {
    final sinceLast = DateTime.now().difference(_lastReroute);
    if (_rerouting || sinceLast < const Duration(seconds: 15)) return;
    _rerouting = true;
    _lastReroute = DateTime.now();
    _voice.say('Маршрутыг дахин тооцож байна');
    final route = await _fetchRoute(from: from);
    _rerouting = false;
    if (!mounted || route == null || _engine == null) return;
    setState(() => _engine = NavigationEngine(shape: route.shape, steps: route.steps));
  }

  void _stopTracking() {
    _simTimer?.cancel();
    _simTimer = null;
    WakelockPlus.disable();
    _finishRecording();
  }

  void _finishRecording() {
    final recorder = _recorder;
    _recorder = null;
    if (recorder == null) return;
    final points = recorder.finish();
    if (points.length < 10) return;
    // Илгээж чадаагүй ч навигацид нөлөөлөхгүй.
    _api.uploadProbes(points).catchError((Object _) {});
  }

  void _endNavigation() {
    _stopTracking();
    _voice.stop();
    setState(() {
      _engine = null;
      _nav = null;
      _navPos = null;
      _simulated = false;
    });
  }

  void _showSnack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  // ---------- Дэлгэц ----------

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final dark = theme.brightness == Brightness.dark;
    final route = _route;
    final me = _navigating ? _navPos : _myPos;
    final routeCard = _navigating ? null : _routeCard();

    return Scaffold(
      body: Stack(
        children: [
          FlutterMap(
            mapController: _map,
            options: MapOptions(
              initialCenter: LatLng(ubCenterLat, ubCenterLon),
              initialZoom: 13,
              onTap: _onTap,
              onLongPress: _onLongPress,
              onPositionChanged: (camera, hasGesture) {
                if (hasGesture && _navigating && _follow) setState(() => _follow = false);
                _onCameraMoved();
              },
            ),
            children: [
              TileLayer(
                urlTemplate: tileUrl,
                userAgentPackageName: appPackageName,
                tileBuilder: dark ? darkModeTileBuilder : null,
              ),
              if (_showTraffic && _traffic.isNotEmpty)
                PolylineLayer(
                  polylines: [
                    for (final s in _traffic)
                      Polyline(
                        points: [for (final p in s.shape) _ll(p)],
                        strokeWidth: 5,
                        color: trafficColor(s.level),
                      ),
                  ],
                ),
              if (route != null)
                PolylineLayer(
                  polylines: [
                    Polyline(
                      points: [for (final p in route.shape) _ll(p)],
                      strokeWidth: 7,
                      color: theme.colorScheme.primary,
                      borderStrokeWidth: 2,
                      borderColor: Colors.white,
                    ),
                  ],
                ),
              MarkerLayer(
                markers: [
                  if (_customStart != null && !_navigating)
                    Marker(
                      point: _ll(_customStart!),
                      width: 28,
                      height: 28,
                      child: Icon(Icons.trip_origin, color: theme.colorScheme.primary, size: 28),
                    ),
                  if (_destination != null)
                    Marker(
                      point: _ll(_destination!.point),
                      width: 48,
                      height: 48,
                      alignment: Alignment.topCenter,
                      child: Icon(Icons.location_on, color: Colors.red.shade600, size: 48),
                    ),
                  if (me != null)
                    Marker(
                      point: _ll(me),
                      width: 26,
                      height: 26,
                      child: const _MyLocationDot(),
                    ),
                ],
              ),
              RichAttributionWidget(
                attributions: [TextSourceAttribution('OpenStreetMap contributors')],
              ),
            ],
          ),
          Positioned(
            top: 0,
            left: 0,
            right: 0,
            child: SafeArea(child: _navigating ? NavBanner(update: _nav) : _topBar()),
          ),
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
            child: SafeArea(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(0, 0, 20, 10),
                    child: FloatingActionButton.small(
                      heroTag: 'traffic',
                      onPressed: _toggleTraffic,
                      tooltip: 'Түгжрэл',
                      backgroundColor: _showTraffic ? theme.colorScheme.primary : null,
                      foregroundColor: _showTraffic ? theme.colorScheme.onPrimary : null,
                      child: const Icon(Icons.traffic),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(0, 0, 16, 12),
                    child: FloatingActionButton(
                      heroTag: 'recenter',
                      onPressed: _recenter,
                      tooltip: 'Миний байршил',
                      child: Icon(_navigating && !_follow ? Icons.navigation : Icons.my_location),
                    ),
                  ),
                  if (_navigating) _navBottomBar() else if (routeCard != null) routeCard,
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _topBar() {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Material(
            elevation: 4,
            color: theme.colorScheme.surface,
            borderRadius: BorderRadius.circular(28),
            child: InkWell(
              borderRadius: BorderRadius.circular(28),
              onTap: _openSearch,
              child: SizedBox(
                height: 56,
                child: Row(
                  children: [
                    const SizedBox(width: 16),
                    Icon(Icons.search, color: theme.colorScheme.onSurfaceVariant),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        'Хаашаа явах вэ?',
                        style: theme.textTheme.bodyLarge?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    TextButton.icon(
                      onPressed: _askPlateDigit,
                      icon: const Icon(Icons.directions_car, size: 20),
                      label: Text(_plateDigit == null ? 'Дугаар' : '…$_plateDigit'),
                    ),
                    PopupMenuButton<void>(
                      tooltip: 'Цэс',
                      itemBuilder: (_) => [
                        CheckedPopupMenuItem<void>(
                          checked: _shareTraffic == true,
                          onTap: () => _setShareTraffic(_shareTraffic != true),
                          child: const Text('Түгжрэлийн мэдээлэл хуваалцах'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (_today != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: RestrictionChip(info: _today!),
            ),
          if (_showTraffic)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: _TrafficLegend(empty: _traffic.isEmpty),
            ),
        ],
      ),
    );
  }

  Widget? _routeCard() {
    final dest = _destination;
    if (dest == null) {
      if (!_locationDenied) return null;
      return Card(
        margin: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        child: const Padding(
          padding: EdgeInsets.all(16),
          child: Text('Байршлын зөвшөөрөлгүй байна. Эхлэх цэгээ газрын зураг дээр удаан дарж, '
              'очих газраа дарж сонгоно уу.'),
        ),
      );
    }
    return RouteCard(
      title: dest.name,
      route: _loading ? null : _route,
      error: _error,
      status: _waitingForFix ? 'Таны байршлыг тогтоож байна…' : null,
      onClose: _clearRoute,
      onStart: () => _startNavigation(),
      onSteps: _showSteps,
      onSimulate: kDebugMode || _simulateButton ? () => _startNavigation(simulate: true) : null,
    );
  }

  Widget _navBottomBar() {
    final update = _nav;
    final engine = _engine;
    final route = _route;
    int? minutes;
    if (update != null && engine != null && route != null && engine.totalM > 0) {
      minutes = (route.bestDurationMin * update.remainingM / engine.totalM).ceil();
    }
    return NavBottomBar(
      remainingM: update?.remainingM,
      remainingMin: minutes,
      arrived: update?.arrived ?? false,
      onStop: _endNavigation,
    );
  }
}

class _TrafficLegend extends StatelessWidget {
  const _TrafficLegend({required this.empty});

  final bool empty;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Material(
      color: theme.colorScheme.surface,
      elevation: 3,
      borderRadius: BorderRadius.circular(20),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: empty
            ? const Text('Энэ хэсэгт одоогоор түгжрэлийн мэдээлэл алга')
            : Wrap(
                spacing: 10,
                children: [
                  for (final level in TrafficLevel.values)
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 14,
                          height: 6,
                          decoration: BoxDecoration(
                            color: trafficColor(level),
                            borderRadius: BorderRadius.circular(3),
                          ),
                        ),
                        const SizedBox(width: 4),
                        Text(trafficLabels[level]!, style: theme.textTheme.bodySmall),
                      ],
                    ),
                ],
              ),
      ),
    );
  }
}

class _MyLocationDot extends StatelessWidget {
  const _MyLocationDot();

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: Colors.blue.shade600,
        shape: BoxShape.circle,
        border: Border.all(color: Colors.white, width: 3),
        boxShadow: const [BoxShadow(color: Colors.black38, blurRadius: 6)],
      ),
    );
  }
}
