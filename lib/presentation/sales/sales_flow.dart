part of '../dashboard_screen.dart';

const _salesTabs = [_Tab.home, _Tab.tasks, _Tab.boxes, _Tab.history];
const _mint = (Color(0xFFC9EFDD), Color(0xFF13533B));
const _mutedMint = (Color(0xFFDDEEE7), Color(0xFF26473C));

extension _SalesJobPresentation on SalesJob {
  String get open => switch (title) {
    'Realokasi Stok' => 'Buka realokasi stok',
    _ => deliveryJob ? 'Buka pengiriman' : 'Buka pengambilan retur',
  };
  String get confirm =>
      deliveryJob ? 'Konfirmasi penyerahan' : 'Konfirmasi pengambilan';
  String get formTitle =>
      deliveryJob ? 'Konfirmasi Pengiriman' : 'Konfirmasi Retur';
  String get save => deliveryJob ? 'Simpan pengiriman' : 'Simpan retur';
}

_FieldPage _salesPage({
  required WorkspaceInfo info,
  required String title,
  required String subtitle,
  required _Tab active,
  required ValueChanged<_Tab> onTab,
  Widget? action,
  bool back = true,
  required List<Widget> children,
}) => _FieldPage(
  info: info,
  title: title,
  subtitle: subtitle,
  active: active,
  onTab: onTab,
  tabs: _salesTabs,
  roleLabel: info.salesRole,
  backIcon: 'stoq-sales-back',
  back: back,
  action: action,
  children: children,
);

