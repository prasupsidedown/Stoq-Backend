import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'LoginScreen.dart';
import 'intro_theme.dart';
import 'onboarding_preferences.dart';
import 'stoq_surface.dart';

const _slides = [
  (
    title: 'Request Produk\nTanpa Ribet',
    description:
        'Toko bisa request dan memantau stok produk langsung dari aplikasi, tanpa chat berantai.',
    preview: _RequestPreview(),
  ),
  (
    title: 'Distribusi Terpantau\nReal-Time',
    description:
        'Sales dan supervisor melihat status pengiriman dan kunjungan toko secara langsung.',
    preview: _DistributionPreview(),
  ),
  (
    title: 'Approval AI Yang\nCerdas',
    description:
        'AI agent memberi rekomendasi distribusi, supervisor tinggal menyetujui dalam sekali ketuk.',
    preview: _ApprovalPreview(),
  ),
];

class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key});

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  final _pages = PageController();
  int _page = 0;
  bool _leaving = false;

  @override
  void dispose() {
    _pages.dispose();
    super.dispose();
  }

  Future<void> _openLogin() async {
    if (_leaving) return;
    _leaving = true;
    await markOnboardingSeen();
    if (!mounted) return;
    Navigator.of(context).pushReplacement<void, void>(
      MaterialPageRoute(builder: (_) => const LoginScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isLast = _page == _slides.length - 1;
    final safePadding = MediaQuery.paddingOf(context);
    return IntroScaffold(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 402),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 22),
            child: LayoutBuilder(
              builder: (context, constraints) {
                final compact = constraints.maxHeight < 700;
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    SizedBox(
                      height: compact ? 4 : math.max(4, 46 - safePadding.top),
                    ),
                    Wrap(
                      alignment: WrapAlignment.spaceBetween,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      spacing: 8,
                      runSpacing: 4,
                      children: [
                        Text(
                          'STOQ',
                          style: introHeading.copyWith(fontSize: 20),
                        ),
                        TextButton(
                          onPressed: _openLogin,
                          style: TextButton.styleFrom(
                            foregroundColor: introInk,
                            backgroundColor: const Color(0x8CFFFFFF),
                            side: const BorderSide(color: Color(0xB3FFFFFF)),
                            minimumSize: const Size(0, 40),
                            padding: const EdgeInsets.symmetric(horizontal: 18),
                          ),
                          child: const Text(
                            'Lewati',
                            style: TextStyle(fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                    Expanded(
                      child: PageView.builder(
                        controller: _pages,
                        itemCount: _slides.length,
                        onPageChanged: (index) => setState(() => _page = index),
                        itemBuilder: (context, index) {
                          final slide = _slides[index];
                          return LayoutBuilder(
                            builder: (context, viewport) =>
                                SingleChildScrollView(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.stretch,
                                    children: [
                                      ConstrainedBox(
                                        constraints: BoxConstraints(
                                          minHeight: viewport.maxHeight * 0.64,
                                        ),
                                        child: Padding(
                                          padding: const EdgeInsets.symmetric(
                                            vertical: 18,
                                          ),
                                          child: Center(child: slide.preview),
                                        ),
                                      ),
                                      const SizedBox(height: 12),
                                      Text(
                                        slide.title,
                                        style: introHeading.copyWith(
                                          fontSize: 28,
                                          height: 1.22,
                                        ),
                                      ),
                                      SizedBox(height: compact ? 16 : 32),
                                      Text(
                                        slide.description,
                                        style: const TextStyle(
                                          color: introMuted,
                                          fontSize: 16,
                                          height: 1.28,
                                          letterSpacing: 0,
                                        ),
                                      ),
                                      const SizedBox(height: 12),
                                    ],
                                  ),
                                ),
                          );
                        },
                      ),
                    ),
                    Semantics(
                      label: 'Halaman ${_page + 1} dari ${_slides.length}',
                      child: Row(
                        children: [
                          for (var index = 0; index < _slides.length; index++)
                            AnimatedContainer(
                              duration: const Duration(milliseconds: 180),
                              width: index == _page ? 28 : 10,
                              height: 10,
                              margin: const EdgeInsets.only(right: 8),
                              decoration: BoxDecoration(
                                color: index == _page
                                    ? introInk
                                    : const Color(0x33161616),
                                borderRadius: BorderRadius.circular(5),
                              ),
                            ),
                        ],
                      ),
                    ),
                    SizedBox(height: compact ? 16 : 40),
                    FilledButton(
                      onPressed: isLast
                          ? _openLogin
                          : () => _pages.animateToPage(
                              _page + 1,
                              duration: const Duration(milliseconds: 260),
                              curve: Curves.easeOutCubic,
                            ),
                      style: FilledButton.styleFrom(
                        backgroundColor: introLime,
                        foregroundColor: introInk,
                        minimumSize: const Size.fromHeight(56),
                        elevation: 4,
                        shadowColor: const Color(0x6696EB14),
                        textStyle: introHeading.copyWith(fontSize: 17),
                      ),
                      child: Text(isLast ? 'Mulai Sekarang' : 'Lanjut'),
                    ),
                    SizedBox(
                      height: compact
                          ? 12
                          : math.max(12, 62 - safePadding.bottom),
                    ),
                  ],
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

class _PreviewCard extends StatelessWidget {
  const _PreviewCard({required this.child, this.dark = false});

  final Widget child;
  final bool dark;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: dark ? const Color(0xD9161616) : const Color(0x80FFFFFF),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: const Color(0xB3FFFFFF)),
        boxShadow: const [
          BoxShadow(
            color: Color(0x18193217),
            blurRadius: 18,
            offset: Offset(0, 8),
          ),
        ],
      ),
      child: child,
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge(this.label, this.fill, {this.color = introInk, this.icon});

  final String label;
  final Color fill;
  final Color color;
  final String? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
      decoration: BoxDecoration(
        color: fill,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon case final name?) ...[
            _PreviewIcon(name, size: 17, color: color),
            const SizedBox(width: 4),
          ],
          Flexible(
            child: Text(
              label,
              style: TextStyle(
                color: color,
                fontSize: 12,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _PreviewIcon extends StatelessWidget {
  const _PreviewIcon(this.name, {this.size = 25, this.color = introInk});

  final String name;
  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) =>
      StoqIcon('stoq-onboard-$name', size: size, color: color);
}

class _PreviewRow extends StatelessWidget {
  const _PreviewRow(
    this.title,
    this.description,
    this.icon, {
    this.badge,
    this.dark = false,
  });

  final String title;
  final String description;
  final String icon;
  final _Badge? badge;
  final bool dark;

  @override
  Widget build(BuildContext context) {
    const label = TextStyle(
      color: introInk,
      fontSize: 16,
      fontWeight: FontWeight.w600,
    );
    const detail = TextStyle(color: introMuted, fontSize: 14);
    return Row(
      children: [
        CircleAvatar(
          radius: 22,
          backgroundColor: dark
              ? const Color(0xFF30391F)
              : const Color(0xCCFFFFFF),
          child: _PreviewIcon(icon, color: dark ? introLime : introInk),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: dark
                ? [
                    Text(
                      description,
                      style: detail.copyWith(color: Colors.white70),
                    ),
                    Text(
                      title,
                      style: introHeading.copyWith(
                        color: Colors.white,
                        fontSize: 20,
                      ),
                    ),
                  ]
                : [Text(title, style: label), Text(description, style: detail)],
          ),
        ),
        if (badge case final status?) ...[
          const SizedBox(width: 8),
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 120),
            child: status,
          ),
        ],
      ],
    );
  }
}

class _PreviewPill extends StatelessWidget {
  const _PreviewPill(this.label, {this.fill = introLime});

  final String label;
  final Color fill;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 8),
      decoration: BoxDecoration(
        color: fill,
        borderRadius: BorderRadius.circular(28),
      ),
      alignment: Alignment.center,
      child: Text(
        label,
        textAlign: TextAlign.center,
        style: const TextStyle(
          color: introInk,
          fontSize: 16,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}

class _RequestPreview extends StatelessWidget {
  const _RequestPreview();

  @override
  Widget build(BuildContext context) {
    return const _PreviewCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Request Produk',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
              ),
              _Badge('Pending', Color(0xFFFFD77B), color: Color(0xFF6A3C00)),
            ],
          ),
          SizedBox(height: 14),
          _PreviewRow(
            'Kopi Sachet',
            'Stok toko: 15 unit',
            'package',
            badge: _Badge('× 24', introInk, color: Colors.white),
          ),
          SizedBox(height: 14),
          _PreviewRow(
            'Teh Celup',
            'Stok toko: 8 unit',
            'package',
            badge: _Badge('× 12', introInk, color: Colors.white),
          ),
          SizedBox(height: 14),
          _PreviewPill('Kirim Request'),
        ],
      ),
    );
  }
}

