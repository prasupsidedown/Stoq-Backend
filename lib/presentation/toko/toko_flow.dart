part of '../dashboard_screen.dart';

const _deliveries = [
  (
    'Pengiriman #0248',
    '16 unit tiba di toko',
    'Konfirmasi',
    'stoq-delivery',
    (Color(0xFFD9EBFF), Color(0xFF19487A)),
  ),
  (
    'Pengiriman #0241',
    '8 unit diterima',
    'Diterima',
    'stoq-archive',
    (Color(0xFFC9F1DD), Color(0xFF13533B)),
  ),
  (
    'Pengiriman #0236',
    '12 unit dalam perjalanan',
    'Dikirim',
    'stoq-archive',
    _amber,
  ),
];

TextStyle _heading(
  double size, {
  Color color = stoqInk,
  double height = 1.28,
}) => TextStyle(
  fontFamily: 'Montserrat',
  fontWeight: FontWeight.w700,
  fontSize: size,
  height: height,
  letterSpacing: 0,
  color: color,
);

TextStyle _body(double size, {Color color = stoqMuted, bool bold = false}) =>
    TextStyle(
      fontSize: size,
      height: 1.4,
      letterSpacing: 0,
      color: color,
      fontWeight: bold ? FontWeight.w600 : FontWeight.w400,
    );

const _tokoTabs = [_Tab.home, _Tab.request, _Tab.boxes, _Tab.history];
const _green = Color(0xFF13533B);
const _brown = Color(0xFF714306);

extension _TokoKindPresentation on TokoKind {
  (String, String, String, _Tab) get _screen => switch (this) {
    TokoKind.request => (
      'Permintaan Barang',
      'Ajukan stok ke distributor.',
      'Kirim permintaan',
      _Tab.request,
    ),
    TokoKind.stock => (
      'Konfirmasi Stok Sisa',
      'Laporkan jumlah aktual di rak dan gudang.',
      'Konfirmasi stok sisa',
      _Tab.boxes,
    ),
    TokoKind.receipt => (
      'Konfirmasi Penerimaan',
      'Cocokkan barang dengan kiriman dari sales.',
      'Konfirmasi penerimaan',
      _Tab.home,
    ),
    TokoKind.retur => (
      'Retur Barang',
      'Ajukan pengembalian ke distributor.',
      'Kirim retur',
      _Tab.history,
    ),
  };

  String get title => _screen.$1;
  String get subtitle => _screen.$2;
  String get action => _screen.$3;
  _Tab get tab => _screen.$4;
}

extension _TokoPages on _DashboardScreenState {
  Iterable<TokoOrder> get _tokoShipments =>
      _tokoData.orders.reversed.where((order) => order.shipmentId != null);

  bool get _hasSeedShipments => _demo?.hasSeedShipments ?? false;

  bool get _noShipments => !_hasSeedShipments && _tokoShipments.isEmpty;

