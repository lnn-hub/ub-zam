import 'package:flutter/material.dart';

import 'screens/map_screen.dart';
import 'theme.dart';

void main() {
  runApp(const UbZamApp());
}

class UbZamApp extends StatelessWidget {
  const UbZamApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'УБ Зам',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(Brightness.light),
      darkTheme: buildTheme(Brightness.dark),
      themeMode: ThemeMode.system,
      home: const MapScreen(),
    );
  }
}
