import 'dart:async';

import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../demo_role.dart';
import '../operations/application/operations.dart';
import '../operations/application/workspace.dart';
import '../operations/data/demo_workspace.dart';
import '../operations/data/sales_photo_reader.dart';
import '../operations/domain/monitoring.dart';
import '../operations/domain/products.dart';
import '../operations/domain/sales_activity.dart';
import '../operations/domain/supervisor_decision.dart';
import '../operations/domain/toko_transaction.dart';
import '../operations/domain/wib.dart';
import '../stoq_surface.dart';

part 'sales/sales_flow.dart';
part 'sales/sales_report.dart';
part 'shared/field_page.dart';
part 'shared/handoff_states.dart';
part 'shared/page_motion.dart';
part 'supervisor/supervisor_flow.dart';
part 'toko/toko_flow.dart';

const _navInk = Color(0xFFE0EDE7);
const _amber = (Color(0xFFFFEFCB), Color(0xFF714306));
const _space = SizedBox(height: 16);
const _smallSpace = SizedBox(height: 8);

enum _Tab {
  home('Beranda', 'stoq-home'),
  request('Permintaan', 'stoq-request'),
  tasks('Penugasan', 'stoq-clipboard'),
  boxes('Stok', 'stoq-boxes'),
  stock('Stok', 'stoq-stock'),
  history('Riwayat', 'stoq-history'),
  team('Sales', 'stoq-team'),
  ai('AI Agent', 'stoq-ai');