  List<Widget> _toko() => [
    if (_tokoData.stock.isEmpty)
      const _HandoffStateCard(
        'Belum ada stok tercatat',
        'Stok Toko muncul setelah barang diterima.',
        'stoq-boxes',
      )
    else
      StoqSurface(
        dark: true,
        radius: 22,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 22),
        onTap: () => _select(_Tab.boxes),
        child: Row(
          children: [
            const CircleAvatar(
              radius: 24,
              backgroundColor: Color(0x22FFFFFF),
              child: StoqIcon(
                'stoq-archive',
                color: Color(0xFFC5F65B),
                size: 20,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Stok saat ini', style: _body(14, color: _navInk)),
                  const SizedBox(height: 4),
                  Text(
                    '${_tokoData.totalStock} unit',
                    style: _heading(26, color: Colors.white, height: 1.23),
                  ),
                ],
              ),
            ),
            const StoqIcon('stoq-chevron', color: _navInk, size: 12),
          ],
        ),
      ),
    _space,
    _metrics([
      ('${_tokoData.lowStock}', 'Hampir habis'),
      ('${_tokoData.activeRequests}', 'Permintaan aktif'),
    ], padding: 16),
    _space,
    Row(
      children: [
        const Expanded(child: _SectionTitle('Pengiriman')),
        Flexible(
          child: Align(
            alignment: Alignment.centerRight,
            child: TextButton(
              onPressed: _openTracking,
              style: TextButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 6),
              ),
              child: Text(
                'Lihat semua',
                textAlign: TextAlign.end,
                style: _body(14, color: stoqInk, bold: true),
              ),
            ),
          ),
        ),
      ],
    ),
    ..._shipmentRows(),
  ];

  List<Widget> _shipmentRows() => [
    if (_noShipments) _tokoEmptyShipments,
    for (final order
        in _demo == null ? _tokoShipments.take(5) : _tokoShipments) ...[
      _InfoRow(
        'Pengiriman ${order.shipmentId}',
        'stoq-boxes',
        detail: _linkedShipmentDetail(order),
        onTap: () => _openLinkedShipment(context, order),
      ),
      _smallSpace,
    ],
    if (_hasSeedShipments)
      for (final (index, (name, detail, status, icon, colors))
          in _deliveries.indexed)
        Padding(
          padding: EdgeInsets.only(bottom: name == _deliveries.last.$1 ? 0 : 8),
          child: _InfoRow(
            name,
            icon,
            detail: index == 0 && _tokoData.receipt != null
                ? _deliveryDescription(index)
                : detail,
            trailing: index == 0 && _tokoData.receipt != null
                ? _Tag(_tokoData.receipt!.status, const (
                    Color(0xFFC9F1DD),
                    Color(0xFF13533B),
                  ))
                : _Tag(status, colors),
            onTap: () => _openDelivery(context, index),
          ),
        ),
  ];

  String get _tokoTabTitle => switch (_tab) {
    _Tab.request => 'Daftar Permintaan',
    _Tab.boxes => 'Daftar Stok',
    _ => 'Riwayat Transaksi',
  };

  String get _tokoTabSubtitle => switch (_tab) {
    _Tab.request => 'Pantau status permintaan stok.',
    _Tab.boxes =>
      _tokoData.stock.isEmpty || _readFor(_Tab.boxes)?.hasCache == false
          ? 'Persediaan produk di toko.'
          : '${_tokoData.totalStock} unit tercatat di toko.',
    _ => 'Permintaan, penerimaan, dan retur toko.',
  };

  Widget? _tokoTabAction() => switch (_tab) {
    _Tab.request => _action(
      'Buat permintaan',
      () => _openTokoForm(TokoKind.request),
    ),
    _Tab.boxes when _tokoData.stock.isEmpty => _action(
      'Buka pengiriman',
      _openTracking,
    ),
    _Tab.history when _historyFilter != null && _filteredTokoHistory.isEmpty =>
      _action('Tampilkan semua transaksi', () => _filterHistory(null)),
    _Tab.history => _action('Lacak pengiriman', _openTracking, primary: false),
    _ => null,
  };

  List<Widget> _tokoRequests() => [
    if (_tokoData.requests.isEmpty)
      const _HandoffStateCard(
        'Belum ada permintaan',
        'Buat permintaan ketika toko memerlukan tambahan stok.',
        'stoq-request',
      ),
    for (final entry in _tokoData.requests)
      _TokoCard(
        entry.id,
        entry.summary,
        status: entry.status,
        pending: entry.pending,
        onTap: () => _openTokoEntry(context, entry, _Tab.request),
      ),
  ];

  List<Widget> _tokoStock({bool disabled = false}) => [
    if (_tokoData.stock.isEmpty) ...[
      const _HandoffStateCard(
        'Belum ada stok tercatat',
        'Stok akan muncul setelah kamu mencatat barang yang diterima dari Sales.',
        'stoq-boxes',
      ),
      _space,
      ..._handoffShortcuts(true),
    ],
    for (final MapEntry(key: product, value: count) in _tokoData.stock.entries)
      _TokoCard(
        product,
        '$count unit tercatat',
        status: _tokoData.isLow(product)
            ? (disabled ? 'Hampir habis' : 'Hampir habis · Konfirmasi stok')
            : 'Stok cukup',
        pending: _tokoData.isLow(product),
        onTap: disabled
            ? null
            : () => _openTokoForm(TokoKind.stock, initialProduct: product),
      ),
  ];

  Iterable<TokoEntry> get _filteredTokoHistory => _tokoData.history.where(
    (entry) => _historyFilter == null || entry.kind == _historyFilter,
  );

  List<Widget> _tokoHistory() {
    final entries = _filteredTokoHistory;
    return [
      LayoutBuilder(
        builder: (context, constraints) {
          final columns =
              constraints.maxWidth >= 330 &&
                  MediaQuery.textScalerOf(context).scale(12) <= 14
              ? 4
              : 2;
          final width = (constraints.maxWidth - (columns - 1) * 8) / columns;
          return Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final kind in <TokoKind?>[
                null,
                TokoKind.request,
                TokoKind.receipt,
                TokoKind.retur,
              ])
                SizedBox(
                  width: width,
                  child: Semantics(
                    selected: kind == _historyFilter,
                    child: _action(
                      kind?.label ?? 'Semua',
                      () => _filterHistory(kind),
                      primary: kind == _historyFilter,
                      size: 12,
                    ),
                  ),
                ),
            ],
          );
        },
      ),
      const SizedBox(height: 12),
      if (entries.isEmpty)
        _HandoffStateCard(
          'Belum ada ${_historyFilter?.label.toLowerCase() ?? 'transaksi'}',
          _historyFilter == null
              ? 'Aktivitas muncul setelah kamu mencatat transaksi pertama.'
              : _historyFilter == TokoKind.retur
              ? 'Tidak ada transaksi retur. Pilih Semua untuk melihat permintaan dan penerimaan.'
              : 'Pilih Semua untuk melihat transaksi lain.',
          'stoq-history',
        ),
      for (final entry in entries)
        _TokoCard(
          _historyFilter == null ? entry.title : entry.id,
          _historyFilter == null
              ? '${entry.summary} · ${entry.status}'
              : entry.summary,
          status: _historyFilter == null ? null : entry.status,
          pending: entry.pending,
          onTap: () => _openTokoEntry(context, entry, _Tab.history),
        ),
    ];
  }

  void _goTokoTab(_Tab tab, {bool clearFilter = false}) {
    final dashboard = ModalRoute.of(context);
    Navigator.of(
      context,
    ).popUntil((route) => route == dashboard || route.isFirst);
    if (clearFilter) _filterHistory(null);
    _select(tab);
  }

  void _openTracking() {
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (pageContext) {
          ModalRoute.isCurrentOf(pageContext);
          final TokoEntry? receipt = _tokoData.receipt;
          final latest = _tokoShipments.firstOrNull;
          return _FieldPage(
            info: _info,
            title: 'Lacak Pengiriman',
            subtitle: 'Pantau permintaan dan pengiriman barang.',
            active: _Tab.home,
            onTab: _goTokoTab,
            action: _hasSeedShipments
                ? _action(
                    receipt == null
                        ? 'Buka pengiriman #0248'
                        : 'Lihat penerimaan #0248',
                    () => _openDelivery(pageContext, 0),
                  )
                : latest == null
                ? _action(
                    'Buka daftar permintaan',
                    () => _goTokoTab(_Tab.request),
                  )
                : _action(
                    '${latest.receipt == null ? 'Buka pengiriman' : 'Lihat penerimaan'} ${latest.shipmentId}',
                    () => _openLinkedShipment(pageContext, latest),
                  ),
            children: [
              if (_noShipments) _tokoEmptyShipments,
              for (final order in _tokoShipments)
                _TokoCard(
                  'Pengiriman ${order.shipmentId}',
                  _linkedShipmentDetail(order),
                  onTap: () => _openLinkedShipment(pageContext, order),
                ),
              if (_hasSeedShipments)
                for (final (index, delivery) in _deliveries.indexed)
                  _TokoCard(
                    delivery.$1,
                    _deliveryDescription(index),
                    onTap: () => _openDelivery(pageContext, index),
                  ),
            ],
          );
        },
      ),
    );
  }

  static const _tokoEmptyShipments = _HandoffStateCard(
    'Belum ada pengiriman',
    'Pengiriman muncul setelah permintaan barang dijadwalkan.',
    'stoq-delivery',
  );

  String _linkedShipmentDetail(TokoOrder order) =>
      '${order.entry.id} · ${order.receipt?.summary ?? (order.handedOver == null ? order.product : '${order.handedOver} unit diserahkan')} · ${order.entry.status}';

  void _openLinkedShipment(BuildContext from, TokoOrder order) {
    if (order.receipt case final receipt?) {
      _openTokoEntry(from, receipt, _Tab.home);
    } else if (order.receivable) {
      _openTokoForm(TokoKind.receipt, from: from, order: order);
    } else {
      Navigator.of(from).push<void>(
        MaterialPageRoute(
          builder: (_) => _FieldPage(
            info: _info,
            title: 'Pengiriman ${order.shipmentId}',
            subtitle: _linkedShipmentDetail(order),
            active: _Tab.home,
            onTab: _goTokoTab,
            children: [
              _TokoCard(
                order.entry.status,
                order.entry.note.isNotEmpty && _demo == null
                    ? order.entry.note
                    : order.handedOver == 0
                    ? 'Sales tidak menyerahkan barang. Tidak ada stok yang perlu dicatat.'
                    : 'Konfirmasi tersedia setelah Sales mencatat barang yang diserahkan.',
              ),
            ],
          ),
        ),
      );
    }
  }

  String _deliveryDescription(int index) => switch (index) {
    0 =>
      _tokoData.receipt == null
          ? '16 unit · Tiba di toko'
          : '${_tokoData.receipt!.summary} · ${_tokoData.receipt!.status}',
    1 => '8 unit · Diterima',
    _ => '12 unit · Dalam perjalanan',
  };

  void _openDelivery(BuildContext from, int index) {
    if (index == 0) {
      final receipt = _tokoData.receipt;
      if (receipt == null) {
        _openTokoForm(TokoKind.receipt, from: from);
      } else {
        _openTokoEntry(from, receipt, _Tab.home);
      }
      return;
    }
    Navigator.of(from).push<void>(
      MaterialPageRoute(
        builder: (_) => _FieldPage(
          info: _info,
          title: _deliveries[index].$1,
          subtitle: _deliveryDescription(index),
          active: _Tab.home,
          onTab: _goTokoTab,
          action:
              index == 1 && (_tokoData.returnable[(coffee, '#0241')] ?? 0) > 0
              ? _action(
                  'Retur barang',
                  () => _openTokoForm(TokoKind.retur, initialShipment: '#0241'),
                )
              : null,
          children: [
            _TokoCard(
              index == 1 ? 'Diterima' : 'Dalam perjalanan',
              index == 1
                  ? '$coffee · 8 unit tercatat di toko.'
                  : 'Konfirmasi tersedia setelah barang tiba di toko.',
            ),
          ],
        ),
      ),
    );
  }

  void _openTokoEntry(BuildContext from, TokoEntry entry, _Tab active) =>
      Navigator.of(from).push<void>(
        MaterialPageRoute(
          builder: (_) => _FieldPage(
            info: _info,
            title: entry.title,
            subtitle: entry.summary,
            active: active,
            onTab: _goTokoTab,
            children: [
              _TokoCard(
                entry.status,
                entry.note.isEmpty ? entry.summary : entry.note,
                pending: entry.pending,
              ),
            ],
          ),
        ),
      );

  void _openTokoForm(
    TokoKind kind, {
    BuildContext? from,
    String? initialProduct,
    String? initialShipment,
    TokoOrder? order,
  }) {
    Navigator.of(from ?? context).push<void>(
      MaterialPageRoute(
        builder: (pageContext) => _TokoForm(
          info: _info,
          kind: kind,
          data: _tokoData,
          initialProduct: initialProduct,
          initialShipment: initialShipment,
          order: order,
          onTab: _goTokoTab,
          onSave: (input, counts) async {
            final (saved, entry) = await _perform(
              () => _operations.saveToko(
                kind,
                input,
                order: order,
                counts: counts,
              ),
            );
            if (!saved || !mounted || !pageContext.mounted) return saved;
            if (entry == null) {
              Navigator.of(pageContext).pop();
            } else {
              Navigator.of(pageContext).pushReplacement<void, void>(
                MaterialPageRoute(builder: (_) => _tokoResult(entry)),
              );
            }
            return true;
          },
        ),
      ),
    );
  }

  Widget _tokoResult(TokoEntry entry) {
    final demo = _demo != null;
    final (title, status, description) = switch (entry.kind) {
      TokoKind.request => (
        'Permintaan Terkirim',
        entry.status,
        'Permintaan ${entry.id} tercatat${demo ? ' di demo' : ''}. Pantau statusnya di Daftar Permintaan.',
      ),
      TokoKind.stock => (
        demo ? 'Stok Diperbarui' : 'Laporan Stok Terkirim',
        entry.status,
        demo
            ? '${entry.summary} tercatat di stok demo. ${entry.note}'
            : '${entry.note}\nStok tercatat berubah setelah Supervisor memvalidasi laporan.',
      ),
      TokoKind.receipt => (
        'Penerimaan Tercatat',
        '${entry.summary}${entry.pending ? ' · Ada selisih' : ''}',
        entry.note,
      ),
      TokoKind.retur => (
        'Retur Terkirim',
        'Retur sedang ditinjau',
        'Pengajuan ${entry.summary} tercatat${demo ? ' di demo' : ''}. ${entry.note}',
      ),
    };
    return _FieldPage(
      info: _info,
      title: title,
      subtitle: entry.kind == TokoKind.receipt
          ? 'Pengiriman ${entry.id}'
          : entry.summary,
      active: _Tab.history,
      onTab: _goTokoTab,
      back: false,
      action: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _action(
            'Lihat riwayat',
            () => _goTokoTab(_Tab.history, clearFilter: true),
          ),
          _smallSpace,
          _action(
            'Kembali ke beranda',
            () => _goTokoTab(_Tab.home),
            primary: false,
          ),
        ],
      ),
      children: [
        StoqSurface(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 56,
                height: 56,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: entry.pending ? _amber.$1 : const Color(0xFFCFF3DD),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: StoqIcon(
                  entry.pending ? 'stoq-toko-clock' : 'stoq-toko-check',
                  color: entry.pending ? _brown : _green,
                  size: 22,
                ),
              ),
              const SizedBox(height: 12),
              Text(status, style: _heading(18)),
              _smallSpace,
              Text(description, style: _body(14)),
            ],
          ),
        ),
      ],
    );
  }
}

