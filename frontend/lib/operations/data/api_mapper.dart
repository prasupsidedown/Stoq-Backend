import '../application/operations.dart';
import '../domain/monitoring.dart';
import '../domain/sales_activity.dart';
import '../domain/supervisor_decision.dart';
import '../domain/toko_transaction.dart';
import '../domain/wib.dart';
import 'api_client.dart';

const returnReasons = {
  'damaged_packaging': 'Kemasan rusak',
  'expired': 'Kedaluwarsa',
  'unsold': 'Tidak terjual',
  'other': 'Lainnya',
};
const _received = {'received', 'received_with_discrepancy'};

String carriedStock(String route) => 'Stok bawaan · $route';

List<Json> rows(Object? value) => (value as List).cast<Json>();
Json _product(Json item) => item['product'] as Json;
String _name(Json item) => _product(item)['name'] as String;
int _sum(Iterable<Json> items, String field) =>
    items.fold(0, (sum, item) => sum + (item[field] as int? ?? 0));
String _lines(Iterable<String?> lines) =>
    lines.whereType<String>().where((line) => line.isNotEmpty).join('\n');
String? _labeled(String label, Object? value) =>
    value == null ? null : '$label: $value';
String _reason(Json row) => [
  returnReasons[row['reason']] ?? row['reason'],
  ?row['reason_note'],
].join('. ');

List<(String, List<T>)> _byDay<T>(Iterable<(DateTime, T)> entries) {
  final groups = <String, List<T>>{};
  for (final (time, entry) in entries) {
    (groups[dayDate(time)] ??= []).add(entry);
  }
  return [for (final group in groups.entries) (group.key, group.value)];
}

class ApiTokoState implements TokoView {
  ApiTokoState({
    required Json inventory,
    required List<Json> requests,
    required List<Json> returns,
    required List<Json> assignments,
    required List<Json> reports,
  }) {
    final storeId = (inventory['store'] as Json)['id'];
    final open = <String, int>{};
    final returned = <(Object?, Object?), int>{};
    for (final row in returns) {
      final id = _product(row)['id'] as String, qty = row['qty'] as int;
      if (row['status'] != 'picked_up') {
        open.update(id, (sum) => sum + qty, ifAbsent: () => qty);
      }
      returned.update(
        (row['assignment_id'], id),
        (sum) => sum + qty,
        ifAbsent: () => qty,
      );
    }
    final available = <String, int>{};
    for (final item in rows(inventory['items'])) {
      final name = _name(item), id = _product(item)['id'] as String;
      final qty = item['recorded_qty'] as int;
      productIds[name] = id;
      stock[name] = qty;
      if (item['stock_status'] != 'ok') _low.add(name);
      available[name] = qty - (open[id] ?? 0);
      if (available[name]! > 0) returnable[(name, '')] = available[name]!;
    }

    final timeline = <(DateTime, TokoEntry)>[];
    for (final row in requests) {
      final entry = _request(row);
      this.requests.add(entry);
      timeline.add((parseWib(row['created_at'] as String), entry));
    }
    final shipments = [
      for (final row in assignments)
        if ((row['destination_store'] as Json?)?['id'] == storeId) row,
    ];
    final codes = {for (final row in shipments) row['id']: '#${row['code']}'};
    for (final row in shipments.reversed) {
      final order = _shipment(row);
      orders.add(order);
      final receipt = order.receipt;
      if (receipt == null) continue;
      timeline.add((parseWib(row['completed_at'] as String), receipt));
      shipmentIds[order.shipmentId!] = row['id'] as String;
      for (final item in rows(row['items'])) {
        final name = _name(item), id = _product(item)['id'];
        final left =
            (item['received_qty'] as int) - (returned[(row['id'], id)] ?? 0);
        final limit = left < (available[name] ?? 0) ? left : available[name]!;
        if (limit > 0) returnable[(name, order.shipmentId!)] = limit;
      }
    }
    for (final row in returns) {
      timeline.add((
        parseWib(row['created_at'] as String),
        _return(row, codes[row['assignment_id']]),
      ));
    }
    for (final row in reports) {
      timeline.add((parseWib(row['observed_at'] as String), stockEntry(row)));
    }
    timeline.sort((a, b) => b.$1.compareTo(a.$1));
    history.addAll([for (final (_, entry) in timeline) entry]);
  }