extension _SalesPages on _DashboardScreenState {
  List<Widget> _sales() => [
    StoqSurface(
      dark: true,
      radius: 22,
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Tugas selesai hari ini',
            style: _body(14, color: Colors.white, bold: true),
          ),
          _smallSpace,
          Row(
            children: [
              Expanded(
                child: Text(
                  '${_salesData.completedCount} / ${_salesData.taskCount}',
                  style: _heading(32, color: Colors.white, height: 1.2),
                ),
              ),
              Flexible(
                child: Align(
                  alignment: Alignment.centerRight,
                  child: Text(
                    '${_salesData.taskCount - _salesData.completedCount} tugas tersisa',
                    textAlign: TextAlign.end,
                    style: _body(14, color: stoqLime, bold: true),
                  ),
                ),
              ),
            ],
          ),
          _smallSpace,
          LinearProgressIndicator(
            value: _salesData.taskCount == 0
                ? 0
                : _salesData.completedCount / _salesData.taskCount,
            minHeight: 8,
            color: stoqLime,
            backgroundColor: const Color(0xFF43594F),
            trackGap: 0,
            stopIndicatorRadius: 0,
            borderRadius: const BorderRadius.all(Radius.circular(4)),
            semanticsLabel:
                'Tugas selesai, ${_salesData.completedCount} dari ${_salesData.taskCount}',
          ),
        ],
      ),
    ),
    _space,
    const _SectionTitle('Tugas berikutnya'),
    _smallSpace,
    if (_salesData.next case final job?)
      _salesTaskCard(job, compact: true)
    else
      _salesData.completedCount == 0
          ? const _TokoCard(
              'Belum ada tugas',
              'Tugas muncul setelah Supervisor menyetujui rencana distribusi.',
            )
          : const _TokoCard(
              'Tugas rute ini selesai',
              'Buka riwayat untuk melihat penyerahan dan pengambilan yang telah dicatat.',
            ),
    _space,
    const _SectionTitle('Akses cepat'),
    _smallSpace,
    _InfoRow(
      'Catat kunjungan toko',
      'stoq-pin',
      compact: true,
      arrow: 'stoq-next',
      onTap: _openSalesVisit,
    ),
    _smallSpace,
    _InfoRow(
      'Lihat semua penugasan',
      'stoq-clipboard',
      compact: true,
      arrow: 'stoq-next',
      onTap: () => _select(_Tab.tasks),
    ),
  ];

  String get _salesTabTitle =>
      _tab == _Tab.tasks ? 'Penugasan AI Agent' : 'Riwayat Aktivitas';
  String get _salesTabSubtitle {
    if (_tab != _Tab.tasks) return 'Lihat aktivitas lapangan yang tercatat.';
    final pending = _readFor(_Tab.tasks)?.hasCache == false
        ? 0
        : _salesData.openCount;
    return pending == 0
        ? 'Tugas hari ini · ${_info.route}'
        : '$pending tugas untuk ${_info.route}, disetujui supervisor.';
  }

  void _goSalesTab(_Tab tab) {
    final dashboard = ModalRoute.of(context);
    Navigator.of(
      context,
    ).popUntil((route) => route == dashboard || route.isFirst);
    if (tab == _Tab.boxes) {
      _openSalesStock();
    } else {
      _select(tab);
    }
  }

  void _openSalesStock([SupervisorReport? revision]) =>
      Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (page) => _SalesStockReport(
            info: _info,
            locations: _salesData.stockLocations,
            stockAt: _operations.stockAt,
            takeFault: () => _demo?.takeReportFault() ?? DemoScenario.normal,
            simulateSave: _demo?.simulateReportSave ?? false,
            stock: _salesData.stock,
            revision: revision,
            revisions: _spv.reports
                .where((report) => report.status == ReportStatus.returned)
                .toList(),
            onRevise: _openSalesStock,
            onTab: _goSalesTab,
            onSave: (location, product, units, note, photos) async {
              final pending = _operations.submitStock(
                location,
                product,
                units,
                note,
                photos,
                revision: revision,
              );
              final entry = pending is Future<SalesActivity?>
                  ? await pending
                  : pending;
              if (mounted) _updateDashboard(() {});
              return entry;
            },
            onSaved: (entry) => Navigator.of(page).pushReplacement<void, void>(
              MaterialPageRoute(builder: (_) => _salesResult(entry)),
            ),
          ),
        ),
      );

  Future<bool> _saveSales(
    BuildContext from,
    FutureOr<SalesActivity?> Function() save,
  ) async {
    final (saved, result) = await _perform(save);
    if (!saved || !mounted || !from.mounted) return saved;
    if (result == null) {
      Navigator.of(from).pop();
    } else {
      Navigator.of(from).pushReplacement<void, void>(
        MaterialPageRoute(builder: (_) => _salesResult(result)),
      );
    }
    return true;
  }

  Widget _salesHomeAction() {
    final next = _salesData.next;
    return next == null
        ? _action('Lihat riwayat', () => _select(_Tab.history))
        : _action(next.open, () => _openSalesJob(next));
  }

  void _openSalesVisit() => Navigator.of(context).push<void>(
    MaterialPageRoute(
      builder: (page) => _SalesVisit(
        info: _info,
        stores: _salesData.visitStores,
        onTab: _goSalesTab,
        onSave: (store, result, time, note, at) => _saveSales(
          page,
          () => _operations.recordVisit(store, result, time, note, at: at),
        ),
      ),
    ),
  );

  List<Widget> _salesTasks({bool disabled = false}) => [
    if (_salesData.jobs.isEmpty) ...[
      const _HandoffStateCard(
        'Belum ada tugas hari ini',
        'Tugas akan muncul setelah Supervisor menyetujui rencana distribusi.',
        'stoq-clipboard',
      ),
      _space,
      ..._handoffShortcuts(false),
    ],
    for (final job in _salesData.jobs) ...[
      _salesTaskCard(job, disabled: disabled),
      _space,
    ],
  ];

  Widget _salesTaskCard(
    SalesJob job, {
    bool compact = false,
    bool disabled = false,
  }) {
    final done = _salesData.resultOf(job);
    return _SalesPanel(
      children: [
        _salesPair(job.title, _Tag(job.time, _mutedMint), strong: true),
        const SizedBox(height: 12),
        Text(job.store, style: _body(18, color: stoqInk, bold: true)),
        const SizedBox(height: 4),
        if (compact)
          Text(
            '${job.units} unit · ${job.items.length} produk · ${job.address}',
            style: _body(14),
          )
        else ...[
          Text(job.address, style: _body(14)),
          if (job.planId case final id?) ...[
            const SizedBox(height: 4),
            Text(
              'Terbit dari $id',
              style: _body(13, color: _green, bold: true),
            ),
          ],
          if (job.order case final order?)
            Text(
              'Asal transaksi ${order.entry.id}${order.shipmentId == null ? '' : ' · Kiriman ${order.shipmentId}'}',
              style: _body(13),
            ),
          const SizedBox(height: 12),
          _salesPair(
            job.deliveryJob ? 'Muatan' : 'Target pengambilan',
            Text(
              '${job.units} unit · ${job.items.length} produk',
              textAlign: TextAlign.end,
              style: _body(14, color: stoqInk, bold: true),
            ),
          ),
          const SizedBox(height: 12),
          _action(
            done == null
                ? job.open
                : 'Lihat bukti ${job.deliveryJob ? 'penyerahan' : 'pengambilan'}',
            disabled ? null : () => _openSalesJob(job),
            primary: false,
          ),
        ],
      ],
    );
  }

  void _openSalesJob(SalesJob job) {
    if (_salesData.resultOf(job) case final entry?) {
      _openSalesActivity(entry, _Tab.tasks);
      return;
    }
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (pageContext) {
          ModalRoute.isCurrentOf(pageContext);
          final current = _salesData.latest(job);
          final done = _salesData.resultOf(job);
          final delivery = job.deliveryJob;
          return _salesPage(
            info: _info,
            title: job.title,
            subtitle: delivery
                ? 'Periksa muatan, lalu laporkan barang yang diserahkan.'
                : 'Periksa barang yang dijadwalkan untuk diambil.',
            active: _Tab.tasks,
            onTab: _goSalesTab,
            action: done == null
                ? current.canStart
                      ? _action(
                          'Mulai antar',
                          () => _startJob(pageContext, current),
                        )
                      : _action(
                          job.confirm,
                          () => _salesConfirmJob(pageContext, job),
                        )
                : _action(
                    'Lihat bukti',
                    () => _openSalesActivity(done, _Tab.tasks),
                  ),
            children: [
              _SalesPanel(
                children: [
                  _salesPair(
                    job.id,
                    _Tag(
                      done?.status ?? current.progress,
                      done?.unsuccessful ?? false ? _amber : _mint,
                    ),
                    strong: true,
                  ),
                  const SizedBox(height: 12),
                  Text(job.store, style: _body(18, color: stoqInk, bold: true)),
                  const SizedBox(height: 4),
                  Text(job.address, style: _body(14)),
                  if (job.origin case final origin?) ...[
                    _smallSpace,
                    Text('Asal: $origin', style: _body(14)),
                  ],
                  const SizedBox(height: 12),
                  _salesPair(
                    'Jadwal',
                    Text(
                      job.date == null
                          ? '22 Des · ${job.time}'
                          : job.time.contains(job.date!)
                          ? job.time
                          : '${job.date} · ${job.time}',
                      textAlign: TextAlign.end,
                      style: _body(14, color: stoqInk, bold: true),
                    ),
                  ),
                ],
              ),
              _space,
              _SectionTitle(
                delivery ? 'Barang yang dikirim' : 'Barang yang diambil',
              ),
              _smallSpace,
              _SalesPanel(
                children: [
                  for (final MapEntry(key: product, value: qty)
                      in job.items.entries) ...[
                    _salesPair(
                      product,
                      Text(
                        '$qty unit',
                        style: _body(14, color: stoqInk, bold: true),
                      ),
                    ),
                    _smallSpace,
                  ],
                  DecoratedBox(
                    decoration: BoxDecoration(
                      color: const Color(0xFFE5F2EE),
                      borderRadius: BorderRadius.circular(9),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.all(10),
                      child: _salesPair(
                        delivery ? 'Total muatan' : 'Alasan retur',
                        Text(
                          delivery
                              ? '${job.units} unit'
                              : job.returnReason ?? 'Tidak dicatat',
                          textAlign: TextAlign.end,
                          style: _body(14, color: stoqInk, bold: true),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ],
          );
        },
      ),
    );
  }

  /// Stok pindah ke bawaan sales sebelum penyerahan bisa dicatat.
  Future<void> _startJob(BuildContext page, SalesJob job) async {
    final ok = await _salesConfirmation(
      page,
      title: 'Mulai antar barang?',
      detail:
          '${job.units} unit dari ${job.origin} akan tercatat sebagai stok yang kamu bawa.',
      label: 'Mulai antar',
    );
    if (ok != true || !mounted) return;
    final (started, _) = await _perform(() => _operations.startJob(job));
    if (started && mounted && page.mounted) _salesConfirmJob(page, job);
  }

  void _salesConfirmJob(BuildContext from, SalesJob job) {
    Navigator.of(from).push<void>(
      MaterialPageRoute(
        builder: (page) => _SalesJobForm(
          info: _info,
          job: job,
          onTab: _goSalesTab,
          onSave: (counts, note) async {
            if (_salesData.resultOf(job) != null) return true;
            return _saveSales(
              page,
              () => _operations.recordJob(job, counts, note),
            );
          },
        ),
      ),
    );
  }

  List<Widget> _salesHistory() => [
    if (_salesData.recent.isEmpty)
      _TokoCard(
        _demo == null ? 'Belum ada aktivitas' : 'Belum ada aktivitas sesi ini',
        _demo == null
            ? 'Tugas, kunjungan, dan laporan stok yang kamu catat muncul di sini.'
            : 'Aktivitas yang dicatat di demo muncul di sini.',
      ),
    for (final (day, activities) in _salesData.history)
      if (activities.isNotEmpty) ...[
        _SectionTitle(day),
        _smallSpace,
        for (final activity in activities) ...[
          _salesActivityRow(activity),
          _smallSpace,
        ],
        _smallSpace,
      ],
  ];

  Widget _salesActivityRow(SalesActivity entry) => StoqSurface(
    onTap: () => _openSalesActivity(entry, _Tab.history),
    padding: const EdgeInsets.all(12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _salesPair(
          entry.subject,
          _Tag(entry.status, entry.unsuccessful ? _amber : _mint),
          strong: true,
        ),
        const SizedBox(height: 4),
        Text('${entry.kind} · ${entry.summary}', style: _body(14)),
      ],
    ),
  );

  void _openSalesActivity(SalesActivity entry, _Tab tab) =>
      Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (_) => _salesPage(
            info: _info,
            title: entry.resultTitle,
            subtitle: entry.reference,
            active: tab,
            onTab: _goSalesTab,
            children: [
              _TokoCard(entry.status, '${entry.summary}\n${entry.detail}'),
              if (entry.photos.isNotEmpty) ...[
                const _SectionTitle('Lampiran foto'),
                _smallSpace,
                _SalesPanel(children: [_SalesAttachments(entry.photos)]),
              ],
            ],
          ),
        ),
      );

  Widget _salesResult(SalesActivity entry) => _salesPage(
    info: _info,
    title: entry.resultTitle,
    subtitle: entry.reference,
    active: _Tab.history,
    onTab: _goSalesTab,
    back: false,
    action: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _action('Lihat riwayat', () => _goSalesTab(_Tab.history)),
        _smallSpace,
        _action(
          'Kembali ke beranda',
          () => _goSalesTab(_Tab.home),
          primary: false,
        ),
      ],
    ),
    children: [
      _SalesPanel(
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: Container(
              width: 56,
              height: 56,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: _mint.$1,
                borderRadius: BorderRadius.circular(12),
              ),
              child: StoqIcon('stoq-sales-check', size: 22, color: _mint.$2),
            ),
          ),
          const SizedBox(height: 12),
          Text(entry.summary, style: _heading(18)),
          _smallSpace,
          Text(entry.detail, style: _body(14)),
          if (entry.photos.isNotEmpty) ...[
            _smallSpace,
            Text(
              '${entry.photos.length} foto tersimpan di sesi demo.',
              style: _body(13),
            ),
          ],
        ],
      ),
    ],
  );
}

