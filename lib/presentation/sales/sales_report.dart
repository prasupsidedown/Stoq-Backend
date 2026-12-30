part of '../dashboard_screen.dart';

const _photoLimit = 3;

class _SalesStockReport extends StatefulWidget {
  const _SalesStockReport({
    required this.info,
    required this.locations,
    required this.stockAt,
    required this.stock,
    required this.onTab,
    required this.onSave,
    required this.onSaved,
    required this.takeFault,
    required this.simulateSave,
    required this.revisions,
    required this.onRevise,
    this.revision,
  });

  final WorkspaceInfo info;
  final List<String> locations;
  final FutureOr<Map<String, int?>> Function(String location) stockAt;
  final Map<(String, String), int> stock;
  final ValueChanged<_Tab> onTab;
  final SupervisorReport? revision;
  final List<SupervisorReport> revisions;
  final ValueChanged<SupervisorReport> onRevise;
  final ValueChanged<SalesActivity> onSaved;
  final DemoScenario Function() takeFault;
  final bool simulateSave;
  final Future<SalesActivity?> Function(
    String location,
    String product,
    int units,
    String note,
    List<SalesPhoto> photos,
  )
  onSave;

  @override
  State<_SalesStockReport> createState() => _SalesStockReportState();
}

class _SalesStockReportState extends State<_SalesStockReport> {
  final _form = GlobalKey<FormState>();
  final _amount = TextEditingController();
  final _note = TextEditingController();
  final _photos = <SalesPhoto>[];
  late String _location = widget.locations.first;
  Map<String, int?> _products = const {};
  String? _product;
  bool _loadingProducts = false;
  String? _productError;
  String? _photoFeedback;
  bool _picking = false, _saving = false;
  String? _saveError;
  SalesActivity? _committed;

  @override
  void initState() {
    super.initState();
    if (widget.revision case final report?) {
      _location = report.location;
      _product = report.product;
      _amount.text = '${report.actual}';
      _note.text = report.note;
      _photos.addAll(report.photos);
    }
    _loadProducts();
  }

  Future<void> _loadProducts() async {
    final location = _location;
    _productError = null;
    final pending = widget.stockAt(location);
    if (pending is! Future<Map<String, int?>>) {
      _products = pending;
      _product ??= pending.keys.firstOrNull;
      return;
    }
    _loadingProducts = true;
    try {
      final products = await pending;
      if (!mounted || location != _location) return;
      setState(() {
        _products = products;
        _product ??= products.keys.firstOrNull;
        _loadingProducts = false;
      });
    } on OperationException catch (error) {
      if (!mounted || location != _location) return;
      setState(() {
        _productError = error.message;
        _loadingProducts = false;
      });
    }
  }

  void _selectLocation(String location) => setState(() {
    _location = location;
    _products = const {};
    _product = null;
    _loadProducts();
  });