class _DistributionPreview extends StatelessWidget {
  const _DistributionPreview();

  @override
  Widget build(BuildContext context) {
    return const Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        _PreviewCard(
          dark: true,
          child: _PreviewRow(
            '6 pengiriman',
            'Sedang Dikirim',
            'truck',
            dark: true,
          ),
        ),
        SizedBox(height: 12),
        _PreviewCard(
          child: _PreviewRow(
            'Toko A',
            '16 unit ditugaskan',
            'truck',
            badge: _Badge(
              'Ditugaskan',
              Color(0xFFB6DEFB),
              color: Color(0xFF004478),
            ),
          ),
        ),
        SizedBox(height: 12),
        _PreviewCard(
          child: _PreviewRow(
            'Toko B',
            '8 unit dikirim',
            'package',
            badge: _Badge(
              'Selesai',
              Color(0xFFB0F080),
              color: Color(0xFF164709),
            ),
          ),
        ),
      ],
    );
  }
}

class _ApprovalPreview extends StatelessWidget {
  const _ApprovalPreview();

  @override
  Widget build(BuildContext context) {
    return _PreviewCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _Badge('Rekomendasi AI', Color(0xFF45EDFA), icon: 'sparkle'),
          const SizedBox(height: 14),
          Text(
            'Kirim 24 unit Kopi Sachet ke Toko A!',
            style: introHeading.copyWith(fontSize: 18),
          ),
          const SizedBox(height: 14),
          const _Badge(
            'Didukung analisis data real-time',
            Color(0xFFB0F080),
            color: Color(0xFF164709),
          ),
          const SizedBox(height: 14),
          const Row(
            children: [
              Expanded(child: _Stock('Stok sekarang', '15 unit')),
              SizedBox(width: 10),
              Expanded(
                child: _Stock('Setelah dikirim', '39 unit', highlighted: true),
              ),
            ],
          ),
          const SizedBox(height: 14),
          const Row(
            children: [
              Expanded(child: _PreviewPill('Tolak', fill: Color(0xBFFFFFFF))),
              SizedBox(width: 10),
              Expanded(child: _PreviewPill('Setujui')),
            ],
          ),
        ],
      ),
    );
  }
}

class _Stock extends StatelessWidget {
  const _Stock(this.label, this.quantity, {this.highlighted = false});

  final String label;
  final String quantity;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: highlighted ? const Color(0xFFDFF6C9) : const Color(0xBFFFFFFF),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(color: introMuted, fontSize: 13)),
          Text(
            quantity,
            style: introHeading.copyWith(
              color: highlighted ? const Color(0xFF164709) : introInk,
              fontSize: 18,
            ),
          ),
        ],
      ),
    );
  }
}