  final productIds = <String, String>{};
  final shipmentIds = <String, String>{};
  final _low = <String>{};
  @override
  final stock = <String, int>{};
  @override
  final returnable = <ReturnItem, int>{};
  @override
  final requests = <TokoEntry>[];
  @override
  final history = <TokoEntry>[];
  @override
  final orders = <TokoOrder>[];
  @override
  Map<String, int> get manifest => const {};
  @override
  TokoEntry? get receipt => null;
  @override
  Iterable<String> get catalog => stock.keys;
  @override
  int get totalStock => stock.values.fold(0, (sum, count) => sum + count);
  @override
  int get lowStock => _low.length;
  @override
  bool isLow(String product) => _low.contains(product);
  @override
  int get activeRequests => requests.where((entry) => entry.pending).length;

  static TokoEntry _request(Json row) {
    final items = rows(row['items']);
    final status = row['status'];
    return TokoEntry(
      TokoKind.request,
      '#${row['code']}',
      [
        for (final item in items)
          '${_name(item)} · ${item['requested_qty']} unit',
      ].join('\n'),
      switch (status) {
        'approved' => 'Pengiriman dijadwalkan',
        'shipped' => 'Dalam pengiriman',
        'received' => 'Selesai',
        'rejected' => 'Ditolak',
        _ => 'Menunggu persetujuan',
      },
      _lines([
        for (final item in items)
          '${_name(item)}: diminta ${item['requested_qty']} unit'
              '${item['allocated_qty'] == 0 ? '' : ', disetujui ${item['allocated_qty']} unit'}'
              '${status == 'received' ? ', diterima ${item['received_qty']} unit' : ''}.',
        if (row['is_partial'] == true)
          'Sisanya menunggu rencana pengiriman berikutnya.',
        _labeled('Catatan', row['note']),
        _labeled('Alasan penolakan', row['rejection_reason']),
      ]),
    );
  }

  static TokoOrder _shipment(Json row) {
    final items = rows(row['items']);
    final id = '#${row['code']}';
    final status = switch (row['status']) {
      'assigned' => 'Dijadwalkan',
      'shipped' => 'Dalam perjalanan',
      'arrived' => 'Menunggu penerimaan',
      'received' => 'Diterima',
      'received_with_discrepancy' => 'Ada selisih',
      _ => 'Gagal dikirim',
    };
    final units = row['total_units'] as int;
    return TokoOrder(
      TokoEntry(
        TokoKind.receipt,
        row['proposal_code'] as String,
        '$units unit',
        status,
        _lines([
          _labeled('Alasan', row['failure_reason']),
          _labeled('Catatan Sales', row['sales_note']),
        ]),
      ),
      items.length == 1 ? _name(items.single) : '${items.length} produk',
      units,
      serverId: row['id'] as String,
      shipmentId: id,
      handedOver: row['arrived_at'] == null ? null : _sum(items, 'handled_qty'),
      sent: {
        for (final item in items) _name(item): item['handled_qty'] as int? ?? 0,
      },
      receipt: _received.contains(row['status']) ? receiptEntry(row) : null,
    );
  }

  static TokoEntry receiptEntry(Json row) {
    final items = rows(row['items']);
    return TokoEntry(
      TokoKind.receipt,
      '#${row['code']}',
      '${_sum(items, 'received_qty')} unit diterima',
      row['status'] == 'received' ? 'Diterima' : 'Ada selisih',
      _lines([
        for (final item in items)
          '${_name(item)}: ${item['received_qty']} dari ${item['shipped_qty']} unit yang dikirim.',
        _labeled('Catatan Sales', row['sales_note']),
        _labeled('Alasan', row['receiver_note']),
      ]),
    );
  }

  static TokoEntry requestEntry(Json row) => _request(row);
  static TokoEntry returnEntry(Json row) => _return(row, null);

  static TokoEntry _return(Json row, String? shipment) => TokoEntry(
    TokoKind.retur,
    '#${row['code']}',
    '${_name(row)} · ${row['qty']} unit',
    switch (row['status']) {
      'scheduled' => 'Pengambilan dijadwalkan',
      'picked_up' => 'Diambil',
      _ => 'Dalam peninjauan',
    },
    '${shipment == null ? '' : 'Pengiriman $shipment. '}Alasan: ${_reason(row)}',
  );