  @override
  void dispose() {
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_saving && _committed != null) {
      widget.onSaved(_committed!);
      return;
    }
    if (_picking ||
        _saving ||
        !await _validateSalesForm(_form) ||
        !mounted ||
        _saving) {
      return;
    }
    final product = _product;
    if (product == null) return;
    final location = _location, units = _salesInteger(_amount.text)!;
    final note = _note.text.trim();
    final photos = List<SalesPhoto>.unmodifiable(_photos);
    setState(() {
      _saving = true;
      _saveError = null;
    });
    FocusScope.of(context).unfocus();
    final fault = widget.takeFault();
    if (widget.simulateSave) await Future<void>.delayed(demoDelay);
    if (!mounted) return;
    if (ModalRoute.of(context)?.isCurrent == false) {
      setState(() => _saving = false);
      return;
    }
    if (fault == DemoScenario.saveFailure) {
      setState(() {
        _saving = false;
        _saveError = 'Koneksi terputus. Isi laporan masih ada.';
      });
      return;
    }
    final SalesActivity? entry;
    try {
      entry = await widget.onSave(location, product, units, note, photos);
    } on OperationException catch (error) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _saveError = '${error.message} Isi laporan masih ada.';
      });
      return;
    }
    if (!mounted) return;
    if (entry != null && fault != DemoScenario.saveUncertain) {
      widget.onSaved(entry);
      return;
    }
    setState(() {
      _saving = false;
      _committed = entry;
      _saveError = entry == null
          ? 'Laporan sudah berubah. Buka ulang laporan dari daftar.'
          : 'Konfirmasi belum diterima. Cek hasil sebelum mengirim ulang.';
    });
  }

  void _step(int step) {
    final value = ((_salesInteger(_amount.text) ?? 0) + step)
        .clamp(0, 999999999)
        .toString();
    _amount.value = TextEditingValue(
      text: value,
      selection: TextSelection.collapsed(offset: value.length),
    );
  }

  Future<void> _pickPhotos() async {
    if (_picking || _photos.length >= _photoLimit) return;
    setState(() {
      _picking = true;
      _photoFeedback = null;
    });
    final added = <SalesPhoto>[];
    String? feedback;
    try {
      final selected = await openFiles(
        acceptedTypeGroups: const [
          XTypeGroup(
            label: 'Foto JPG atau PNG',
            extensions: ['jpg', 'jpeg', 'png'],
            mimeTypes: ['image/jpeg', 'image/png'],
            uniformTypeIdentifiers: ['public.jpeg', 'public.png'],
          ),
        ],
      );
      final capacity = _photoLimit - _photos.length;
      for (final file in selected.take(capacity)) {
        if (!mounted) return;
        try {
          added.add(
            await readSalesPhoto(file, maxMb: widget.info.photoLimitMb),
          );
        } on FormatException catch (error) {
          feedback = error.message;
        } catch (_) {
          feedback =
              'Foto tidak bisa dibaca. Pilih ulang atau gunakan foto lain.';
        }
      }
      if (selected.length > capacity) {
        feedback =
            'Maksimal $_photoLimit foto per laporan.${feedback == null ? '' : ' $feedback'}';
      }
    } catch (_) {
      feedback =
          'Pemilih foto tidak bisa dibuka. Coba lagi tanpa mengisi ulang laporan.';
    }
    if (!mounted) return;
    setState(() {
      _photos.addAll(added);
      _photoFeedback = feedback;
      _picking = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final last = _products[_product];
    final revision = widget.revision;
    final locked = _saving || _committed != null;
    return _salesPage(
      info: widget.info,
      title: revision == null ? 'Laporan Stok' : 'Perbaiki Laporan Stok',
      subtitle: revision?.reference ?? 'Perbarui jumlah stok yang kamu bawa.',
      active: _Tab.boxes,
      onTab: (tab) {
        if (tab != _Tab.boxes) widget.onTab(tab);
      },
      action: _stackActions([
        if (_saveError case final message?) ...[
          Semantics(
            liveRegion: true,
            child: Text(
              message,
              style: _body(14, color: _redStatus.$2, bold: true),
            ),
          ),
        ],
        _action(
          _saving
              ? 'Sedang menyimpan…'
              : _committed != null
              ? 'Cek hasil simpan'
              : _saveError != null
              ? 'Kirim ulang laporan'
              : revision == null
              ? 'Simpan laporan'
              : 'Kirim ulang laporan',
          _picking || _saving || _product == null ? null : _submit,
        ),
      ]),
      children: [
        if (revision == null)
          for (final report in widget.revisions.where(
            (r) => !locked && r.status == ReportStatus.returned,
          )) ...[
            _InfoRow(
              'Perbaiki laporan ${report.id}',
              'stoq-report',
              detail: report.reason,
              onTap: () => widget.onRevise(report),
            ),
            _smallSpace,
          ]
        else
          _TokoCard('Alasan perbaikan', revision.reason),
        ExcludeFocus(
          excluding: locked,
          child: IgnorePointer(
            ignoring: locked,
            child: Form(
              key: _form,
              child: _SalesPanel(
                children: [
                  if (revision == null)
                    _salesDropdown(
                      'Lokasi stok',
                      widget.locations,
                      _location,
                      _selectLocation,
                    )
                  else
                    _SalesField(
                      'Lokasi stok',
                      child: _salesReadOnly(_location),
                    ),
                  const SizedBox(height: 12),
                  if (revision != null)
                    _SalesField(
                      'Produk',
                      child: _salesReadOnly(revision.product),
                    )
                  else if (_loadingProducts)
                    const LinearProgressIndicator(
                      semanticsLabel: 'Memuat produk',
                    )
                  else if (_productError case final message?) ...[
                    Semantics(
                      liveRegion: true,
                      child: Text(
                        message,
                        style: _body(13, color: const Color(0xFF852421)),
                      ),
                    ),
                    _smallSpace,
                    _action(
                      'Muat ulang produk',
                      () => setState(() => _loadProducts()),
                      primary: false,
                    ),
                  ] else if (_products.isEmpty)
                    _SalesField(
                      'Produk',
                      child: _salesReadOnly('Belum ada produk di lokasi ini.'),
                    )
                  else
                    _salesDropdown(
                      'Produk',
                      _products.keys.toList(),
                      _product,
                      (value) => setState(() => _product = value),
                      fieldKey: ValueKey(_location),
                    ),
                  const SizedBox(height: 12),
                  _SalesField(
                    'Stok aktual (unit)',
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _stepButton(
                          'Kurangi satu unit',
                          'stoq-sales-minus',
                          -1,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: _salesQuantity(
                            'Stok aktual (unit)',
                            _amount,
                            stepper: true,
                          ),
                        ),
                        const SizedBox(width: 8),
                        _stepButton('Tambah satu unit', 'stoq-sales-plus', 1),
                      ],
                    ),
                  ),
                  if (last != null) ...[
                    const SizedBox(height: 4),
                    Text(
                      '${widget.info.demo ? 'Laporan terakhir' : 'Tercatat di sistem'}: $last unit',
                      style: _body(12),
                    ),
                  ],
                  const SizedBox(height: 12),
                  _salesNotes(
                    'Catatan selisih (opsional)',
                    'Contoh: 2 unit rusak kemasan, 1 unit hilang',
                    _note,
                  ),
                  const SizedBox(height: 12),
                  _salesPair(
                    'Lampiran foto (opsional)',
                    Text(
                      'Maks. $_photoLimit foto',
                      textAlign: TextAlign.end,
                      style: _body(13),
                    ),
                    strong: true,
                  ),
                  _smallSpace,
                  if (_photos.length < _photoLimit)
                    OutlinedButton.icon(
                      onPressed: _picking ? null : _pickPhotos,
                      style: OutlinedButton.styleFrom(
                        foregroundColor: stoqInk,
                        backgroundColor: const Color(0xFFE4F1ED),
                        side: const BorderSide(color: Color(0xFF68847A)),
                        minimumSize: const Size(0, 64),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 12,
                        ),
                      ),
                      icon: const StoqIcon('stoq-sales-camera', size: 24),
                      label: Text(
                        _picking ? 'Membaca foto…' : 'Pilih foto',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  if (_picking) ...[
                    _smallSpace,
                    const LinearProgressIndicator(
                      semanticsLabel: 'Membaca lampiran',
                    ),
                  ],
                  if (_photoFeedback case final feedback?) ...[
                    _smallSpace,
                    Semantics(
                      liveRegion: true,
                      child: Text(
                        feedback,
                        style: _body(13, color: const Color(0xFF852421)),
                      ),
                    ),
                  ],
                  if (_photos.isNotEmpty) ...[
                    _smallSpace,
                    _SalesAttachments(
                      _photos,
                      onRemove: _picking
                          ? null
                          : (i) => setState(() {
                              _photos.removeAt(i);
                              _photoFeedback = null;
                            }),
                    ),
                  ],
                  const SizedBox(height: 6),
                  Text(
                    'JPG/PNG, maks. ${widget.info.photoLimitMb} MB per foto.${widget.info.demo ? ' Foto tidak diunggah di mode demo.' : ''}',
                    style: _body(12),
                  ),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _stepButton(String label, String icon, int step) => IconButton(
    tooltip: label,
    onPressed: () => _step(step),
    style: IconButton.styleFrom(
      minimumSize: const Size.square(48),
      backgroundColor: step > 0 ? stoqLime : Colors.white,
      side: const BorderSide(color: Color(0xFF68847A)),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    icon: StoqIcon(icon, size: 16),
  );
}

Widget _salesDropdown(
  String label,
  List<String> options,
  String? value,
  ValueChanged<String> onChanged, {
  String? hint,
  Key? fieldKey,
}) => _SalesField(
  label,
  child: DropdownButtonFormField<String>(
    key: fieldKey,
    initialValue: value,
    hint: hint == null ? null : Text(hint, style: _body(14)),
    isExpanded: true,
    isDense: false,
    itemHeight: null,
    iconSize: 16,
    icon: const Padding(
      padding: EdgeInsets.only(left: 6),
      child: StoqIcon('stoq-sales-down', size: 16),
    ),
    decoration: _salesDecoration(label),
    selectedItemBuilder: (_) => [
      for (final option in options)
        Align(
          alignment: Alignment.centerLeft,
          child: Text(option, style: _body(14, color: stoqInk)),
        ),
    ],
    items: [
      for (final option in options)
        DropdownMenuItem(
          value: option,
          child: Container(
            constraints: const BoxConstraints(minHeight: 48),
            alignment: Alignment.centerLeft,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(option, style: _body(14, color: stoqInk)),
          ),
        ),
    ],
    onChanged: (selected) {
      if (selected != null) onChanged(selected);
    },
    validator: (selected) => selected == null || !options.contains(selected)
        ? 'Pilih ${label.toLowerCase()}.'
        : null,
  ),
);

class _SalesVisit extends StatefulWidget {
  const _SalesVisit({
    required this.info,
    required this.stores,
    required this.onTab,
    required this.onSave,
  });

  final WorkspaceInfo info;
  final List<String> stores;
  final ValueChanged<_Tab> onTab;

  /// Menjawab false bila gagal, supaya isian bisa dikirim ulang.
  final Future<bool> Function(
    String store,
    String result,
    String time,
    String note,
    DateTime at,
  )
  onSave;

  @override
  State<_SalesVisit> createState() => _SalesVisitState();
}

class _SalesVisitState extends State<_SalesVisit> {
  static const _outcomes = [
    'Bertemu penanggung jawab toko',
    'Toko tutup',
    'Perlu kunjungan ulang',
  ];
  final _form = GlobalKey<FormState>();
  final _note = TextEditingController();
  final _time = DateTime.now();
  late String? _store = widget.stores.firstOrNull;
  String? _outcome;
  bool _saving = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  String get _timestamp => '${fullDate(toWib(_time))}, ${clock(toWib(_time))}';

  Future<void> _submit() async {
    if (_saving || !await _validateSalesForm(_form) || !mounted || _saving) {
      return;
    }
    setState(() => _saving = true);
    FocusScope.of(context).unfocus();
    final saved = await widget.onSave(
      _store!,
      _outcome!,
      _timestamp,
      _note.text.trim(),
      _time,
    );
    if (!saved && mounted) setState(() => _saving = false);
  }

  @override
  Widget build(BuildContext context) => _salesPage(
    info: widget.info,
    title: 'Kunjungan Toko',
    subtitle: 'Catat hasil kunjungan ke toko mitra.',
    active: _Tab.tasks,
    onTab: widget.onTab,
    action: _action('Simpan kunjungan', _saving ? null : _submit),
    children: [
      Form(
        key: _form,
        child: _SalesPanel(
          children: [
            _salesDropdown(
              'Toko',
              widget.stores,
              _store,
              (value) => setState(() => _store = value),
            ),
            _space,
            _SalesField('Waktu kunjungan', child: _salesReadOnly(_timestamp)),
            _space,
            _salesDropdown(
              'Hasil kunjungan',
              _outcomes,
              _outcome,
              (value) => setState(() => _outcome = value),
              hint: 'Pilih hasil kunjungan',
            ),
            _space,
            _salesNotes(
              'Catatan kunjungan (opsional)',
              'Tambahkan kebutuhan atau tindak lanjut toko',
              _note,
            ),
          ],
        ),
      ),
    ],
  );
}

class _SalesAttachments extends StatelessWidget {
  const _SalesAttachments(this.photos, {this.onRemove});
  final List<SalesPhoto> photos;
  final ValueChanged<int>? onRemove;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      for (final (index, photo) in photos.indexed)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: Image.memory(
                  photo.bytes,
                  width: 44,
                  height: 44,
                  fit: BoxFit.cover,
                  cacheWidth: 132,
                  excludeFromSemantics: true,
                  errorBuilder: (context, _, _) => const SizedBox.square(
                    dimension: 44,
                    child: StoqIcon('stoq-sales-camera'),
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(photo.name, softWrap: true, style: _body(13)),
              ),
              if (onRemove != null)
                IconButton(
                  tooltip: 'Hapus foto ${index + 1}',
                  onPressed: () => onRemove!(index),
                  icon: const Icon(Icons.close),
                ),
            ],
          ),
        ),
    ],
  );
}