class _SalesPanel extends StatelessWidget {
  const _SalesPanel({required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => StoqSurface(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: children,
    ),
  );
}

Widget _salesPair(
  String label,
  Widget value, {
  bool strong = false,
  int labelFlex = 1,
}) => Row(
  children: [
    Expanded(
      flex: labelFlex,
      child: Text(
        label,
        style: _body(14, color: strong ? stoqInk : stoqMuted, bold: strong),
      ),
    ),
    const SizedBox(width: 8),
    Flexible(
      child: Align(alignment: Alignment.centerRight, child: value),
    ),
  ],
);

class _SalesJobForm extends StatefulWidget {
  const _SalesJobForm({
    required this.info,
    required this.job,
    required this.onTab,
    required this.onSave,
  });
  final WorkspaceInfo info;
  final SalesJob job;
  final ValueChanged<_Tab> onTab;

  /// Menjawab false bila gagal, supaya isian bisa dikirim ulang.
  final Future<bool> Function(List<int> counts, String note) onSave;

  @override
  State<_SalesJobForm> createState() => _SalesJobFormState();
}

class _SalesJobFormState extends State<_SalesJobForm> {
  final _form = GlobalKey<FormState>();
  late final _counts = [
    for (final qty in widget.job.items.values)
      TextEditingController(text: '$qty'),
  ];
  final _note = TextEditingController();
  final _submitFocus = FocusNode();
  bool _confirming = false;

