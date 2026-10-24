import 'package:flutter/material.dart';

import 'models.dart';

const Color brandGreen = Color(0xFF0F7B4A);

Color trafficColor(TrafficLevel level) {
  switch (level) {
    case TrafficLevel.free:
      return Colors.green.shade600;
    case TrafficLevel.slow:
      return Colors.orange.shade600;
    case TrafficLevel.jam:
      return Colors.red.shade600;
    case TrafficLevel.stopped:
      return const Color(0xFF7B1F1F);
  }
}

const trafficLabels = {
  TrafficLevel.free: 'Чөлөөтэй',
  TrafficLevel.slow: 'Удаан',
  TrafficLevel.jam: 'Түгжрэлтэй',
  TrafficLevel.stopped: 'Зогссон',
};

ThemeData buildTheme(Brightness brightness) {
  final scheme = ColorScheme.fromSeed(seedColor: brandGreen, brightness: brightness);
  return ThemeData(
    colorScheme: scheme,
    useMaterial3: true,
    cardTheme: CardThemeData(
      elevation: 4,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
    ),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
  );
}

/// Хязгаарлалтын төлөвийн өнгө: улаан = одоо хязгаарлалттай, улбар шар = өнөөдөр, ногоон = чөлөөтэй.
Color restrictionColor({required bool activeNow, required bool restrictedToday}) {
  if (activeNow) return Colors.red.shade600;
  if (restrictedToday) return Colors.orange.shade700;
  return Colors.green.shade600;
}
