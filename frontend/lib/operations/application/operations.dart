import 'dart:async';

import '../domain/monitoring.dart';
import '../domain/sales_activity.dart';
import '../domain/supervisor_decision.dart';
import '../domain/toko_transaction.dart';

/// Kegagalan yang pesannya boleh ditampilkan apa adanya ke pengguna.
class OperationException implements Exception {
  const OperationException(this.message, {this.sessionEnded = false});

  final String message;
  final bool sessionEnded;

  @override
  String toString() => message;
}

/// Tindakan yang tersedia untuk layar. Demo menjawab langsung, server menjawab lewat Future.
abstract interface class Operations {
  TokoView get toko;
  SalesView get sales;
  SupervisorView get supervisor;

  /// Pengajuan toko yang belum direncanakan. Selalu kosong bila AI memilihnya sendiri.
  TokoOrder? get waitingOrder;

  FutureOr<TokoEntry?> saveToko(
    TokoKind kind,
    TokoInput input, {
    TokoOrder? order,
    List<int> counts = const [],
  });
  FutureOr<SalesActivity?> recordVisit(
    String store,
    String result,
    String time,
    String note, {
    DateTime? at,
  });

  /// Produk di satu lokasi beserta jumlah tercatatnya.
  FutureOr<Map<String, int?>> stockAt(String location);
  FutureOr<SalesActivity?> submitStock(
    String location,
    String product,
    int units,
    String note,
    List<SalesPhoto> photos, {
    SupervisorReport? revision,
  });
  FutureOr<bool> startJob(SalesJob job);
  FutureOr<SalesActivity?> recordJob(
    SalesJob job,
    List<int> counts,
    String note,
  );
  FutureOr<List<SalesPhoto>> photosOf(SupervisorReport report);
  FutureOr<bool> decideReport(
    SupervisorReport report,
    bool validate,
    String reason,
  );
  FutureOr<bool> decidePlan(
    DistributionPlan plan,
    PlanStatus action,
    String reason,
  );
  Future<void> recalculatePlan({DistributionPlan? replacing, TokoOrder? order});
}

abstract interface class TokoView {
  Map<String, int> get stock;
  Map<ReturnItem, int> get returnable;
  Map<String, int> get manifest;
  Iterable<String> get catalog;
  List<TokoEntry> get requests;
  List<TokoEntry> get history;
  List<TokoOrder> get orders;
  TokoEntry? get receipt;
  int get totalStock;
  int get lowStock;
  int get activeRequests;
  bool isLow(String product);
}

abstract interface class SalesView {
  List<SalesJob> get jobs;
  SalesJob? get next;
  int get completedCount;
  int get taskCount;
  int get openCount;
  List<SalesActivity> get recent;
  List<(String, List<SalesActivity>)> get history;
  Map<(String, String), int> get stock;
  List<String> get stockLocations;
  List<String> get visitStores;

  /// Keadaan terbaru tugas yang mungkin dibuka dari halaman lama.
  SalesJob latest(SalesJob job);
  SalesActivity? resultOf(SalesJob job);
}

abstract interface class SupervisorView {
  List<DistributionPlan> get openPlans;
  DistributionPlan? get pending;
  List<SupervisorReport> get reports;
  int get pendingReports;
  bool get calculating;
  bool get calculationFailed;
  String? get failureMessage;
  TokoOrder? get failedOrder;
  String get analysisLabel;
  List<PlanFinding> get findings;
  int get total;
  int get openRequests;
  int get returnUnits;
  String get updatedLabel;
  List<StockLocation> get locations;
  List<StockAlert> get alerts;
  List<FieldTask> get fieldTasks;
  List<(String, List<AuditEntry>)> get auditGroups;
  DistributionPlan latest(DistributionPlan plan);
  bool isStale(DistributionPlan plan);
}
