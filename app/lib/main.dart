import 'package:flutter/material.dart';

import 'screens/map_screen.dart';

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
      theme: ThemeData(colorSchemeSeed: Colors.green, useMaterial3: true),
      home: const MapScreen(),
    );
  }
}