  const _Tab(this.label, this.icon);
  final String label;
  final String icon;
}

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key, required this.role, this.workspace});

  final DemoRole role;
  final Workspace? workspace;

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  _Tab _tab = _Tab.home;
  late final Workspace _workspace = widget.workspace ?? DemoWorkspace();
  late final AppLifecycleListener _lifecycle;
  bool _loading = false;
  String? _loadError;

  /// Memberi tahu halaman yang sedang terbuka di atas dashboard bahwa data berubah.
  final _changes = ValueNotifier(0);
  final _pages = _PageStack();

  /// Menu asal bila menu ini dibuka lewat pintasan, untuk tombol kembali.
  List<_Tab> _trail = const [];

  /// Sisi datangnya isi menu yang baru dipilih: 1 kanan, -1 kiri.
  double _side = 1;

  /// Bertambah saat menu dipilih dari halaman lain. Halaman itu yang bergeser,
  /// jadi isi dashboard di bawahnya langsung berganti.
  int _jumps = 0;

  /// Null saat memakai server.
  DemoWorkspace? get _demo => switch (_workspace) {
    final DemoWorkspace demo => demo,
    _ => null,
  };
  WorkspaceInfo get _info => _workspace.info;
  Operations get _operations => _workspace.operations;
  TokoView get _tokoData => _operations.toko;
  final _demoRead = DemoListRead();
  SalesView get _salesData => _operations.sales;
  SupervisorView get _spv => _operations.supervisor;
  TokoKind? _historyFilter;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onResume: _refresh);
    _refresh();
  }

  @override
  void setState(VoidCallback fn) {
    super.setState(fn);
    _changes.value++;
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _changes.dispose();
    _pages.dispose();
    unawaited(_workspace.close());
    super.dispose();
  }

  Future<void> _refresh() async {
    if (_demo != null || _loading) return;
    setState(() {
      _loading = true;
      _loadError = null;
    });
    try {
      await _workspace.load();
    } on OperationException catch (error) {
      if (!mounted) return;
      if (error.sessionEnded) return _showFailure(error);
      _loadError = error.message;
    }
    if (!mounted) return;
    setState(() => _loading = false);
    // Analisis bisa dimulai dari perangkat lain atau oleh permintaan toko.
    if (_loadError == null && _spv.calculating) {
      await _perform(() => _operations.recalculatePlan());
    }
  }

  /// Sesi yang berakhir membawa pengguna kembali ke layar masuk.
  void _showFailure(OperationException error) {
    ScaffoldMessenger.of(context)
      ..clearSnackBars()
      ..showSnackBar(SnackBar(content: Text(error.message)));
    if (error.sessionEnded) {
      Navigator.of(context).popUntil((route) => route.isFirst);
    }
  }

  /// Jalankan satu tindakan. Bila gagal, pesannya tampil dan halaman tetap terbuka.
  Future<(bool, T?)> _perform<T>(FutureOr<T> Function() action) async {
    try {
      final pending = action();
      final result = pending is Future<T> ? await pending : pending;
      if (mounted) setState(() {});
      return (true, result);
    } on OperationException catch (error) {
      if (mounted) {
        setState(() {});
        _showFailure(error);
      }
      return (false, null);
    }
  }

  Future<void> _confirmLogout() async {
    final leave = await _salesConfirmation(
      context,
      title: 'Keluar dari akun ini?',
      detail: 'Kamu perlu memasukkan kata sandi lagi untuk masuk.',
      label: 'Keluar',
    );
    if (leave == true && mounted) Navigator.of(context).pop();
  }

  /// Dari dashboard: akun demo langsung keluar, akun server ditanya dulu.
  void _leave() {
    if (_demo == null) {
      _confirmLogout();
      return;
    }
    final app = Navigator.of(context);
    if (app.canPop()) app.pop();
  }

  void _open(_SlideRoute route) => _pages.navigator!.push(route);

  void _replace(_SlideRoute route) => _pages.navigator!.pushReplacement(route);

  List<_Tab> get _tabs => switch (widget.role) {
    DemoRole.toko => _tokoTabs,
    DemoRole.sales => _salesTabs,
    DemoRole.supervisor => _supervisorTabs,
  };

  /// Layar bergeser searah letak menu: menu di kanan datang dari kanan.
  void _goTab(_Tab tab, {List<_Tab> trail = const []}) {
    final active = _pages.tab ?? _tab;
    final side = _tabs.indexOf(tab) > _tabs.indexOf(active) ? 1.0 : -1.0;
    if (widget.role == DemoRole.sales && tab == _Tab.boxes) {
      if (active != tab) _openSalesStock(null, side);
      return;
    }
    final top = _pages.pages.last;
    if (top.isFirst) {
      _side = side;
    } else {
      final pages = _pages.navigator!;
      // Hanya halaman teratas yang boleh terlihat bergeser keluar.
      for (final route in [..._pages.routes]) {
        if (!route.isFirst && route != top) pages.removeRoute(route);
      }
      top.side = -side;
      pages.pop();
      _jumps++;
    }
    setState(() {
      if (tab != _tab) _trail = trail;
      _tab = tab;
    });
    final read = _readFor(tab);
    if (read != null && read.attempts == 0) _refreshDemoList(read);
    _refresh();
  }

  /// Pintasan di dalam halaman membuka menu lain dengan tombol kembali.
  void _openTab(_Tab tab) => _goTab(
    tab,
    trail: [..._trail, _tab].takeWhile((past) => past != tab).toList(),
  );

  void _backTab() =>
      _goTab(_trail.last, trail: _trail.sublist(0, _trail.length - 1));

  void _filterHistory(TokoKind? kind) => setState(() => _historyFilter = kind);

  void _updateDashboard(VoidCallback update) => setState(update);

  @override
  Widget build(BuildContext context) {
    final screen = MediaQuery.of(context);
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (popped, _) {
        if (popped) return;
        final pages = _pages.navigator!;
        if (pages.canPop()) {
          pages.maybePop();
        } else {
          _trail.isEmpty ? _leave() : _backTab();
        }
      },
      child: AnnotatedRegion<SystemUiOverlayStyle>(
        value: SystemUiOverlayStyle.dark,
        child: Scaffold(
          body: StoqBackdrop(
            child: SafeArea(
              child: Column(
                children: [
                  Expanded(
                    // Halaman tetap membaca ukuran layar dan keyboard yang asli.
                    child: MediaQuery(
                      data: screen,
                      child: RepaintBoundary(
                        child: Navigator(
                          observers: [_pages],
                          onGenerateRoute: (_) => _SlideRoute(
                            null,
                            builder: (_) => ListenableBuilder(
                              listenable: _changes,
                              builder: (context, _) => _dashboard(context),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                  if (screen.viewInsets.bottom == 0)
                    _frame(
                      Padding(
                        padding: const EdgeInsets.only(bottom: 16),
                        child: ListenableBuilder(
                          listenable: _pages,
                          builder: (_, _) =>
                              _dashboardNav(_tabs, _pages.tab ?? _tab, _goTab),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  /// Isi dashboard untuk menu yang sedang dipilih.
  Widget _dashboard(BuildContext context) {
    final (role, title, subtitle) = switch (widget.role) {
      DemoRole.toko => (
        _info.storeRole,
        _info.storeGreeting,
        'Pantau stok, permintaan, dan pengiriman.',
      ),
      DemoRole.sales => (_info.salesRole, _info.salesGreeting, _info.date),
      DemoRole.supervisor => (
        'Supervisor',
        'Dashboard Operasional',
        '${_info.date} · ${_info.area}',
      ),
    };
    final home = _tab == _Tab.home;
    final toko = widget.role == DemoRole.toko;
    final sales = widget.role == DemoRole.sales;
    final read = _readFor(_tab);
    final ready = _workspace.loadedAt != null;
    final footer = !ready
        ? (_loading ? null : _action('Muat ulang', _refresh))
        : read != null
        ? _readAction(_tab)
        : home
        ? _footer()
        : toko
        ? _tokoTabAction()
        : sales && _tab == _Tab.tasks
        ? _action('Catat kunjungan toko', _openSalesVisit)
        : !sales
        ? _spvTabAction()
        : null;
    final inlineActions =
        MediaQuery.textScalerOf(context).scale(13) > 18 ||
        MediaQuery.sizeOf(context).height < 500;
    final top = MediaQuery.paddingOf(context).top == 0 ? 20.0 : 4.0;
    return AnimatedSwitcher(
      key: ValueKey(_jumps),
      duration: _slideMotion,
      transitionBuilder: (child, animation) => SlideTransition(
        position: _slideFrom(
          child.key == ValueKey(_tab) ? _side : -_side,
          animation,
        ),
        child: child,
      ),
      layoutBuilder: (current, previous) =>
          Stack(fit: StackFit.expand, children: [...previous, ?current]),
      child: KeyedSubtree(
        key: ValueKey(_tab),
        child: _frame(
          Column(
            children: [
              Expanded(
                child: SingleChildScrollView(
                  key: PageStorageKey(_tab),
                  padding: EdgeInsets.only(top: top, bottom: 12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          if (_trail.isNotEmpty) ...[
                            _backButton(switch (widget.role) {
                              DemoRole.toko => 'stoq-toko-back',
                              DemoRole.sales => 'stoq-sales-back',
                              DemoRole.supervisor => 'stoq-supervisor-back',
                            }, _backTab),
                            const SizedBox(width: 12),
                          ],
                          Expanded(child: Text('STOQ', style: _heading(18))),
                          Flexible(
                            child: Align(
                              alignment: Alignment.centerRight,
                              child: _roleChip(role),
                            ),
                          ),
                        ],
                      ),
                      _space,
                      Semantics(
                        header: true,
                        child: Text(
                          home
                              ? title
                              : toko
                              ? _tokoTabTitle
                              : sales
                              ? _salesTabTitle
                              : _spvTitle,
                          style: _heading(24),
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        home
                            ? subtitle
                            : toko
                            ? _tokoTabSubtitle
                            : sales
                            ? _salesTabSubtitle
                            : _spvSubtitle,
                        style: _body(14),
                      ),
                      _space,
                      if (!ready)
                        _loadCard()
                      else if (home)
                        ...switch (widget.role) {
                          DemoRole.toko => _toko(),
                          DemoRole.sales => _sales(),
                          DemoRole.supervisor => _supervisor(),
                        }
                      else if (read != null)
                        ..._handoffList(
                          toko: toko,
                          read: read,
                          content: toko
                              ? (disabled) => _tokoStock(disabled: disabled)
                              : (disabled) => _salesTasks(disabled: disabled),
                        )
                      else
                        ..._tabContent(),
                      _smallSpace,
                      _sourceNote(),
                      if (inlineActions && footer != null) ...[_space, footer],
                    ],
                  ),
                ),
              ),
              if (!inlineActions && footer != null) ...[
                SizedBox(width: double.infinity, child: footer),
                _space,
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _loadCard() => _HandoffStateCard(
    _loading ? 'Memuat data' : 'Data belum bisa dimuat',
    _loadError ?? 'Mengambil data terbaru dari server.',
    'stoq-archive',
    loading: _loading,
    failed: !_loading,
  );

  Widget _sourceNote() {
    if (_demo != null) return Text('Data demo', style: _body(12));
    final loadedAt = _workspace.loadedAt;
    if (loadedAt == null) return const SizedBox.shrink();
    final time = clock(toWib(loadedAt));
    return Row(
      children: [
        Expanded(
          child: Semantics(
            liveRegion: true,
            child: Text(
              _loadError == null
                  ? 'Diperbarui pukul $time'
                  : '$_loadError Data pukul $time masih ditampilkan.',
              style: _body(
                12,
                color: _loadError == null ? stoqMuted : _redStatus.$2,
              ),
            ),
          ),
        ),
        TextButton(
          onPressed: _loading ? null : _refresh,
          style: TextButton.styleFrom(minimumSize: const Size(48, 44)),
          child: Text(
            _loading ? 'Memuat…' : 'Segarkan',
            style: _body(12, color: stoqInk, bold: true),
          ),
        ),
      ],
    );
  }

  Widget _roleChip(String label) => Tooltip(
    message: _demo == null ? 'Keluar' : 'Ganti akun demo',
    child: TextButton(
      onPressed: _leave,
      style: TextButton.styleFrom(
        minimumSize: const Size(0, 44),
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        padding: const EdgeInsets.symmetric(vertical: 8),
      ),
      child: Container(
        decoration: BoxDecoration(
          color: const Color(0xB3FFFFFF),
          border: Border.all(color: Colors.white),
          borderRadius: BorderRadius.circular(12),
        ),
        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 4.5),
        child: Text(
          label,
          style: _body(12, color: const Color(0xFF1C4034), bold: true),
          textAlign: TextAlign.center,
        ),
      ),
    ),
  );

  List<Widget> _tabContent() => switch (_tab) {
    _Tab.request => _tokoRequests(),
    _Tab.boxes => _tokoStock(),
    _Tab.stock => _spvStock(),
    _Tab.tasks => _salesTasks(),
    _Tab.history when widget.role == DemoRole.toko => _tokoHistory(),
    _Tab.history => _salesHistory(),
    _Tab.team => _spvSales(),
    _Tab.ai => _spvRecap(),
    _Tab.home => [],
  };

  Widget? _footer() => switch (widget.role) {
    DemoRole.toko => LayoutBuilder(
      builder: (context, constraints) {
        final largeText = MediaQuery.textScalerOf(context).scale(13) > 18;
        final actions = [
          _action(
            'Minta barang',
            () => _openTokoForm(TokoKind.request),
            size: 13,
          ),
          _action(
            'Lapor stok',
            () => _openTokoForm(TokoKind.stock),
            size: 13,
            primary: false,
          ),
          _action(
            'Retur barang',
            () => _openTokoForm(TokoKind.retur),
            size: 13,
            primary: false,
          ),
        ];
        if (largeText || constraints.maxWidth < 255) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              actions[0],
              _smallSpace,
              actions[1],
              _smallSpace,
              actions[2],
            ],
          );
        }
        return Row(
          children: [
            Expanded(child: actions[0]),
            const SizedBox(width: 8),
            Expanded(child: actions[1]),
            const SizedBox(width: 8),
            Expanded(child: actions[2]),
          ],
        );
      },
    ),
    DemoRole.sales => _salesHomeAction(),
    DemoRole.supervisor => null,
  };
}

Widget _dashboardNav(List<_Tab> tabs, _Tab active, ValueChanged<_Tab> select) =>
    StoqSurface(
      dark: true,
      radius: 24,
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 7),
      child: Row(
        children: [
          for (final tab in tabs)
            Expanded(
              child: Semantics(
                selected: tab == active,
                button: true,
                child: InkWell(
                  borderRadius: BorderRadius.circular(13),
                  focusColor: const Color(0x6696EB14),
                  onTap: () => select(tab),
                  child: TweenAnimationBuilder(
                    tween: Tween(end: tab == active ? 1.0 : 0.0),
                    duration: _navMotion,
                    builder: (context, lit, _) => ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: 52),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Container(
                            width: 40,
                            height: 30,
                            decoration: BoxDecoration(
                              color: stoqLime.withValues(alpha: lit),
                              borderRadius: BorderRadius.circular(12),
                            ),
                            alignment: Alignment.center,
                            child: StoqIcon(
                              tab.icon,
                              color: Color.lerp(_navInk, stoqInk, lit)!,
                              size: 21,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            tab.label,
                            textAlign: TextAlign.center,
                            style: _body(
                              12,
                              color: Color.lerp(_navInk, Colors.white, lit)!,
                              bold: tab == active,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );

Widget _action(
  String label,
  VoidCallback? onPressed, {
  bool primary = true,
  double size = 15,
  FocusNode? focusNode,
  BorderSide? border,
  Color foreground = stoqInk,
}) => FilledButton(
  onPressed: onPressed,
  focusNode: focusNode,
  style: FilledButton.styleFrom(
    backgroundColor: primary ? stoqLime : const Color(0xCCFFFFFF),
    foregroundColor: foreground,
    side: border ?? (primary ? null : const BorderSide(color: Colors.white)),
    minimumSize: const Size(0, 48),
    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(15)),
    textStyle: _body(size, bold: true),
  ),
  child: Text(label, textAlign: TextAlign.center),
);

Widget _metrics(List<(String, String)> items, {double padding = 12}) =>
    IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (var i = 0; i < items.length; i++) ...[
            if (i != 0) const SizedBox(width: 12),
            Expanded(
              child: StoqSurface(
                padding: EdgeInsets.all(padding),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(items[i].$1, style: _heading(24, height: 1.2)),
                    const SizedBox(height: 4),
                    Text(items[i].$2, style: _body(14)),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.label);
  final String label;

  @override
  Widget build(BuildContext context) =>
      Semantics(header: true, child: Text(label, style: _heading(18)));
}

class _Tag extends StatelessWidget {
  const _Tag(this.label, this.colors);
  final String label;
  final (Color, Color) colors;

  @override
  Widget build(BuildContext context) => Container(
    decoration: BoxDecoration(
      color: colors.$1,
      borderRadius: BorderRadius.circular(10),
    ),
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
    child: Text(
      label,
      textAlign: TextAlign.center,
      style: _body(12, color: colors.$2, bold: true),
    ),
  );
}

class _InfoRow extends StatelessWidget {
  const _InfoRow(
    this.title,
    this.icon, {
    this.detail,
    this.trailing,
    this.arrow = 'stoq-chevron',
    this.compact = false,
    required this.onTap,
  });

  final String title;
  final String icon;
  final String? detail;
  final Widget? trailing;
  final String arrow;
  final bool compact;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => StoqSurface(
    radius: compact ? 14 : 18,
    onTap: onTap,
    padding: compact
        ? const EdgeInsets.all(8)
        : trailing != null
        ? const EdgeInsets.symmetric(horizontal: 14, vertical: 16)
        : const EdgeInsets.all(12),
    child: Row(
      children: [
        Container(
          alignment: Alignment.center,
          width: compact ? 32 : (trailing != null ? 40 : 44),
          height: compact ? 32 : (trailing != null ? 40 : 44),
          decoration: BoxDecoration(
            color: const Color(0xFFE0F0EA),
            borderRadius: BorderRadius.circular(compact ? 8 : 12),
          ),
          child: StoqIcon(icon, size: 20),
        ),
        SizedBox(width: compact ? 8 : 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: _body(
                  trailing != null ? 16 : 14,
                  color: stoqInk,
                  bold: true,
                ),
              ),
              if (detail case final text?) ...[
                const SizedBox(height: 2),
                Text(text, style: _body(14)),
              ],
            ],
          ),
        ),
        const SizedBox(width: 8),
        if (trailing case final badge?)
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 104),
            child: badge,
          )
        else
          StoqIcon(arrow, color: stoqMuted, size: compact ? 16 : 14),
      ],
    ),
  );
}
