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
import '../nav/phrases_mn.dart';
import '../nav/simulator.dart';
import '../settings_store.dart';
import '../traffic/trip_recorder.dart';
import '../voice.dart';
import '../widgets/maneuver_icon.dart';

LatLng _ll(GeoPoint p) => LatLng(p.lat, p.lon);

/// Газрын зураг дээр хоёр цэг дарж маршрут гаргаад, алхам алхмаар навигаци хийнэ.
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

  GeoPoint? _start;
  GeoPoint? _end;
  RouteResult? _route;
  bool _loading = false;
  String? _error;
  int? _plateDigit;
  bool? _shareTraffic;

  NavigationEngine? _engine;
  TripRecorder? _recorder;
  NavUpdate? _nav;
  GeoPoint? _me;
  StreamSubscription<Position>? _gps;
  Timer? _simTimer;
  bool _rerouting = false;
  DateTime _lastReroute = DateTime.fromMillisecondsSinceEpoch(0);

  bool get _navigating => _engine != null;

  @override
  void initState() {
    super.initState();
    _voice.init();
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadSettings());
  }

  @override
  void dispose() {
    _stopTracking();
    _voice.stop();
    super.dispose();
  }

  Future<void> _loadSettings() async {
    final digit = await _settings.plateDigit();
    final share = await _settings.shareTraffic();
    if (!mounted) return;
    setState(() {
      _plateDigit = digit;
      _shareTraffic = share;
    });
    if (digit == null) await _askPlateDigit();
  }

  // ---------- Маршрут ----------

  void _onTap(TapPosition _, LatLng p) {
    if (_navigating || _loading) return;
    final point = GeoPoint(p.latitude, p.longitude);
    setState(() {
      _error = null;
      if (_start == null || _end != null) {
        _start = point;
        _end = null;
        _route = null;
      } else {
        _end = point;
      }
    });
    if (_end != null) _fetchRoute();
  }

  Future<RouteResult?> _fetchRoute({GeoPoint? from}) async {
    final start = from ?? _start;
    final end = _end;
    if (start == null || end == null) return null;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final route = await _api.route(start: start, end: end, plateDigit: _plateDigit);
      if (mounted) setState(() => _route = route);
      return route;
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
      return null;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  // ---------- Навигаци ----------

  Future<void> _startNavigation({bool simulate = false}) async {
    final route = _route;
    if (route == null || route.shape.length < 2) return;
    if (!simulate && !await _ensureLocationPermission()) return;
    // Туршилтын (симуляци) аяллыг хэзээ ч бичихгүй: хуурамч хурд түгжрэлийн өгөгдлийг бохирдуулна.
    final record = !simulate && await _askShareTraffic();
    if (!mounted) return;
    _recorder = record ? TripRecorder() : null;
    setState(() {
      _engine = NavigationEngine(shape: route.shape, steps: route.steps);
      _nav = null;
      _me = null;
    });
    WakelockPlus.enable();
    if (!_voice.available) {
      _showSnack('Утсанд монгол дуу хоолой суугаагүй тул заавар зөвхөн дэлгэцэнд гарна.');
    }

    if (simulate) {
      final sim = RouteSimulator(route.shape, speedMps: 12);
      _simTimer = Timer.periodic(const Duration(seconds: 1), (_) {
        _onPosition(sim.advance(1), speedMps: sim.speedMps, accuracyM: 5);
        if (sim.finished) _simTimer?.cancel();
      });
    } else {
      _gps = Geolocator.getPositionStream(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.bestForNavigation,
          distanceFilter: 3,
        ),
      ).listen(
        (pos) {
          final p = GeoPoint(pos.latitude, pos.longitude);
          _recorder?.add(p, at: pos.timestamp, accuracyM: pos.accuracy);
          _onPosition(p, speedMps: pos.speed < 0 ? 0 : pos.speed, accuracyM: pos.accuracy);
        },
        onError: (Object _) => _showSnack('GPS дохио алга байна.'),
      );
    }
  }

  void _onPosition(GeoPoint p, {required double speedMps, required double accuracyM}) {
    final engine = _engine;
    if (engine == null || !mounted) return;
    final update = engine.update(p, speedMps: speedMps, accuracyM: accuracyM);
    final shown = update.offRoute ? p : update.snapped;
    setState(() {
      _nav = update;
      _me = shown;
    });
    final zoom = _map.camera.zoom;
    _map.move(_ll(shown), zoom < 16 ? 16 : zoom);

    final text = update.announcement;
    if (text != null) _voice.say(text);
    if (update.arrived) {
      _stopTracking();
    } else if (update.offRoute) {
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
    _gps?.cancel();
    _gps = null;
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

  void _endNavigation() {
    _stopTracking();
    _voice.stop();
    setState(() {
      _engine = null;
      _nav = null;
      _me = null;
    });
  }

  Future<bool> _ensureLocationPermission() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      _showSnack('Утасныхаа GPS-ийг асаана уу.');
      return false;
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      _showSnack('Навигаци ажиллахад байршлын зөвшөөрөл хэрэгтэй.');
      return false;
    }
    return true;
  }

  // ---------- Тохиргоо ----------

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
                label: Text('$d'),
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
    if (_start != null && _end != null && !_navigating) _fetchRoute();
  }

  void _showSnack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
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

  // ---------- Дэлгэц ----------

  Marker _pin(GeoPoint p, Color color, IconData icon) => Marker(
        point: _ll(p),
        width: 40,
        height: 40,
        child: Icon(icon, color: color, size: 36),
      );

  @override
  Widget build(BuildContext context) {
    final route = _route;
    return Scaffold(
      appBar: _navigating
          ? null
          : AppBar(
              title: const Text('УБ Зам'),
              actions: [
                TextButton.icon(
                  onPressed: _askPlateDigit,
                  icon: const Icon(Icons.directions_car),
                  label: Text(_plateDigit == null ? 'Дугаар' : 'Сүүлийн цифр: $_plateDigit'),
                ),
                PopupMenuButton<void>(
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
      body: Stack(
        children: [
          FlutterMap(
            mapController: _map,
            options: MapOptions(
              initialCenter: LatLng(ubCenterLat, ubCenterLon),
              initialZoom: 13,
              onTap: _onTap,
            ),
            children: [
              TileLayer(urlTemplate: tileUrl, userAgentPackageName: appPackageName),
              if (route != null)
                PolylineLayer(
                  polylines: [
                    Polyline(
                      points: [for (final p in route.shape) _ll(p)],
                      strokeWidth: 6,
                      color: Colors.blue.shade700,
                    ),
                  ],
                ),
              MarkerLayer(
                markers: [
                  if (_start != null) _pin(_start!, Colors.green, Icons.trip_origin),
                  if (_end != null) _pin(_end!, Colors.red, Icons.place),
                  if (_me != null) _pin(_me!, Colors.blue, Icons.navigation),
                ],
              ),
              RichAttributionWidget(
                attributions: [TextSourceAttribution('OpenStreetMap contributors')],
              ),
            ],
          ),
          if (_navigating)
            Positioned(
              top: 0,
              left: 0,
              right: 0,
              child: SafeArea(child: _NavBanner(update: _nav)),
            ),
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
            child: SafeArea(child: _navigating ? _navBottomBar() : _infoCard()),
          ),
          if (_loading) const Center(child: CircularProgressIndicator()),
        ],
      ),
    );
  }

  Widget _infoCard() {
    final route = _route;
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.all(12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_error != null)
              Text(_error!, style: TextStyle(color: theme.colorScheme.error))
            else if (route == null)
              Text(_start == null
                  ? 'Газрын зураг дээр эхлэх цэгээ дарна уу.'
                  : 'Одоо очих газраа дарна уу.'),
            if (route != null) ...[
              Text(
                '${route.distanceKm.toStringAsFixed(1)} км · ${route.durationMin.round()} мин',
                style: theme.textTheme.headlineSmall,
              ),
              Text('Түгжрэлгүй үеийн хугацаа', style: theme.textTheme.bodySmall),
              if (route.restriction != null) ...[
                const SizedBox(height: 8),
                _RestrictionBanner(info: route.restriction!),
              ],
              for (final w in route.warnings)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(w, style: theme.textTheme.bodySmall),
                ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: () => _startNavigation(),
                      icon: const Icon(Icons.navigation),
                      label: const Text('Эхлүүлэх'),
                    ),
                  ),
                  const SizedBox(width: 8),
                  OutlinedButton(onPressed: _showSteps, child: const Text('Заавар')),
                ],
              ),
              if (kDebugMode)
                TextButton(
                  onPressed: () => _startNavigation(simulate: true),
                  child: const Text('Туршилтаар явуулах (эмулятор)'),
                ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _navBottomBar() {
    final update = _nav;
    final engine = _engine;
    final route = _route;
    var summary = '';
    if (update != null && engine != null && route != null && engine.totalM > 0) {
      final minutes = (route.durationMin * update.remainingM / engine.totalM).ceil();
      summary = '${distanceLabel(update.remainingM)} · $minutes мин';
    }
    return Card(
      margin: const EdgeInsets.all(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        child: Row(
          children: [
            Expanded(child: Text(summary, style: Theme.of(context).textTheme.titleLarge)),
            FilledButton.tonal(
              onPressed: _endNavigation,
              child: Text(update?.arrived == true ? 'Дуусгах' : 'Зогсоох'),
            ),
          ],
        ),
      ),
    );
  }
}

