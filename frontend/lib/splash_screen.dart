import 'package:flutter/material.dart';

import 'LoginScreen.dart';
import 'intro_theme.dart';
import 'onboarding_preferences.dart';
import 'onboarding_screen.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _progress;

  @override
  void initState() {
    super.initState();
    _progress = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    );
    final seen = hasSeenOnboarding();
    _progress.forward().then((_) async {
      final skip = await seen;
      if (!mounted) return;
      Navigator.of(context).pushReplacement<void, void>(
        MaterialPageRoute(
          builder: (_) => skip ? const LoginScreen() : const OnboardingScreen(),
        ),
      );
    });
  }

  @override
  void dispose() {
    _progress.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return IntroScaffold(
      child: Stack(
        fit: StackFit.expand,
        children: [
          Align(
            alignment: const Alignment(0, -0.09),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 24),
              child: FittedBox(
                fit: BoxFit.scaleDown,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 88,
                      height: 88,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: introInk,
                        borderRadius: BorderRadius.circular(24),
                      ),
                      child: Text(
                        'S',
                        style: introHeading.copyWith(
                          color: introLime,
                          fontSize: 48,
                        ),
                      ),
                    ),
                    const SizedBox(height: 24),
                    Text('STOQ', style: introHeading.copyWith(fontSize: 44)),
                    const SizedBox(height: 12),
                    const Text(
                      'Stok terpantau, distribusi cerdas.',
                      style: TextStyle(color: introMuted, fontSize: 16),
                    ),
                  ],
                ),
              ),
            ),
          ),
          Align(
            alignment: const Alignment(0, 0.74),
            child: SizedBox(
              width: 120,
              child: AnimatedBuilder(
                animation: _progress,
                builder: (context, child) => LinearProgressIndicator(
                  value: 0.6 + 0.4 * _progress.value,
                  minHeight: 6,
                  trackGap: 0,
                  stopIndicatorRadius: 0,
                  borderRadius: BorderRadius.circular(3),
                  color: introLime,
                  backgroundColor: const Color(0x26161616),
                  semanticsLabel: 'Memuat Stoq',
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
