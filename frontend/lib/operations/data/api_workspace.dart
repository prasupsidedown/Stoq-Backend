import 'dart:async';

import '../../demo_role.dart';
import '../application/operations.dart';
import '../application/workspace.dart';
import '../domain/sales_activity.dart';
import '../domain/supervisor_decision.dart';
import '../domain/toko_transaction.dart';
import '../domain/wib.dart';
import 'api_client.dart';
import 'api_mapper.dart';

/// Sesi satu pengguna di server STOQ.
class ApiWorkspace implements Workspace {
  ApiWorkspace(this._client, Json user)
    : role = switch (user['role']) {
        'store' => DemoRole.toko,
        'sales' => DemoRole.sales,
        _ => DemoRole.supervisor,
      },
      _user = user {
    operations = ApiOperations(
      _client,
      role: role,
      storeId: (user['store'] as Json?)?['id'] as String?,
      route: _route,
      area: _area,
      warehouse: _organization['warehouse_name'] as String,
    );
  }

  static Future<ApiWorkspace> login(
    ApiClient client,
    String email,
    String password,
  ) async => ApiWorkspace(client, await client.login(email, password));

  final ApiClient _client;
  final Json _user;
  final DemoRole role;
  @override
  late final ApiOperations operations;

  Json get _organization => _user['organization'] as Json;
  String get _area => 'Area ${_organization['area']}';
  String get _route =>
      (_user['route'] as Json?)?['name'] as String? ?? 'Tanpa rute';

  @override
  WorkspaceInfo get info {
    final now = nowWib();
    final greeting =
        'Selamat ${now.hour < 11
            ? 'pagi'
            : now.hour < 15
            ? 'siang'
            : now.hour < 18
            ? 'sore'
            : 'malam'}';
    final store = (_user['store'] as Json?)?['name'] as String? ?? 'Mitra Toko';
    return WorkspaceInfo(
      demo: false,
      date: dayDate(now),
      area: _area,
      route: _route,
      warehouse: _organization['warehouse_name'] as String,
      storeRole: store,
      storeGreeting: '$greeting, $store!',
      salesRole: 'Sales · $_route',
      salesGreeting: '$greeting, ${_user['name']}',
      photoLimitMb: 2,
    );
  }

  @override
  DateTime? get loadedAt => operations.loadedAt;
  @override
  Future<void> load() => operations.load();
  @override
  Future<void> close() => _client.logout();
}

class ApiOperations implements Operations {
  ApiOperations(
    this._client, {
    required this.role,
    required this.storeId,
    required this.route,
    required this.area,
    required this.warehouse,
    this.pollEvery = const Duration(seconds: 2),
  }) : sales = ApiSalesState.empty(route);

  final ApiClient _client;
  final DemoRole role;
  final String? storeId;
  final String route, area, warehouse;
  final Duration pollEvery;

  DateTime? loadedAt;
  Future<void>? _loading, _analysis;
  bool _analyzing = false;
  final _keys = <String, String>{};
  final _assignments = <String, Json>{};
  final _storeProducts = <String, Map<String, String>>{};
  final _photos = <String, List<SalesPhoto>>{};

  @override
  ApiTokoState toko = ApiTokoState(
    inventory: const {'store': <String, dynamic>{}, 'items': <Json>[]},
    requests: const [],
    returns: const [],
    assignments: const [],
    reports: const [],
  );
  @override
  ApiSalesState sales;
  @override
  ApiSupervisorState supervisor = ApiSupervisorState.reports(const []);

  /// Agent memilih sendiri permintaan yang direncanakan.
  @override
  TokoOrder? get waitingOrder => null;

  Future<void> load() =>
      _loading ??= _load().whenComplete(() => _loading = null);

  Future<void> _load() async {
    final [Object main, ...rest] = await Future.wait<Object>([
      for (final path in switch (role) {
        DemoRole.toko => [
          '/stores/$storeId/inventory',
          '/assignments',
          '/requests',
          '/returns',
          '/stock-reports',
        ],
        DemoRole.sales => [
          '/sales/me/dashboard',
          '/assignments',
          '/sales/me/inventory',
          '/activities',
          '/stores',
          '/stock-reports',
        ],
        DemoRole.supervisor => [
          '/supervisor/dashboard',
          '/supervisor/stock',
          '/supervisor/sales',
          '/stock-reports',
          '/proposals',
          '/agent/runs',
          '/activities',
        ],
      })
        _client.fetch(path),
    ]);
    final first = main as Json;
    switch (role) {
      case DemoRole.toko:
        _remember(rows(rest[0]));
        toko = ApiTokoState(
          inventory: first,
          assignments: rows(rest[0]),
          requests: rows(rest[1]),
          returns: rows(rest[2]),
          reports: rows(rest[3]),
        );
      case DemoRole.sales:
        _remember(rows(rest[0]));
        sales = ApiSalesState(
          dashboard: first,
          assignments: rows(rest[0]),
          inventory: rest[1] as Json,
          activities: rows(rest[2]),
          stores: rows(rest[3]),
          warehouse: warehouse,
          route: route,
        );
        supervisor = ApiSupervisorState.reports(
          reportsToRevise(rows(rest[4]), carriedStock(route)),
        );
      case DemoRole.supervisor:
        supervisor = ApiSupervisorState(
          dashboard: first,
          stock: rest[0] as Json,
          sales: rest[1] as Json,
          reports: rows(rest[2]),
          proposals: rows(rest[3]),
          runs: rows(rest[4]),
          activities: rows(rest[5]),
          area: area,
        );
        // Server belum tentu mencatat analisis yang baru saja diminta.
        if (_analyzing) supervisor.calculating = true;
        sales = ApiSalesState.progress(first['tasks_today'] as Json, route);
    }
    loadedAt = DateTime.now();
  }