/// Дээд талын том заавар: сум, зай, юу хийх.
class _NavBanner extends StatelessWidget {
  const _NavBanner({required this.update});

  final NavUpdate? update;

  @override
  Widget build(BuildContext context) {
    final u = update;
    final IconData icon;
    final String title;
    final String subtitle;
    if (u == null) {
      icon = Icons.gps_not_fixed;
      title = 'GPS хайж байна…';
      subtitle = '';
    } else if (u.offRoute) {
      icon = Icons.alt_route;
      title = 'Маршрутаас гарлаа';
      subtitle = 'Шинэ маршрут тооцож байна…';
    } else if (u.arrived) {
      icon = Icons.flag;
      title = 'Ирлээ';
      subtitle = u.nextStep.text;
    } else {
      icon = maneuverIcon(u.nextStep.type);
      title = distanceLabel(u.distanceToNextM);
      subtitle = u.nextStep.isDestination ? capitalizeFirst(u.nextStep.action) : u.nextStep.text;
    }

    return Container(
      margin: const EdgeInsets.all(8),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.green.shade800,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          Icon(icon, size: 56, color: Colors.white),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 32,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                if (subtitle.isNotEmpty)
                  Text(subtitle, style: const TextStyle(color: Colors.white, fontSize: 18)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _RestrictionBanner extends StatelessWidget {
  const _RestrictionBanner({required this.info});

  final RestrictionInfo info;

  @override
  Widget build(BuildContext context) {
    final Color color;
    final IconData icon;
    if (info.activeNow) {
      color = Colors.red;
      icon = Icons.block;
    } else if (info.restrictedToday) {
      color = Colors.orange;
      icon = Icons.warning_amber;
    } else {
      color = Colors.green;
      icon = Icons.check_circle;
    }
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        children: [
          Icon(icon, color: color),
          const SizedBox(width: 8),
          Expanded(child: Text(info.message)),
        ],
      ),
    );
  }
}