class _TokoForm extends StatefulWidget {
  const _TokoForm({
    required this.info,
    required this.kind,
    required this.data,
    required this.onTab,
    required this.onSave,
    this.initialProduct,
    this.initialShipment,
    this.order,
  });
  final WorkspaceInfo info;
  final TokoKind kind;
  final TokoView data;
  final String? initialProduct, initialShipment;
  final TokoOrder? order;
  final ValueChanged<_Tab> onTab;

  /// Menjawab false bila gagal, supaya isian bisa dikirim ulang.
  final Future<bool> Function(TokoInput input, List<int> counts) onSave;

  @override
  State<_TokoForm> createState() => _TokoFormState();
}

class _TokoFormState extends State<_TokoForm> {
  static const _reasons = ['Kemasan rusak', 'Kedaluwarsa', 'Lainnya'];
  final _form = GlobalKey<FormState>();
  final _submitFocus = FocusNode();
  final _note = TextEditingController();

  // Satu kolom jumlah per produk kiriman; slot terakhir untuk catatan.
  late final List<TextEditingController> _amounts;
  late final _focus = List.generate(_amounts.length + 1, (_) => FocusNode());
  late final _fields = List.generate(
    _amounts.length + 1,
    (_) => GlobalKey<FormFieldState<String>>(),
  );
  late final List<ReturnItem> _items;
  late ReturnItem _item;
  String _reason = _reasons.first;
  bool _saving = false;