  void _remember(List<Json> assignments) => _assignments.addEntries([
    for (final row in assignments) MapEntry(row['id'] as String, row),
  ]);

  /// Pemuatan yang sudah berjalan bisa membawa data sebelum perubahan, jadi tidak dipakai.
  Future<void> _loadAgain() async {
    try {
      await _loading;
    } on OperationException {
      // Dicoba lagi di bawah.
    }
    await load();
  }

  /// Data sudah tersimpan; kegagalan memuat ulang tidak boleh terlihat seperti gagal simpan.
  Future<void> _reload() async {
    try {
      await _loadAgain();
    } on OperationException {
      // Layar memuat ulang saat tab dibuka lagi.
    }
  }

  /// Kunci dipakai ulang bila jawaban sebelumnya tidak sampai, supaya data tidak dobel.
  Future<Json> _create(String path, Json body) async {
    final attempt = '$path $body';
    final key = _keys[attempt] ??= newKey();
    try {
      final result = await _client.post(path, body: body, key: key);
      _keys.remove(attempt);
      return result;
    } on ApiException catch (error) {
      if (!error.uncertain && !error.sessionEnded) _keys.remove(attempt);
      rethrow;
    }
  }

  static String? _text(String value) => value.trim().isEmpty ? null : value;

  Json _count(String assignmentId, List<int> counts, String note) => {
    'items': [
      for (final (index, item) in rows(
        _assignments[assignmentId]!['items'],
      ).indexed)
        {'product_id': (item['product'] as Json)['id'], 'qty': counts[index]},
    ],
    'note': _text(note),
  };

  @override
  Future<TokoEntry?> saveToko(
    TokoKind kind,
    TokoInput input, {
    TokoOrder? order,
    List<int> counts = const [],
  }) async {
    final (product, shipment) = input.item;
    final productId = toko.productIds[product];
    final TokoEntry entry;
    switch (kind) {
      case TokoKind.request:
        entry = ApiTokoState.requestEntry(
          await _create('/requests', {
            'items': [
              {'product_id': productId, 'qty': input.amount},
            ],
            'note': _text(input.note),
          }),
        );
      case TokoKind.stock:
        entry = ApiTokoState.stockEntry(
          await _create('/stock-reports', {
            'items': [
              {'product_id': productId, 'actual_qty': input.amount},
            ],
          }),
        );
      case TokoKind.retur:
        final reason = switch (input.note) {
          'Kemasan rusak' => 'damaged_packaging',
          'Kedaluwarsa' => 'expired',
          _ => 'other',
        };
        entry = ApiTokoState.returnEntry(
          await _create('/returns', {
            'product_id': productId,
            'qty': input.amount,
            'reason': reason,
            'reason_note': reason == 'other' ? input.note : null,
            'assignment_id': toko.shipmentIds[shipment],
          }),
        );
      case TokoKind.receipt:
        final id = order!.serverId!;
        entry = ApiTokoState.receiptEntry(
          await _client.post(
            '/assignments/$id/receive',
            body: _count(id, counts, input.note),
          ),
        );
    }
    await _reload();
    return entry;
  }

  @override
  Future<SalesActivity?> recordVisit(
    String store,
    String result,
    String time,
    String note, {
    DateTime? at,
  }) async {
    final visit = await _create('/visits', {
      'store_id': sales.storeIds[store],
      'visited_at': (at ?? DateTime.now()).toUtc().toIso8601String(),
      'result': result,
      'note': _text(note),
    });
    await _reload();
    return visitActivity(visit);
  }

  @override
  FutureOr<Map<String, int?>> stockAt(String location) {
    final id = sales.storeIds[location];
    if (id == null) {
      _storeProducts[location] = sales.productIds;
      return {
        for (final product in sales.productIds.keys)
          product: sales.stock[(location, product)],
      };
    }
    return _client.fetch('/stores/$id/inventory').then((inventory) {
      final items = rows((inventory as Json)['items']);
      _storeProducts[location] = {
        for (final item in items)
          (item['product'] as Json)['name'] as String:
              (item['product'] as Json)['id'] as String,
      };
      return {
        for (final item in items)
          (item['product'] as Json)['name'] as String:
              item['recorded_qty'] as int,
      };
    });
  }