  static TokoEntry stockEntry(Json row) {
    final items = rows(row['items']);
    return TokoEntry(
      TokoKind.stock,
      '#${row['code']}',
      [
        for (final item in items) '${_name(item)} · ${item['actual_qty']} unit',
      ].join('\n'),
      switch (row['status']) {
        'validated' => 'Tervalidasi',
        'revision_requested' => 'Perlu diperbaiki',
        _ => 'Menunggu validasi',
      },
      _lines([
        for (final item in items)
          '${_name(item)}: ${item['actual_qty']} unit, sebelumnya tercatat ${item['recorded_qty']} unit.',
        if (row['source'] == 'sales')
          'Dilaporkan oleh ${(row['reporter'] as Json)['name']}.',
        _labeled('Catatan', row['note']),
        _labeled('Catatan Supervisor', row['review_note']),
      ]),
    );
  }
}

String _place(Json row, String warehouse) => switch (row['type']) {
  'delivery' => warehouse,
  _ => (row['source_store'] as Json)['name'] as String,
};

String _taskTitle(Object? type) => switch (type) {
  'transfer' => 'Realokasi Stok',
  'return_pickup' => 'Pengambilan Retur',
  _ => 'Pengiriman Barang',
};

/// Tugas rencana dan penugasan sales memakai bentuk yang hampir sama di API.
SalesJob _job(
  Json row, {
  required String id,
  required String planId,
  required String warehouse,
  required String quantity,
}) {
  final pickup = row['type'] == 'return_pickup';
  final store = row[pickup ? 'source_store' : 'destination_store'] as Json;
  final start = parseWib(row['scheduled_start'] as String);
  final end = parseWib(row['scheduled_end'] as String);
  final retur = row['return_request'] as Json?;
  return SalesJob(
    id,
    _taskTitle(row['type']),
    store['name'] as String,
    store['address'] as String,
    '${sameDay(start, nowWib()) ? '' : '${shortDate(start)} · '}${clock(start)}–${clock(end)}',
    {for (final item in rows(row['items'])) _name(item): item[quantity] as int},
    pickupJob: pickup,
    planId: planId,
    origin: _place(row, warehouse),
    serverId: row['id'] as String,
    date: shortDate(start),
    sales: (row['sales'] as Json)['name'] as String,
    returnReason: retur == null ? null : _reason(retur),
    reason: row['reason'] as String?,
    evidence: [for (final item in rows(row['items'])) ?_evidence(item, pickup)],
    progress: row['status'] == 'shipped' ? 'Dalam perjalanan' : 'Disetujui SPV',
    canStart: !pickup && row['status'] == 'assigned',
  );
}

String? _evidence(Json item, bool pickup) {
  final data = item['evidence'] as Json?;
  if (data == null) return null;
  final unmet = item['unmet_qty'] as int;
  final observed = data['observed_qty'] as int?;
  return '${_name(item)}: ${item['qty']} unit. '
      'Stok toko ${data['recorded_qty']} unit'
      '${data['is_provisional'] == true && observed != null ? ' (dilaporkan $observed, belum divalidasi)' : ''}'
      '${pickup ? '' : ', batas minimum ${data['reorder_point']}, target ${data['target_stock']}'}'
      ', tersedia di asal ${data['source_available']} unit.'
      '${unmet > 0 ? ' Belum terpenuhi $unmet unit.' : ''}';
}

SalesActivity? jobResult(Json row, SalesJob job) {
  final units = _sum(rows(row['items']), 'handled_qty');
  final arrived = {'arrived', ..._received}.contains(row['status']);
  final picked = row['status'] == 'picked_up';
  if (!arrived && !picked && row['status'] != 'failed') return null;
  final verb = job.status.toLowerCase();
  final failed = !arrived && !picked;
  return SalesActivity(
    job.store,
    job.title,
    switch (row['status']) {
      'received' => 'Diterima toko',
      'received_with_discrepancy' => 'Ada selisih',
      'failed' => 'Tidak $verb',
      _ => job.status,
    },
    job.reference,
    job.deliveryJob ? 'Pengiriman Tercatat' : 'Retur Tercatat',
    failed ? 'Tidak ada barang yang $verb' : '$units unit $verb',
    _lines([
      if (!failed)
        for (final item in rows(row['items']))
          '${_name(item)}: ${item['handled_qty']} dari ${item['planned_qty']} unit'
              '${item['received_qty'] == null ? '' : ', diterima toko ${item['received_qty']} unit'}',
      _labeled('Alasan', row['failure_reason']),
      _labeled('Catatan selisih', row['sales_note']),
      _labeled('Catatan toko', row['receiver_note']),
      if (row['status'] == 'arrived')
        'Toko masih perlu mengonfirmasi penerimaan.',
    ]),
  );
}

