part of 'stock_operations.dart';

class SupervisorState implements SupervisorView {
  SupervisorState({
    required List<SupervisorReport> reports,
    required List<AuditEntry> audit,
    required Map<(String, String), int> stock,
    required this._deliveryTemplate,
    required this._pickupTemplate,
    required this._planDelay,
    required bool seedPlan,
  }) : _reports = List.of(reports),
       _audit = List.of(audit),
       _stock = Map.of(stock) {
    if (seedPlan) _createPlan();
  }

  final List<SupervisorReport> _reports;
  final List<AuditEntry> _audit;
  final Map<(String, String), int> _stock;
  final SalesJob _deliveryTemplate, _pickupTemplate;
  final Duration _planDelay;
  @override
  late final reports = UnmodifiableListView(_reports);
  late final audit = UnmodifiableListView(_audit);
  int get stockRevision => _stockRevision;
  @override
  bool get calculating => _calculating;
  @override
  bool get calculationFailed => _calculationFailed;
  @override
  TokoOrder? get failedOrder => _failedOrder;
  @override
  String? get failureMessage => null;

  int _stockRevision = 0;
  int _nextPlan = 22;
  int _nextReport = 22;
  DistributionPlan? _current;
  bool _calculating = false, _calculationFailed = false;
  TokoOrder? _failedOrder;

  @override
  int get pendingReports =>
      _reports.where((report) => report.status == ReportStatus.pending).length;
  @override
  DistributionPlan? get pending =>
      _current?.status == PlanStatus.pending ? _current : null;
  @override
  List<DistributionPlan> get openPlans => [?pending];
  @override
  DistributionPlan latest(DistributionPlan plan) => plan;
  @override
  bool isStale(DistributionPlan plan) => plan.revision != _stockRevision;
  @override
  String get analysisLabel => pending?.id == 'AI-022' && !_calculating
      ? 'Analisis 22 Des 2026, 08.30 · Area Sidoarjo'
      : 'Rencana distribusi · Area Sidoarjo';
  @override
  List<PlanFinding> get findings => const [];
  SupervisorReport get latestReport =>
      _reports.where((r) => r.status == ReportStatus.pending).firstOrNull ??
      _reports.first;

  int get warehouseUnits =>
      904 +
      (_stock[(warehouse, tea)] ?? 0) +
      (_stock[(warehouse, coffee)] ?? 0);
  int get storeUnits => 220 + (_stock[(immortalStore, bottledCoffee)] ?? 0);
  @override
  int get total => warehouseUnits + 96 + storeUnits;
  int get lowStock =>
      _reports.firstWhere((report) => report.id == 'LPR-021').actual;
  @override
  int get openRequests => 6;
  @override
  int get returnUnits => 4;
  @override
  String get updatedLabel => _stockRevision == 0
      ? 'Terakhir diperbarui 22 Des 2026, 08.15'
      : 'Termasuk laporan yang divalidasi di sesi demo.';
  @override
  List<StockLocation> get locations => [
    StockLocation(
      StockPlace.warehouse,
      warehouse,
      'Persediaan pusat distribusi',
      warehouseUnits,
    ),
    const StockLocation(
      StockPlace.sales,
      'Tim Sales',
      'Stok dibawa tim lapangan',
      96,
    ),
    StockLocation(
      StockPlace.stores,
      'Toko mitra',
      'Stok tercatat di 8 toko',
      storeUnits,
    ),
  ];
  @override
  List<StockAlert> get alerts => [
    StockAlert(
      immortalStore,
      'Stok rendah',
      '$bottledCoffee tersisa $lowStock unit. Batas minimum 12 unit.',
    ),
  ];
  @override
  List<FieldTask> get fieldTasks => const [
    FieldTask('Raka Pratama', 'Kirim · Toko Immortal', '09.00–11.00'),
    FieldTask('Nadia Putri', 'Kunjungan · Toko Mekar', 'Selesai'),
    FieldTask('Dimas Satria', 'Ambil retur · Toko Mexico', '13.00–15.00'),
  ];
  @override
  List<(String, List<AuditEntry>)> get auditGroups => [
    (
      'Sesi demo ini',
      [
        for (final entry in _audit)
          if (!entry.history && entry.time == null) entry,
      ],
    ),
    (
      '22 Desember 2026',
      [
        for (final entry in _audit)
          if (!entry.history && entry.time != null) entry,
      ],
    ),
    (
      '21 Desember 2026',
      [
        for (final entry in _audit)
          if (entry.history) entry,
      ],
    ),
  ];

  SupervisorReport? _submitStock(
    String location,
    String product,
    int actual,
    String note,
    List<SalesPhoto> photos, {
    SupervisorReport? revision,
  }) {
    if (actual < 0) return null;
    if (revision != null) {
      if (!_reports.contains(revision) ||
          revision.status != ReportStatus.returned) {
        return null;
      }
      revision.actual = actual;
      revision.note = note;
      revision.photos = photos;
      revision.status = ReportStatus.pending;
      revision.reason = '';
      _audit.insert(
        0,
        AuditEntry(
          'Laporan diajukan ulang · ${revision.id}',
          'Revisi laporan stok diterima dari Sales.',
          report: revision,
        ),
      );
      return revision;
    }
    final key = (
      location == 'Gudang distributor' ? warehouse : location,
      product,
    );
    final report = SupervisorReport(
      'LPR-${(_nextReport++).toString().padLeft(3, '0')}',
      location,
      product,
      _stock[key],
      actual,
      note,
      photos: photos,
      reporter: 'Raka Pratama',
    );
    _reports.insert(0, report);
    return report;
  }

