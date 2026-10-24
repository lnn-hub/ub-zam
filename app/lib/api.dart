import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';
import 'models.dart';
import 'traffic/trip_recorder.dart';

class ApiException implements Exception {
  ApiException(this.message);

  final String message;

  @override
  String toString() => message;
}

class Api {
  Api({http.Client? client, String? baseUrl})
      : _client = client ?? http.Client(),
        _baseUrl = baseUrl ?? backendUrl;

  final http.Client _client;
  final String _baseUrl;

  static const _json = {'Content-Type': 'application/json'};

  Future<RouteResult> route({
    required GeoPoint start,
    required GeoPoint end,
    int? plateDigit,
  }) async {
    final body = await _request(() => _client.post(
          Uri.parse('$_baseUrl/route'),
          headers: _json,
          body: jsonEncode({
            'start': {'lat': start.lat, 'lon': start.lon},
            'end': {'lat': end.lat, 'lon': end.lon},
            'plate_digit': plateDigit,
          }),
        ));
    return RouteResult.fromJson(body as Map<String, dynamic>);
  }

  Future<List<Place>> search(String query, {GeoPoint? near}) async {
    final uri = Uri.parse('$_baseUrl/search').replace(queryParameters: {
      'q': query,
      if (near != null) 'lat': '${near.lat}',
      if (near != null) 'lon': '${near.lon}',
    });
    final body = await _request(() => _client.get(uri));
    return [for (final p in body as List) Place.fromJson(p as Map<String, dynamic>)];
  }

  /// Газрын зургийн хүрээнд орох замын хэсгүүдийн одоогийн түгжрэл.
  Future<List<TrafficSegment>> trafficMap({
    required double south,
    required double west,
    required double north,
    required double east,
  }) async {
    final uri = Uri.parse('$_baseUrl/traffic/map').replace(queryParameters: {
      'south': '$south',
      'west': '$west',
      'north': '$north',
      'east': '$east',
    });
    final body = await _request(() => _client.get(uri));
    return [for (final s in body as List) TrafficSegment.fromJson(s as Map<String, dynamic>)];
  }

  /// Өнөөдрийн (одоогийн) хязгаарлалт.
  Future<RestrictionInfo> restriction(int digit) async {
    final uri = Uri.parse('$_baseUrl/restriction').replace(queryParameters: {'digit': '$digit'});
    final body = await _request(() => _client.get(uri));
    return RestrictionInfo.fromJson(body as Map<String, dynamic>);
  }

  /// Аяллын (тайрсан) GPS цэгүүдийг түгжрэлийн тооцоонд илгээнэ.
  Future<void> uploadProbes(List<ProbePoint> points) async {
    await _request(
      () => _client.post(
        Uri.parse('$_baseUrl/probes'),
        headers: _json,
        body: jsonEncode({'points': [for (final p in points) p.toJson()]}),
      ),
      timeout: const Duration(seconds: 30),
    );
  }

  Future<Object?> _request(
    Future<http.Response> Function() send, {
    Duration timeout = const Duration(seconds: 20),
  }) async {
    final http.Response res;
    try {
      res = await send().timeout(timeout);
    } on TimeoutException {
      throw ApiException('Сервер хариу өгөхгүй байна. Интернэтээ шалгаад дахин оролдоно уу.');
    } on Exception {
      throw ApiException('Сервертэй холбогдож чадсангүй. Интернэтээ шалгана уу.');
    }

    // FastAPI нь charset заадаггүй тул кирилл үсгийг зөв уншихын тулд UTF-8-аар задална.
    final Object? body;
    try {
      body = jsonDecode(utf8.decode(res.bodyBytes));
    } on FormatException {
      throw ApiException('Серверийн хариуг уншиж чадсангүй (${res.statusCode}).');
    }
    if (res.statusCode != 200) {
      final detail = body is Map ? body['detail'] : null;
      throw ApiException(detail is String ? detail : 'Алдаа гарлаа (${res.statusCode}).');
    }
    return body;
  }
}