  @override
  void dispose() {
    for (final controller in [..._counts, _note]) {
      controller.dispose();
    }
    _submitFocus.dispose();
    super.dispose();
  }

  bool get _hasDifference => widget.job.items.values.indexed.any(
    (item) => _salesInteger(_counts[item.$1].text) != item.$2,
  );

  Future<void> _submit() async {
    if (_confirming || !await _validateSalesForm(_form)) return;
    if (!mounted || _confirming) return;
    final job = widget.job;
    final counts = _counts.map((c) => _salesInteger(c.text)!).toList();
    final note = _note.text.trim();
    final units = counts.fold(0, (a, b) => a + b);
    FocusScope.of(context).unfocus();
    setState(() => _confirming = true);
    final ok = await _salesConfirmation(
      context,
      title: job.deliveryJob
          ? 'Catat barang diserahkan?'
          : 'Catat pengambilan retur?',
      detail: job.deliveryJob
          ? '$units unit akan dicatat sebagai diserahkan. Toko masih perlu mengonfirmasi jumlah yang diterima.'
          : '$units unit akan dicatat sebagai diambil untuk dikembalikan ke distributor.',
      label: job.deliveryJob ? 'Catat penyerahan' : 'Catat pengambilan',
    );
    if (!mounted) return;
    if (ok == true) {
      final saved = await widget.onSave(counts, note);
      if (!saved && mounted) setState(() => _confirming = false);
    } else {
      setState(() => _confirming = false);
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _submitFocus.requestFocus();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final job = widget.job;
    return _salesPage(
      info: widget.info,
      title: job.formTitle,
      subtitle: job.deliveryJob
          ? 'Masukkan jumlah yang diserahkan ke toko.'
          : 'Masukkan jumlah retur yang berhasil diambil.',
      active: _Tab.tasks,
      onTab: widget.onTab,
      action: _action(
        job.save,
        _confirming ? null : _submit,
        focusNode: _submitFocus,
      ),
      children: [
        Form(
          key: _form,
          child: _SalesPanel(
            children: [
              _SalesField('Penugasan', child: _salesReadOnly(job.reference)),
              for (final (i, item) in job.items.entries.indexed) ...[
                _space,
                _salesQuantity(
                  '${item.key} · target ${item.value} unit',
                  _counts[i],
                  maximum: item.value,
                ),
              ],
              _space,
              _salesNotes(
                'Catatan selisih',
                job.deliveryJob
                    ? 'Catat barang yang kurang atau ditolak'
                    : 'Catat barang yang kurang atau gagal diambil',
                _note,
                validator: (value) =>
                    _hasDifference && (value ?? '').trim().isEmpty
                    ? 'Isi catatan untuk menjelaskan selisih.'
                    : null,
              ),
            ],
          ),
        ),
      ],
    );
  }
}

Future<bool?> _salesConfirmation(
  BuildContext context, {
  required String title,
  required String detail,
  required String label,
}) => showModalBottomSheet<bool>(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  showDragHandle: true,
  backgroundColor: const Color(0xFFF9FFFC),
  barrierColor: const Color(0x70102920),
  shape: const RoundedRectangleBorder(
    borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
  ),
  builder: (_) => SafeArea(
    top: false,
    child: SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
      child: Builder(
        builder: (sheet) {
          final cancel = _action(
            'Batal',
            () => Navigator.pop(sheet, false),
            primary: false,
            border: const BorderSide(color: Color(0xFF68847A)),
          );
          final confirm = _action(label, () => Navigator.pop(sheet, true));
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            mainAxisSize: MainAxisSize.min,
            children: [
              Semantics(header: true, child: Text(title, style: _heading(18))),
              _smallSpace,
              Text(detail, style: _body(14)),
              _space,
              LayoutBuilder(
                builder: (context, c) =>
                    c.maxWidth < 300 ||
                        MediaQuery.textScalerOf(context).scale(15) > 22
                    ? Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [cancel, _smallSpace, confirm],
                      )
                    : Row(
                        children: [
                          Expanded(child: cancel),
                          const SizedBox(width: 12),
                          Expanded(flex: 2, child: confirm),
                        ],
                      ),
              ),
            ],
          );
        },
      ),
    ),
  ),
);