  bool _decideReport(SupervisorReport report, bool validate, String reason) {
    if (!_reports.contains(report) ||
        report.status != ReportStatus.pending ||
        (!validate && reason.trim().isEmpty)) {
      return false;
    }
    report.status = validate ? ReportStatus.validated : ReportStatus.returned;
    report.reason = reason;
    final location = report.location == 'Gudang distributor'
        ? warehouse
        : report.location;
    final key = (location, report.product);
    if (validate && _stock[key] != report.actual) {
      _stock[key] = report.actual;
      _stockRevision++;
    }
    _audit.insert(
      0,
      AuditEntry(
        validate
            ? 'Laporan divalidasi · ${report.id}'
            : 'Perbaikan diminta · ${report.id}',
        validate
            ? '${report.product}: ${report.actual} unit dikonfirmasi.'
            : 'Alasan: $reason',
        report: report,
      ),
    );
    return true;
  }

  bool _decidePlan(DistributionPlan plan, PlanStatus action, String reason) {
    if (!identical(plan, pending) ||
        (action == PlanStatus.approved && plan.revision != _stockRevision) ||
        (action != PlanStatus.approved && reason.trim().isEmpty)) {
      return false;
    }
    plan.status = action;
    plan.reason = reason;
    _audit.insert(
      0,
      AuditEntry(
        switch (action) {
          PlanStatus.approved => 'Rencana disetujui · ${plan.id}',
          PlanStatus.replanning => 'Susun ulang diminta · ${plan.id}',
          _ => 'Rencana ditolak · ${plan.id}',
        },
        action == PlanStatus.approved
            ? '${plan.jobs.length} tugas diterbitkan ke Sales demo.'
            : 'Alasan: $reason',
        plan: plan,
      ),
    );
    return true;
  }

  Future<void> _recalculate({
    DistributionPlan? replacing,
    TokoOrder? order,
    int reserved = 0,
  }) async {
    if (_calculating) return;
    _calculating = true;
    _calculationFailed = false;
    await Future<void>.delayed(_planDelay);
    final newPlan = _createPlan(order: order, reserved: reserved);
    _failedOrder = newPlan == null ? order : null;
    if (newPlan == null) {
      _calculationFailed = true;
    } else if (replacing?.status == PlanStatus.pending) {
      replacing!.status = PlanStatus.replanning;
      replacing.reason = 'Diganti dengan rencana ${newPlan.id}.';
      _audit.insert(
        1,
        AuditEntry(
          'Rencana diganti · ${replacing.id}',
          replacing.reason,
          plan: replacing,
        ),
      );
    }
    _calculating = false;
  }

  DistributionPlan? _createPlan({TokoOrder? order, int reserved = 0}) {
    final id = 'AI-${_nextPlan.toString().padLeft(3, '0')}';
    final teaUnits = (_stock[(warehouse, tea)] ?? 0).clamp(0, 10);
    final coffeeUnits = (_stock[(warehouse, coffee)] ?? 0).clamp(0, 6);
    final allocated = order == null
        ? 0
        : order.retur
        ? order.units
        : ((_stock[(warehouse, order.product)] ?? 0) - reserved).clamp(
            0,
            order.units,
          );
    if (order == null
        ? teaUnits + coffeeUnits == 0
        : !order.waiting || allocated == 0) {
      return null;
    }
    _nextPlan++;
    final plan = DistributionPlan(
      id,
      _stockRevision,
      [
        if (order != null)
          SalesJob(
            '$id-01',
            order.retur ? 'Pengambilan Retur' : 'Pengiriman Barang',
            immortalStore,
            _deliveryTemplate.address,
            _deliveryTemplate.time,
            {order.product: allocated},
            planId: id,
            origin: order.retur ? immortalStore : warehouse,
            pickupJob: order.retur,
            order: order,
            sales: 'Raka Pratama',
            returnReason: _pickupTemplate.returnReason,
          )
        else ...[
          SalesJob(
            '$id-01',
            'Pengiriman Barang',
            immortalStore,
            _deliveryTemplate.address,
            _deliveryTemplate.time,
            {
              if (teaUnits > 0) tea: teaUnits,
              if (coffeeUnits > 0) coffee: coffeeUnits,
            },
            planId: id,
            origin: warehouse,
            sales: 'Raka Pratama',
          ),
          SalesJob(
            '$id-02',
            'Realokasi Stok',
            'Toko Mekar',
            'Toko Mekar, Sidoarjo',
            '11.00–12.00',
            const {tea: 8},
            planId: id,
            origin: 'Toko Sejahtera',
            sales: 'Nadia Putri',
          ),
          SalesJob(
            '$id-03',
            'Pengambilan Retur',
            mexicoStore,
            _pickupTemplate.address,
            _pickupTemplate.time,
            _pickupTemplate.items,
            planId: id,
            origin: mexicoStore,
            pickupJob: true,
            sales: 'Dimas Satria',
            returnReason: _pickupTemplate.returnReason,
          ),
        ],
      ],
      route: 'Rute Waru',
      date: '22 Desember 2026',
    );
    _current = plan;
    _audit.insert(
      0,
      AuditEntry(
        'Rencana $id',
        'Rencana Rute Waru siap ditinjau. Belum ada tugas yang diterbitkan.',
        plan: plan,
        time: id == 'AI-022' ? '08.30' : null,
      ),
    );
    return plan;
  }
}
