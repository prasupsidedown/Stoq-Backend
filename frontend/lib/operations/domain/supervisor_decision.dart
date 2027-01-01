import 'sales_activity.dart';

enum PlanStatus { pending, approved, replanning, rejected }

enum ReportStatus { pending, validated, returned }

typedef ReportItem = ({String product, int? expected, int actual});

class SupervisorReport {
  SupervisorReport(
    this.id,
    this.location,
    this.product,
    this.expected,
    this.actual,
    this.note, {
    this.photos = const [],
    this.reporter = '',
    this.time,
    this.serverId,
    this._items,
    this.photoPositions = const [],
  });

  final String id, location, product, reporter;
  final List<int> photoPositions;
  final String? time, serverId;
  final List<ReportItem>? _items;
  final int? expected;
  int actual;
  String note;
  List<SalesPhoto> photos;
  ReportStatus status = ReportStatus.pending;
  String reason = '';
  String get reference => '$id · $location';
  List<ReportItem> get items =>
      _items ?? [(product: product, expected: expected, actual: actual)];
}

class PlanFinding {
  const PlanFinding(this.title, this.detail, this.kind);
  final String title, detail;
  final FindingKind kind;
}

enum FindingKind { lowStock, redistribution, retur }

class DistributionPlan {
  DistributionPlan(
    this.id,
    this.revision,
    this.jobs, {
    this.route = '',
    this.date = '',
    this.serverId,
    this.needsRevision = false,
    this.blockers = const [],
  });

  final String id, route, date;
  final String? serverId;

  /// Server menahan rencana ini sampai disusun ulang atau ditolak.
  final bool needsRevision;

  /// Alasan dari server mengapa rencana yang menunggu tidak bisa disetujui lagi.
  final List<String> blockers;
  final int revision;
  final List<SalesJob> jobs;
  PlanStatus status = PlanStatus.pending;
  String reason = '';
}

class AuditEntry {
  const AuditEntry(
    this.title,
    this.detail, {
    this.plan,
    this.report,
    this.history = false,
    this.time,
  });

  final String title, detail;
  final DistributionPlan? plan;
  final SupervisorReport? report;
  final bool history;
  final String? time;
}