  TokoKind get _kind => widget.kind;
  int get _limit => widget.data.returnable[_item] ?? 0;
  Map<String, int> get _sent =>
      widget.order == null ? widget.data.manifest : widget.order!.sent;

  @override
  void initState() {
    super.initState();
    final data = widget.data;
    _items = _kind == TokoKind.retur
        ? [
            for (final entry in data.returnable.entries)
              if (entry.value > 0) entry.key,
          ]
        : [
            for (final product
                in _kind == TokoKind.request ? data.catalog : data.stock.keys)
              (product, ''),
          ];
    _item = (widget.initialProduct ?? coffee, widget.initialShipment ?? '');
    if (!_items.contains(_item) && _items.isNotEmpty) _item = _items.first;
    _amounts = [
      for (final text in switch (_kind) {
        TokoKind.request => ['24'],
        TokoKind.stock => [''],
        TokoKind.receipt => _sent.values.map((units) => '$units'),
        TokoKind.retur => [_limit == 1 ? '1' : '2'],
      })
        TextEditingController(text: text),
    ];
  }

  @override
  void dispose() {
    for (final node in _focus) {
      node.dispose();
    }
    _submitFocus.dispose();
    for (final amount in _amounts) {
      amount.dispose();
    }
    _note.dispose();
    super.dispose();
  }

