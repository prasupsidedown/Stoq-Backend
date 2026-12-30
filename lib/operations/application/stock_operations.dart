import 'dart:collection';

import '../domain/monitoring.dart';
import '../domain/products.dart';
import '../domain/sales_activity.dart';
import '../domain/supervisor_decision.dart';
import '../domain/toko_transaction.dart';
import 'operations.dart';

part 'sales_state.dart';
part 'supervisor_state.dart';
part 'toko_state.dart';

class StockOperations implements Operations {
  StockOperations({
    required this.toko,
    required this.sales,
    required this.supervisor,
  });

  @override
  final TokoState toko;
  @override
  final SalesState sales;
  @override
  final SupervisorState supervisor;

  @override
  TokoOrder? get waitingOrder {
    final queue = toko.orders.where((order) => order.waiting);
    return queue
            .where(
              (order) =>
                  order.retur ||
                  (supervisor._stock[(warehouse, order.product)] ?? 0) >
                      _reservedFor(order.product),
            )
            .firstOrNull ??
        queue.firstOrNull;
  }

  int _reservedFor(String product) => sales.jobs
      .where(
        (job) =>
            job.order != null &&
            job.deliveryJob &&
            !sales.completed.containsKey(job),
      )
      .fold(0, (total, job) => total + (job.items[product] ?? 0));

  @override
  TokoEntry? saveToko(
    TokoKind kind,
    TokoInput input, {
    TokoOrder? order,
    List<int> counts = const [],
  }) => toko._save(kind, input, order: order);

  @override
  SalesActivity recordVisit(
    String store,
    String result,
    String time,
    String note, {
    DateTime? at,
  }) => sales._recordVisit(store, result, time, note);

  @override
  Map<String, int?> stockAt(String location) => {
    for (final product in const [tea, coffee])
      product: sales.stock[(location, product)],
  };

  @override
  bool startJob(SalesJob job) => true;

  @override
  List<SalesPhoto> photosOf(SupervisorReport report) => report.photos;

  @override
  SalesActivity? submitStock(
    String location,
    String product,
    int units,
    String note,
    List<SalesPhoto> photos, {
    SupervisorReport? revision,
  }) {
    final report = supervisor._submitStock(
      location,
      product,
      units,
      note,
      photos,
      revision: revision,
    );
    return report == null ? null : sales._recordStock(report);
  }

  @override
  bool decideReport(SupervisorReport report, bool validate, String reason) =>
      supervisor._decideReport(report, validate, reason);

  @override
  bool decidePlan(DistributionPlan plan, PlanStatus action, String reason) {
    if (!identical(plan, supervisor.pending) || plan.jobs.isEmpty) return false;
    final order = plan.jobs.first.order;
    if (order != null && (!toko.orders.contains(order) || !order.waiting)) {
      return false;
    }
    if (!supervisor._decidePlan(plan, action, reason)) return false;
    if (action == PlanStatus.approved) {
      sales._jobs.addAll(plan.jobs);
      if (order != null) toko._assign(order);
    } else if (action == PlanStatus.rejected && order != null) {
      toko._updateOrder(
        order,
        'Ditolak',
        note: '${order.entry.note}\nAlasan: $reason'.trim(),
      );
    }
    return true;
  }

  @override
  Future<void> recalculatePlan({
    DistributionPlan? replacing,
    TokoOrder? order,
  }) async {
    if (replacing != null && !identical(replacing, supervisor.pending)) return;
    final target = order ?? replacing?.jobs.first.order;
    if (target != null && !toko.orders.contains(target)) return;
    final reserved = target == null ? 0 : _reservedFor(target.product);
    await supervisor._recalculate(
      replacing: replacing,
      order: target,
      reserved: reserved,
    );
  }

  @override
  SalesActivity? recordJob(SalesJob job, List<int> counts, String note) {
    if (sales.completed[job] case final previous?) return previous;
    final order = job.order;
    if (!sales.jobs.contains(job) ||
        counts.length != job.items.length ||
        (order != null &&
            (!toko.orders.contains(order) || counts.length != 1))) {
      return null;
    }
    var differs = false;
    for (final (index, expected) in job.items.values.indexed) {
      final actual = counts[index];
      if (actual < 0 || actual > expected) return null;
      differs = differs || actual != expected;
    }
    if (differs && note.trim().isEmpty) return null;
    final activity = sales._recordJob(job, counts, note);
    if (order == null) return activity;
    final actual = counts.single;
    final detail =
        '${order.entry.note}\n${order.product}: $actual dari ${job.units} unit.${note.isEmpty ? '' : '\nCatatan: $note'}'
            .trim();
    if (order.retur) {
      toko._updateOrder(order, activity.status, note: detail);
    } else {
      order.handedOver = actual;
      toko._updateOrder(
        order,
        actual > 0 ? 'Menunggu penerimaan' : activity.status,
        note: detail,
      );
      final key = (warehouse, order.product);
      if (actual > 0) {
        supervisor._stock[key] = ((supervisor._stock[key] ?? 0) - actual).clamp(
          0,
          999999999,
        );
        supervisor._stockRevision++;
      }
    }
    supervisor._audit.insert(
      0,
      AuditEntry(
        '${activity.status} · ${job.id}',
        '${order.entry.id} · ${activity.summary} · ${order.product}',
      ),
    );
    return activity;
  }
}