SalesActivity reportActivity(Json row, String location, {String extra = ''}) {
  final items = rows(row['items']);
  return SalesActivity(
    location,
    'Pembaruan stok',
    'Menunggu validasi',
    '${row['code']} · $location',
    'Laporan Terkirim',
    'Laporan stok menunggu validasi',
    _lines([
      for (final item in items)
        '${_name(item)}: ${item['actual_qty']} unit, tercatat ${item['recorded_qty']} unit.',
      _labeled('Catatan', row['note']),
      'Stok tercatat berubah setelah Supervisor memvalidasi laporan.',
      extra,
    ]),
  );
}

SalesActivity visitActivity(Json row) {
  final store = (row['store'] as Json)['name'] as String;
  return SalesActivity(
    store,
    'Kunjungan toko',
    'Tercatat',
    store,
    'Kunjungan Tercatat',
    'Hasil kunjungan tersimpan',
    _lines([
      '${stamp(parseWib(row['visited_at'] as String))} · ${row['result']}',
      _labeled('Catatan', row['note']),
    ]),
  );
}

class ApiSalesState implements SalesView {
  ApiSalesState.empty(this._route) : completedCount = 0, taskCount = 0;

  /// Supervisor hanya memakai kemajuan tugas timnya.
  ApiSalesState.progress(Json today, this._route)
    : completedCount = today['done'] as int,
      taskCount = today['total'] as int;

  ApiSalesState({
    required Json dashboard,
    required List<Json> assignments,
    required Json inventory,
    required List<Json> activities,
    required List<Json> stores,
    required String warehouse,
    required this._route,
  }) : completedCount = (dashboard['tasks_today'] as Json)['done'] as int,
       taskCount = (dashboard['tasks_today'] as Json)['total'] as int {
    final done = <SalesJob>[];
    for (final row in assignments.reversed) {
      final job = _job(
        row,
        id: row['code'] as String,
        planId: row['proposal_code'] as String,
        warehouse: warehouse,
        quantity: 'planned_qty',
      );
      final result = jobResult(row, job);
      _latest[job.serverId!] = job;
      if (result == null) {
        jobs.add(job);
        continue;
      }
      _results[job.serverId!] = result;
      final finished =
          row['completed_at'] ?? row['arrived_at'] ?? row['failed_at'];
      if (sameDay(parseWib(finished as String), nowWib())) done.add(job);
    }
    openCount = jobs.length;
    jobs.addAll(done);
    for (final item in rows(inventory['items'])) {
      stock[(carriedStock(_route), _name(item))] = item['recorded_qty'] as int;
      productIds[_name(item)] = _product(item)['id'] as String;
    }
    for (final store in stores) {
      storeIds[store['name'] as String] = store['id'] as String;
    }
    history = _byDay([
      for (final row in activities)
        (parseWib(row['created_at'] as String), _activity(row)),
    ]);
  }

  final String _route;
  final _latest = <String, SalesJob>{};
  final _results = <String, SalesActivity>{};
  final productIds = <String, String>{};
  final storeIds = <String, String>{};
  @override
  final jobs = <SalesJob>[];
  @override
  final int completedCount, taskCount;
  @override
  int openCount = 0;
  @override
  final stock = <(String, String), int>{};
  @override
  List<(String, List<SalesActivity>)> history = const [];
  @override
  List<SalesActivity> get recent => [
    for (final (_, entries) in history) ...entries,
  ];
  @override
  SalesJob? get next => openCount == 0 ? null : jobs.first;
  @override
  List<String> get stockLocations => [carriedStock(_route), ...storeIds.keys];
  @override
  List<String> get visitStores => storeIds.keys.toList();
  @override
  SalesJob latest(SalesJob job) => _latest[job.serverId] ?? job;
  @override
  SalesActivity? resultOf(SalesJob job) => _results[job.serverId];

  static SalesActivity _activity(Json row) {
    final text = row['description'] as String;
    final cut = text.indexOf(' · ');
    final time = parseWib(row['created_at'] as String);
    final code = row['code'] as String?;
    return SalesActivity(
      cut < 0 ? text : text.substring(0, cut),
      [?code, clock(time)].join(' · '),
      row['title'] as String,
      [?code, stamp(time)].join(' · '),
      row['title'] as String,
      cut < 0 ? row['title'] as String : text.substring(cut + 3),
      'Dicatat oleh ${(row['actor'] as Json?)?['name'] ?? 'sistem'}.',
    );
  }
}