int? _salesInteger(String? value) =>
    value != null && RegExp(r'^\d{1,9}$').hasMatch(value.trim())
    ? int.tryParse(value.trim())
    : null;

Future<bool> _validateSalesForm(GlobalKey<FormState> key) async {
  final errors = key.currentState!.validateGranularly();
  if (errors.isEmpty) return true;
  await Scrollable.ensureVisible(
    errors.first.context,
    alignment: .5,
    duration: const Duration(milliseconds: 180),
  );
  return false;
}

class _SalesField extends StatelessWidget {
  const _SalesField(this.label, {required this.child});
  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Text(label, style: _body(14, color: stoqInk, bold: true)),
      const SizedBox(height: 6),
      child,
    ],
  );
}

Widget _salesReadOnly(String text) => Container(
  padding: const EdgeInsets.all(12),
  decoration: BoxDecoration(
    color: const Color(0xFFE4F1ED),
    borderRadius: BorderRadius.circular(12),
  ),
  constraints: const BoxConstraints(minHeight: 48),
  alignment: Alignment.centerLeft,
  child: Text(text, style: _body(14, color: stoqInk)),
);

Widget _salesQuantity(
  String label,
  TextEditingController controller, {
  int? maximum,
  bool stepper = false,
}) {
  final field = TextFormField(
    controller: controller,
    keyboardType: TextInputType.number,
    autovalidateMode: AutovalidateMode.onUserInteraction,
    textAlign: stepper ? TextAlign.center : TextAlign.start,
    style: _body(16, color: stoqInk, bold: true),
    decoration: _salesDecoration(
      label,
      hint: stepper ? '0' : 'Isi jumlah',
    ).copyWith(suffixText: stepper ? null : 'unit'),
    validator: (value) {
      final count = _salesInteger(value);
      if (count == null) return 'Isi jumlah bulat, minimal 0 unit.';
      if (maximum != null && count > maximum) return 'Maksimal $maximum unit.';
      return null;
    },
  );
  return stepper ? field : _SalesField(label, child: field);
}

Widget _salesNotes(
  String label,
  String hint,
  TextEditingController controller, {
  FormFieldValidator<String>? validator,
}) => _SalesField(
  label,
  child: TextFormField(
    controller: controller,
    minLines: 2,
    maxLines: 4,
    maxLength: 240,
    validator: validator,
    style: _body(14, color: stoqInk),
    decoration: _salesDecoration(label, hint: hint).copyWith(counterText: ''),
  ),
);

InputDecoration _salesDecoration(String label, {String? hint}) {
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
    floatingLabelStyle: const TextStyle(color: Colors.transparent, fontSize: 1),
    hintText: hint,
    hintStyle: _body(14),
    errorMaxLines: 6,
    filled: true,
    fillColor: const Color(0xFFE4F1ED),
    constraints: const BoxConstraints(minHeight: 48),
    contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
    enabledBorder: border(const Color(0xFF68847A)),
    focusedBorder: border(_green, 2),
    errorBorder: border(const Color(0xFF852421)),
    focusedErrorBorder: border(const Color(0xFF852421), 2),
  );
}