  int? _number(String? text) =>
      text != null && RegExp(r'^[0-9]{1,9}$').hasMatch(text.trim())
      ? int.tryParse(text.trim())
      : null;

  String? _difference() {
    final differences = <String>[];
    for (final (index, sent) in _sent.entries.indexed) {
      final count = _number(_amounts[index].text);
      if (count == null || count > sent.value) return null;
      if (count != sent.value) {
        differences.add('${sent.value - count} unit ${sent.key}');
      }
    }
    return differences.isEmpty ? null : differences.join(' dan ');
  }

  Future<void> _submit() async {
    if (_saving) return;
    final errors = _form.currentState!.validateGranularly();
    if (errors.isNotEmpty) {
      final first = errors.first;
      final slot = _fields.indexWhere((key) => key.currentState == first);
      if (slot >= 0) _focus[slot].requestFocus();
      await Scrollable.ensureVisible(
        first.context,
        alignment: .5,
        duration: const Duration(milliseconds: 180),
      );
      return;
    }
    final note = _note.text.trim();
    final counts = [for (final amount in _amounts) _number(amount.text)!];
    final input = (
      item: _item,
      amount: counts.first,
      second: counts.length > 1 ? counts[1] : 0,
      note: switch (_kind) {
        TokoKind.retur => _reason == 'Lainnya' ? note : _reason,
        TokoKind.receipt when _difference() == null => '',
        _ => note,
      },
    );
    FocusScope.of(context).unfocus();
    setState(() => _saving = true);
    if (_kind == TokoKind.receipt || _kind == TokoKind.retur) {
      final receipt = _kind == TokoKind.receipt;
      final confirmed = await showModalBottomSheet<bool>(
        context: context,
        isScrollControlled: true,
        useSafeArea: true,
        showDragHandle: true,
        backgroundColor: const Color(0xFFF9FFFC),
        barrierColor: const Color(0x70102920),
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        ),
        builder: (sheet) => SafeArea(
          top: false,
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  receipt ? 'Catat penerimaan?' : 'Kirim pengajuan retur?',
                  style: _heading(18),
                ),
                _smallSpace,
                Text(
                  receipt
                      ? '${counts.fold(0, (sum, count) => sum + count)} unit akan ditambahkan ke stok ${widget.info.demo ? 'demo' : 'toko'}. ${_difference() == null ? '' : 'Penerimaan dicatat dengan selisih.'}'
                      : '${input.amount} unit ${input.item.$1} akan tercatat sebagai pengajuan${widget.info.demo ? ' demo' : ''}. Stok tidak berubah.',
                  style: _body(14),
                ),
                _space,
                LayoutBuilder(
                  builder: (context, constraints) {
                    final cancel = _action(
                      'Batal',
                      () => Navigator.pop(sheet, false),
                      primary: false,
                      border: const BorderSide(color: Color(0xFF68847A)),
                    );
                    final confirm = _action(
                      receipt ? 'Catat penerimaan' : 'Kirim retur',
                      () => Navigator.pop(sheet, true),
                    );
                    if (constraints.maxWidth < 300 ||
                        MediaQuery.textScalerOf(context).scale(15) > 22) {
                      return Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [cancel, _smallSpace, confirm],
                      );
                    }
                    return Row(
                      children: [
                        Expanded(child: cancel),
                        const SizedBox(width: 12),
                        Expanded(flex: 2, child: confirm),
                      ],
                    );
                  },
                ),
              ],
            ),
          ),
        ),
      );
      if (!mounted) return;
      if (confirmed != true) {
        setState(() => _saving = false);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) _submitFocus.requestFocus();
        });
        return;
      }
    }
    final saved = await widget.onSave(input, counts);
    if (!saved && mounted) setState(() => _saving = false);
  }

  @override
  Widget build(BuildContext context) {
    final canEdit = _items.isNotEmpty || _kind == TokoKind.receipt;
    final (product, _) = _item;
    return _FieldPage(
      info: widget.info,
      title: _kind.title,
      subtitle: _kind.subtitle,
      active: _kind.tab,
      onTab: widget.onTab,
      action: canEdit
          ? _action(
              _saving && !widget.info.demo ? 'Mengirim…' : _kind.action,
              _saving ? null : _submit,
              focusNode: _submitFocus,
            )
          : null,
      children: [
        if (_kind == TokoKind.stock)
          _TokoCard(
            'Total stok tercatat',
            '${widget.data.totalStock} unit',
            dark: true,
          ),
        if (_kind == TokoKind.receipt)
          _TokoCard(
            'Pengiriman ${widget.order?.shipmentId ?? '#0248'}',
            '${_sent.length} produk · Dikirim ${_sent.values.fold(0, (sum, units) => sum + units)} unit',
            dark: true,
          ),
        if (!canEdit)
          const _TokoCard(
            'Belum ada produk',
            'Barang bisa dipilih setelah penerimaan dicatat.',
          ),
        if (canEdit)
          StoqSurface(
            padding: const EdgeInsets.all(16),
            child: Form(
              key: _form,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_kind == TokoKind.request || _kind == TokoKind.retur) ...[
                    _fieldLabel(
                      'Produk',
                      DropdownButtonFormField<ReturnItem>(
                        initialValue: _item,
                        isExpanded: true,
                        decoration: _fieldDecoration('Produk'),
                        items: [
                          for (final option in _items)
                            DropdownMenuItem(
                              value: option,
                              child: Text(
                                option.$2.isEmpty
                                    ? option.$1
                                    : '${option.$1} · Pengiriman ${option.$2}',
                                style: _body(14, color: stoqInk),
                              ),
                            ),
                        ],
                        onChanged: (value) {
                          if (value != null) setState(() => _item = value);
                        },
                      ),
                    ),
                    _space,
                  ],
                  if (_kind == TokoKind.stock) ...[
                    _fieldLabel(
                      product,
                      Container(
                        decoration: BoxDecoration(
                          color: const Color(0xFFE4F1ED),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        padding: const EdgeInsets.all(12),
                        child: Text(
                          'Stok tercatat ${widget.data.stock[product]} unit',
                          style: _body(14, color: stoqInk),
                        ),
                      ),
                    ),
                    _space,
                  ],
                  if (_kind == TokoKind.receipt)
                    for (final (index, sent) in _sent.entries.indexed) ...[
                      if (index > 0) _space,
                      _quantity(
                        '${sent.key} · dikirim ${sent.value} unit',
                        index,
                        maximum: sent.value,
                      ),
                    ]
                  else
                    _quantity(
                      switch (_kind) {
                        TokoKind.request => 'Jumlah yang diminta',
                        TokoKind.stock => 'Jumlah aktual',
                        _ => 'Jumlah retur',
                      },
                      0,
                      minimum: _kind == TokoKind.stock ? 0 : 1,
                      maximum: _kind == TokoKind.retur ? _limit : null,
                    ),
                  if (_kind == TokoKind.receipt) ...[
                    _space,
                    _notes(
                      'Alasan selisih (wajib jika berbeda)',
                      'Tidak ada selisih',
                      (_) {
                        final difference = _difference();
                        return difference != null && _note.text.trim().isEmpty
                            ? 'Isi alasan untuk selisih $difference.'
                            : null;
                      },
                    ),
                  ],
                  if (_kind == TokoKind.request) ...[
                    _space,
                    _notes('Catatan opsional', 'Tulis kebutuhan toko'),
                  ],
                  if (_kind == TokoKind.retur) ...[
                    _space,
                    _fieldLabel(
                      'Alasan retur',
                      DropdownButtonFormField<String>(
                        initialValue: _reason,
                        isExpanded: true,
                        decoration: _fieldDecoration('Alasan retur'),
                        items: [
                          for (final reason in _reasons)
                            DropdownMenuItem(
                              value: reason,
                              child: Text(
                                reason,
                                style: _body(14, color: stoqInk),
                              ),
                            ),
                        ],
                        onChanged: (value) {
                          if (value != null) setState(() => _reason = value);
                        },
                      ),
                    ),
                    if (_reason == 'Lainnya') ...[
                      _space,
                      _notes(
                        'Alasan lain',
                        'Jelaskan alasan retur',
                        (value) => (value ?? '').trim().isEmpty
                            ? 'Isi alasan retur.'
                            : null,
                      ),
                    ],
                  ],
                ],
              ),
            ),
          ),
      ],
    );
  }

  Widget _quantity(String label, int slot, {int minimum = 0, int? maximum}) =>
      _fieldLabel(
        label,
        TextFormField(
          key: _fields[slot],
          controller: _amounts[slot],
          focusNode: _focus[slot],
          keyboardType: TextInputType.number,
          style: _body(14, color: stoqInk),
          decoration: _fieldDecoration(
            label,
            hint: '0',
          ).copyWith(suffixText: 'unit'),
          validator: (value) {
            final amount = _number(value);
            if (amount == null || amount < minimum) {
              return minimum == 0
                  ? 'Isi jumlah bulat, minimal 0 unit.'
                  : 'Isi jumlah minimal 1 unit.';
            }
            if (maximum != null && amount > maximum) {
              return _item.$2.isEmpty && _kind == TokoKind.retur
                  ? 'Maksimal $maximum unit.'
                  : 'Maksimal $maximum unit dari kiriman ini.';
            }
            return null;
          },
        ),
      );

  Widget _notes(
    String label,
    String hint, [
    FormFieldValidator<String>? validator,
  ]) => _fieldLabel(
    label,
    TextFormField(
      key: _fields.last,
      controller: _note,
      focusNode: _focus.last,
      minLines: 1,
      maxLines: 4,
      maxLength: 240,
      decoration: _fieldDecoration(label, hint: hint).copyWith(counterText: ''),
      style: _body(14, color: stoqInk),
      validator: validator,
    ),
  );

  Widget _fieldLabel(String label, Widget field) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      ExcludeSemantics(
        child: Text(label, style: _body(14, color: stoqInk, bold: true)),
      ),
      const SizedBox(height: 6),
      field,
    ],
  );

  InputDecoration _fieldDecoration(String label, {String? hint}) {
    OutlineInputBorder border(Color color, [double width = 1]) =>
        OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: color, width: width),
          gapPadding: 0,
        );
    return InputDecoration(
      labelText: label,
      floatingLabelBehavior: FloatingLabelBehavior.always,
      labelStyle: const TextStyle(color: Colors.transparent, fontSize: 1),
      floatingLabelStyle: const TextStyle(
        color: Colors.transparent,
        fontSize: 1,
      ),
      hintText: hint,
      hintStyle: _body(14),
      errorMaxLines: 5,
      filled: true,
      fillColor: const Color(0xFFE4F1ED),
      constraints: const BoxConstraints(minHeight: 48),
      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
      enabledBorder: border(const Color(0xFF68847A)),
      focusedBorder: border(_green, 2),
      errorBorder: border(const Color(0xFF852421)),
      focusedErrorBorder: border(const Color(0xFF852421), 2),
    );
  }
}