SupervisorReport supervisorReport(Json row, String carried) {
  final items = rows(row['items']);
  final store = row['store'] as Json?;
  final report = SupervisorReport(
    row['code'] as String,
    store == null ? carried : store['name'] as String,
    items.length == 1 ? _name(items.single) : '${items.length} produk',
    items.length == 1 ? items.single['recorded_qty'] as int : null,
    _sum(items, 'actual_qty'),
    row['note'] as String? ?? '',
    reporter: (row['reporter'] as Json)['name'] as String,
    time: stamp(parseWib(row['observed_at'] as String)),
    serverId: row['id'] as String,
    photoPositions: [
      for (final photo in rows(row['photos'])) photo['position'] as int,
    ],
    items: [
      for (final item in items)
        (
          product: _name(item),
          expected: item['recorded_qty'] as int,
          actual: item['actual_qty'] as int,
        ),
    ],
  );
  report.status = switch (row['status']) {
    'validated' => ReportStatus.validated,
    'revision_requested' => ReportStatus.returned,
    _ => ReportStatus.pending,
  };
  report.reason = row['review_note'] as String? ?? '';
  return report;
}

/// Laporan yang diminta diperbaiki, kecuali lokasi dan produknya sudah dilaporkan ulang.
List<SupervisorReport> reportsToRevise(List<Json> reports, String carried) {
  final seen = <Object?>{};
  final result = <SupervisorReport>[];
  for (final row in reports) {
    final place = (row['store'] as Json?)?['id'];
    final keys = {
      for (final item in rows(row['items'])) (place, _product(item)['id']),
    };
    if (row['status'] == 'revision_requested' && !keys.any(seen.contains)) {
      result.add(supervisorReport(row, carried));
    }
    seen.addAll(keys);
  }
  return result;
}

class ApiSupervisorState implements SupervisorView {
  ApiSupervisorState.reports(this.reports)
    : total = 0,
      openRequests = 0,
      returnUnits = 0,
      updatedLabel = '',
      analysisLabel = '';

  ApiSupervisorState({
    required Json dashboard,
    required Json stock,
    required Json sales,
    required List<Json> reports,
    required List<Json> proposals,
    required List<Json> runs,
    required List<Json> activities,
    required String area,
  }) : reports = [
         for (final waiting in const [true, false])
           for (final row in reports)
             if ((row['status'] == 'pending') == waiting)
               supervisorReport(
                 row,
                 'Stok bawaan ${(row['reporter'] as Json)['name']}',
               ),
       ],
       total = stock['total_units'] as int,
       openRequests = dashboard['open_requests'] as int,
       returnUnits = dashboard['scheduled_return_units'] as int,
       updatedLabel =
           'Terakhir diperbarui ${stamp(parseWib(stock['updated_at'] as String))}',
       analysisLabel = runs.isEmpty
           ? 'Belum ada analisis · $area'
           : 'Analisis ${stamp(parseWib(runs.first['created_at'] as String))} · $area' {
    final warehouse = stock['warehouse'] as Json;
    final stores = rows(stock['stores']), team = rows(stock['sales']);
    locations = [
      StockLocation(
        StockPlace.warehouse,
        warehouse['name'] as String,
        '${_sum(rows(warehouse['items']), 'reserved')} unit sudah dipesan untuk tugas',
        warehouse['total_units'] as int,
      ),
      StockLocation(
        StockPlace.sales,
        'Tim Sales',
        'Stok dibawa ${team.length} sales',
        _sum(team, 'total_units'),
      ),
      StockLocation(
        StockPlace.stores,
        'Toko mitra',
        'Stok tercatat di ${stores.length} toko',
        _sum(stores, 'total_units'),
      ),
    ];
    alerts = [
      for (final row in rows(stock['needs_attention']))
        StockAlert(
          (row['store'] as Json)['name'] as String,
          row['stock_status'] == 'empty' ? 'Stok habis' : 'Stok rendah',
          '${_name(row)} tersisa ${row['recorded_qty']} unit. Batas minimum ${row['reorder_point']} unit.',
        ),
    ];
    fieldTasks = [for (final row in rows(sales['recent'])) _fieldTask(row)];
    for (final row in proposals) {
      final plan = _plan(row, warehouse['name'] as String);
      _plans[plan.serverId!] = plan;
      if (plan.status == PlanStatus.pending || plan.needsRevision) {
        openPlans.add(plan);
      }
    }
    final byReport = {for (final report in this.reports) report.id: report};
    final byPlan = {for (final plan in _plans.values) plan.id: plan};
    auditGroups = _byDay([
      for (final row in activities)
        (
          parseWib(row['created_at'] as String),
          AuditEntry(
            [row['title'], ?row['code']].join(' · '),
            '${row['description']}${row['actor'] == null ? '' : '\nOleh ${(row['actor'] as Json)['name']}.'}',
            plan: byPlan[row['code']],
            report: byReport[row['code']],
            time: clock(parseWib(row['created_at'] as String)),
          ),
        ),
    ]);
    final last = runs.firstOrNull;
    calculating = const {'queued', 'running'}.contains(last?['status']);
    // Rencana yang masih terbuka tetap harus bisa ditinjau walau analisis terakhir gagal.
    calculationFailed = last?['status'] == 'failed' && openPlans.isEmpty;
    failureMessage = last?['error_message'] as String?;
    findings = [
      if (last != null)
        for (final row in rows(last['findings']))
          PlanFinding(
            row['title'] as String,
            '${(row['store'] as Json)['name']} · ${row['recommendation']}',
            switch (row['type']) {
              'redistribution' => FindingKind.redistribution,
              'return_ready' => FindingKind.retur,
              _ => FindingKind.lowStock,
            },
          ),
    ];
  }

