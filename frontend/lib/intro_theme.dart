import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'stoq_surface.dart';

const introInk = Color(0xFF161616);
const introLime = Color(0xFF96EB14);
const introMuted = Color(0xFF606060);
const introHeading = TextStyle(
  color: introInk,
  fontFamily: 'Montserrat',
  fontWeight: FontWeight.w700,
);

class IntroScaffold extends StatelessWidget {
  const IntroScaffold({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    const circle = DecoratedBox(
      decoration: BoxDecoration(
        color: Color(0x2380E600),
        shape: BoxShape.circle,
      ),
    );
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.dark,
      child: Scaffold(
        body: StoqBackdrop(
          intro: true,
          child: Stack(
            fit: StackFit.expand,
            children: [
              const Positioned(
                top: -120,
                right: -120,
                width: 240,
                height: 240,
                child: circle,
              ),
              const Positioned(
                bottom: -52,
                left: -140,
                width: 260,
                height: 260,
                child: circle,
              ),
              SafeArea(child: child),
            ],
          ),
        ),
      ),
    );
  }
}