  @override
  Future<SalesActivity?> submitStock(
    String location,
    String product,
    int units,
    String note,
    List<SalesPhoto> photos, {
    SupervisorReport? revision,
  }) async {
    if (_storeProducts[location] == null) await stockAt(location);
    final productId = _storeProducts[location]?[product];
    if (productId == null) {
      throw OperationException('$product tidak tercatat di $location.');
    }
    final report = await _create('/stock-reports', {
      'store_id': ?sales.storeIds[location],
      'items': [
        {'product_id': productId, 'actual_qty': units},
      ],
      'note': _text(note),
    });
    final failed = <String>[];
    for (final (index, photo) in photos.indexed) {
      try {
        await _client.putBytes(
          '/stock-reports/${report['id']}/photos/${index + 1}',
          photo.bytes,
        );
      } on OperationException catch (error) {
        failed.add('${photo.name}: ${error.message}');
      }
    }
    await _reload();
    final sent = photos.length - failed.length;
    return reportActivity(
      report,
      location,
      extra: [
        if (sent > 0) '$sent foto terkirim.',
        if (failed.isNotEmpty)
          'Foto yang gagal terkirim:\n${failed.join('\n')}',
      ].join('\n'),
    );
  }

  @override
  Future<bool> startJob(SalesJob job) async {
    await _client.post('/assignments/${job.serverId}/ship');
    await _reload();
    return true;
  }

  /// Tidak ada barang yang berpindah berarti tugasnya gagal, dengan catatan sebagai alasan.
  @override
  Future<SalesActivity?> recordJob(
    SalesJob job,
    List<int> counts,
    String note,
  ) async {
    final id = job.serverId!;
    final failed = counts.every((count) => count == 0);
    final action = failed ? 'fail' : (job.pickupJob ? 'pickup' : 'deliver');
    final row = await _client.post(
      '/assignments/$id/$action',
      body: failed ? {'reason': note} : _count(id, counts, note),
    );
    await _reload();
    return jobResult(row, job);
  }

  @override
  Future<List<SalesPhoto>> photosOf(SupervisorReport report) async {
    final id = report.serverId!;
    if (_photos[id] case final cached?) return cached;
    return _photos[id] = await Future.wait([
      for (final position in report.photoPositions)
        _client
            .bytes('/stock-reports/$id/photos/$position')
            .then((bytes) => SalesPhoto('Foto $position', bytes)),
    ]);
  }

  @override
  Future<bool> decideReport(
    SupervisorReport report,
    bool validate,
    String reason,
  ) => _decide('/stock-reports/${report.serverId}/review', {
    'decision': validate ? 'validate' : 'request_revision',
    'note': _text(reason),
  });

  @override
  Future<bool> decidePlan(
    DistributionPlan plan,
    PlanStatus action,
    String reason,
  ) => _decide(
    '/proposals/${plan.serverId}/${switch (action) {
      PlanStatus.approved => 'approve',
      PlanStatus.replanning => 'request-revision',
      _ => 'reject',
    }}',
    {
      'revision': plan.revision,
      if (action != PlanStatus.approved) 'note': reason,
    },
  );

  /// Penolakan server biasanya berarti datanya berubah, jadi layar ikut diperbarui.
  Future<bool> _decide(String path, Json body) async {
    try {
      await _client.post(path, body: body);
    } on ApiException catch (error) {
      if (!error.sessionEnded) await _reload();
      rethrow;
    }
    await _reload();
    return true;
  }

  /// Jalankan analisis agent, atau ikuti yang sedang berjalan, sampai selesai.
  @override
  Future<void> recalculatePlan({
    DistributionPlan? replacing,
    TokoOrder? order,
  }) => _analysis ??= _analyze().whenComplete(() => _analysis = null);

  Future<void> _analyze() async {
    _analyzing = supervisor.calculating = true;
    try {
      if (!await _running()) {
        await _client.post('/agent/runs', body: const <String, dynamic>{});
      }
      final deadline = DateTime.now().add(const Duration(minutes: 5));
      while (DateTime.now().isBefore(deadline)) {
        await Future<void>.delayed(pollEvery);
        if (!await _running()) break;
      }
      _analyzing = false;
      await _loadAgain();
    } on OperationException catch (error) {
      _analyzing = false;
      supervisor
        ..calculating = false
        ..calculationFailed = true
        ..failureMessage = error.message;
      if (error.sessionEnded) rethrow;
    }
  }

  Future<bool> _running() async => rows(
    await _client.fetch('/agent/runs'),
  ).any((run) => const {'queued', 'running'}.contains(run['status']));
}
