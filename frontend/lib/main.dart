import 'package:flutter/material.dart';

import 'intro_theme.dart';
import 'splash_screen.dart';

void main() => runApp(const MyApp());

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Stoq',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: introLime,
        fontFamily: 'Instrument Sans',
        visualDensity: VisualDensity.standard,
      ),
      home: const SplashScreen(),
    );
  }
}
