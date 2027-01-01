part of '../dashboard_screen.dart';

/// Isi layar bergeser mendatar; latar dan menu bawah tetap di tempat.
const _navMotion = Duration(milliseconds: 180),
    _slideMotion = Duration(milliseconds: 300);

/// Kurvanya simetris supaya layar lama dan baru bergerak menempel.
final _slideCurve = CurveTween(curve: Curves.easeInOut);

/// Bergeser dari [side] (1 kanan, -1 kiri) ke tengah layar.
Animation<Offset> _slideFrom(double side, Animation<double> animation) =>
    animation.drive(
      Tween(begin: Offset(side, 0), end: Offset.zero).chain(_slideCurve),
    );

class _SlideRoute extends PageRoute<void> {
  _SlideRoute(this.tab, {required this.builder, this.side = 1});

  /// Menu yang menyala selama halaman ini terbuka; null mengikuti dashboard.
  final _Tab? tab;
  final WidgetBuilder builder;

  /// Sisi tempat halaman ini masuk dan keluar.
  double side;
  _SlideRoute? _above;

  @override
  Color? get barrierColor => null;

  @override
  String? get barrierLabel => null;

  @override
  bool get maintainState => true;

  @override
  Duration get transitionDuration => _slideMotion;

  @override
  void didChangeNext(Route<dynamic>? nextRoute) {
    if (nextRoute is _SlideRoute) _above = nextRoute;
    super.didChangeNext(nextRoute);
  }

  @override
  Widget buildPage(
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
  ) => Semantics(
    scopesRoute: true,
    explicitChildNodes: true,
    child: Material(
      type: MaterialType.transparency,
      child: Builder(builder: builder),
    ),
  );

  @override
  Widget buildTransitions(
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) => SlideTransition(
    position: _slideFrom(side, animation),
    child: SlideTransition(
      position: secondaryAnimation.drive(
        Tween(
          begin: Offset.zero,
          end: Offset(-(_above?.side ?? 1), 0),
        ).chain(_slideCurve),
      ),
      child: child,
    ),
  );
}

/// Halaman yang sedang terbuka di atas menu bawah.
class _PageStack extends NavigatorObserver with ChangeNotifier {
  final routes = <Route<dynamic>>[];

  Iterable<_SlideRoute> get pages => routes.whereType<_SlideRoute>();
  _Tab? get tab => pages.lastOrNull?.tab;

  @override
  void didPush(Route<dynamic> route, Route<dynamic>? previousRoute) {
    routes.add(route);
    // Halaman pertama dipasang saat build, jadi tidak perlu diumumkan.
    if (previousRoute != null) notifyListeners();
  }

  @override
  void didPop(Route<dynamic> route, Route<dynamic>? previousRoute) =>
      _drop(route);

  @override
  void didRemove(Route<dynamic> route, Route<dynamic>? previousRoute) =>
      _drop(route);

  @override
  void didReplace({Route<dynamic>? newRoute, Route<dynamic>? oldRoute}) {
    final index = routes.indexWhere((route) => route == oldRoute);
    if (newRoute == null || index < 0) return;
    routes[index] = newRoute;
    notifyListeners();
  }

  void _drop(Route<dynamic> route) {
    routes.remove(route);
    notifyListeners();
  }
}

/// Lebar isi yang sama untuk halaman dan menu bawah.
Widget _frame(Widget child) => Center(
  heightFactor: 1,
  child: ConstrainedBox(
    constraints: const BoxConstraints(maxWidth: 500),
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 20),
      child: child,
    ),
  ),
);