  final _plans = <String, DistributionPlan>{};
  @override
  final List<SupervisorReport> reports;
  @override
  final openPlans = <DistributionPlan>[];
  @override
  final int total, openRequests, returnUnits;
  @override
  final String updatedLabel, analysisLabel;
  @override
  List<StockLocation> locations = const [];
  @override
  List<StockAlert> alerts = const [];
  @override
  List<FieldTask> fieldTasks = const [];
  @override
  List<(String, List<AuditEntry>)> auditGroups = const [];
  @override
  List<PlanFinding> findings = const [];
  @override
  bool calculating = false, calculationFailed = false;
  @override
  String? failureMessage;
  @override
  TokoOrder? get failedOrder => null;
  @override
  DistributionPlan? get pending =>
      openPlans.where((plan) => plan.status == PlanStatus.pending).firstOrNull;
  @override
  int get pendingReports =>
      reports.where((report) => report.status == ReportStatus.pending).length;
  @override
  DistributionPlan latest(DistributionPlan plan) =>
      _plans[plan.serverId] ?? plan;

  @override
  bool isStale(DistributionPlan plan) => plan.blockers.isNotEmpty;

  static DistributionPlan _plan(Json row, String warehouse) {
    final code = row['code'] as String;
    final plan = DistributionPlan(
      code,
      row['revision'] as int,
      [
        for (final (index, task) in rows(row['tasks']).indexed)
          _job(
            task,
            id: '$code-${'${index + 1}'.padLeft(2, '0')}',
            planId: code,
            warehouse: warehouse,
            quantity: 'qty',
          ),
      ],
      route: (row['route'] as Json)['name'] as String,
      date: fullDate(DateTime.parse(row['plan_date'] as String)),
      serverId: row['id'] as String,
      needsRevision: row['status'] == 'needs_revision',
      blockers: [...?(row['blockers'] as List?)?.cast<String>()],
    );
    plan.status = switch (row['status']) {
      'pending_approval' => PlanStatus.pending,
      'approved' || 'executed' => PlanStatus.approved,
      'needs_revision' => PlanStatus.replanning,
      _ => PlanStatus.rejected,
    };
    plan.reason = row['decision_note'] as String? ?? '';
    return plan;
  }

  static FieldTask _fieldTask(Json row) {
    final store = (row['store'] as Json)['name'];
    final label = switch (row['type']) {
      'transfer' => 'Realokasi',
      'return_pickup' => 'Ambil retur',
      'visit' => 'Kunjungan',
      _ => 'Kirim',
    };
    final start = row['scheduled_start'] as String?;
    return FieldTask(
      (row['sales'] as Json)['name'] as String,
      '$label · $store',
      switch (row['status']) {
        'assigned' =>
          '${sameDay(parseWib(start!), nowWib()) ? '' : '${shortDate(parseWib(start))} · '}${clock(parseWib(start))}–${clock(parseWib(row['scheduled_end'] as String))}',
        'shipped' => 'Diantar',
        'arrived' => 'Diserahkan',
        'received' => 'Diterima',
        'received_with_discrepancy' => 'Ada selisih',
        'picked_up' => 'Diambil',
        'failed' => 'Gagal',
        _ => 'Selesai',
      },
    );
  }
}
