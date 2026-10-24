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

  Future<RouteResult> route({
    required GeoPoint start,
    required GeoPoint end,
    int? plateDigit,
  }) async {
    final http.Response res;
    try {
      res = await _client
          .post(
            Uri.parse('$_baseUrl/route'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              'start': {'lat': start.lat, 'lon': start.lon},
              'end': {'lat': end.lat, 'lon': end.lon},
              'plate_digit': plateDigit,
            }),
          )
          .timeout(const Duration(seconds: 20));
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
    return RouteResult.fromJson(body as Map<String, dynamic>);
  }

  /// Аяллын (тайрсан) GPS цэгүүдийг түгжрэлийн тооцоонд илгээнэ.
  Future<void> uploadProbes(List<ProbePoint> points) async {
    final res = await _client
        .post(
          Uri.parse('$_baseUrl/probes'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'points': [for (final p in points) p.toJson()]}),
        )
        .timeout(const Duration(seconds: 30));
    if (res.statusCode != 200) {
      throw ApiException('Түгжрэлийн мэдээлэл илгээж чадсангүй (${res.statusCode}).');
    }
  }
}
