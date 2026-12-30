import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

const stoqInk = Color(0xFF12221C);
const stoqMuted = Color(0xFF354E44);
const stoqLime = Color(0xFF96EB14);

class StoqBackdrop extends StatelessWidget {
  const StoqBackdrop({super.key, required this.child, this.intro = false});

  final Widget child;
  final bool intro;

  @override
  Widget build(BuildContext context) => CustomPaint(
    painter: _BackdropPainter(intro),
    child: SizedBox.expand(child: child),
  );
}

class _BackdropPainter extends CustomPainter {
  const _BackdropPainter(this.intro);

  final bool intro;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.isEmpty) return;
    const unit = Rect.fromLTWH(0, 0, 1, 1);
    canvas.save();
    canvas.scale(size.width, size.height);
    if (intro) {
      canvas.drawRect(
        unit,
        Paint()
          ..shader = ui.Gradient.linear(
            const Offset(.12, 0),
            const Offset(.83, .84),
            const [Color(0xFFCFEF8E), Color(0xFFEAF6F2), Color(0xFFF6F9E8)],
            const [0, .5, 1],
          ),
      );
      canvas.restore();
      return;
    }
    canvas.drawRect(
      unit,
      Paint()
        ..shader = ui.Gradient.linear(
          Offset.zero,
          const Offset(1, 1),
          const [
            Color(0xFFD5FA96),
            Color(0xFFEAF7DF),
            Color(0xFFE1F3EF),
            Color(0xFFB9EACE),
          ],
          const [0, .28, .60, 1],
        ),
    );
    void wash(
      Offset center,
      Size radius,
      List<Color> colors,
      List<double> stops,
    ) {
      canvas.save();
      canvas.translate(center.dx, center.dy);
      canvas.scale(radius.width, radius.height);
      canvas.drawRect(
        Rect.fromLTRB(
          -center.dx / radius.width,
          -center.dy / radius.height,
          (1 - center.dx) / radius.width,
          (1 - center.dy) / radius.height,
        ),
        Paint()..shader = ui.Gradient.radial(Offset.zero, 1, colors, stops),
      );
      canvas.restore();
    }

    wash(
      const Offset(1.05, .17),
      const Size(.84, .52),
      const [Color(0xA692E0CB), Color(0x33C0F6DF), Color(0x00B5F2DE)],
      const [0, .75, 1],
    );
    wash(
      const Offset(.95, 1.01),
      const Size(.89, .43),
      const [Color(0xBFC3F658), Color(0x00C3F658)],
      const [0, 1],
    );
    canvas.drawRect(
      unit,
      Paint()
        ..shader = ui.Gradient.linear(
          const Offset(.15, .15),
          const Offset(.85, .85),
          const [
            Colors.transparent,
            Color(0x29FFFFFF),
            Color(0x52FFFFFF),
            Color(0x12FFFFFF),
            Colors.transparent,
          ],
          const [0, .47, .48, .82, 1],
        ),
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(_BackdropPainter oldDelegate) =>
      intro != oldDelegate.intro;
}

class StoqSurface extends StatelessWidget {
  const StoqSurface({
    super.key,
    required this.child,
    this.dark = false,
    this.radius = 18,
    this.padding = EdgeInsets.zero,
    this.onTap,
  });

  final Widget child;
  final bool dark;
  final double radius;
  final EdgeInsets padding;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final borderRadius = BorderRadius.circular(radius);
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: borderRadius,
        boxShadow: dark
            ? const [
                BoxShadow(
                  color: Color(0x401B473A),
                  blurRadius: 18,
                  offset: Offset(0, 7),
                  spreadRadius: -5,
                ),
              ]
            : null,
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: borderRadius,
        clipBehavior: Clip.antiAlias,
        child: Ink(
          decoration: BoxDecoration(
            borderRadius: borderRadius,
            border: Border.all(
              color: dark ? const Color(0x75FFFFFF) : Colors.white,
            ),
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: dark
                  ? const [
                      Color(0xFF3E534B),
                      Color(0xFF1D3029),
                      Color(0xFF3D5749),
                    ]
                  : const [Color(0xCFFFFFFF), Color(0x96FFFFFF)],
              stops: dark ? const [0, .46, 1] : null,
            ),
          ),
          child: InkWell(
            onTap: onTap,
            borderRadius: borderRadius,
            focusColor: dark
                ? const Color(0x4496EB14)
                : const Color(0x30345725),
            child: Padding(padding: padding, child: child),
          ),
        ),
      ),
    );
  }
}

class StoqIcon extends StatelessWidget {
  const StoqIcon(this.name, {super.key, this.color = stoqInk, this.size = 22});

  final String name;
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) => SvgPicture.asset(
    'assets/icons/$name.svg',
    width: size,
    height: size,
    colorFilter: ColorFilter.mode(color, BlendMode.srcIn),
    excludeFromSemantics: true,
  );
}
