import 'package:flutter_test/flutter_test.dart';
import 'package:stoq/operations/data/demo_seed.dart';
import 'package:stoq/operations/domain/products.dart';
import 'package:stoq/operations/domain/supervisor_decision.dart';
import 'package:stoq/operations/domain/toko_transaction.dart';

void main() {
  test(
    'The same plan and receipt cannot publish tasks or add stock twice',
    () async {
      final ops = createDemoOperations(planDelay: Duration.zero);
      final before = ops.toko.stock[coffee];
      ops.saveToko(TokoKind.request, (
        item: (coffee, ''),
        amount: 5,
        second: 0,
        note: '',
      ));
      final order = ops.waitingOrder!;
      await ops.recalculatePlan(
        replacing: ops.supervisor.pending,
        order: order,
      );
      final plan = ops.supervisor.pending!;
      expect(ops.decidePlan(plan, PlanStatus.approved, ''), isTrue);
      expect(ops.decidePlan(plan, PlanStatus.approved, ''), isFalse);
      final job = ops.sales.jobs.singleWhere((job) => job.planId == plan.id);
      expect(order.shipmentId, isNot(job.id));
      expect(ops.toko.stock[coffee], before);

      final beforeHandover = ops.supervisor.stockRevision;
      final beforeAudit = ops.supervisor.audit.length;
      for (final counts in [
        <int>[],
        [6],
        [-1],
        [4, 1],
      ]) {
        expect(ops.recordJob(job, counts, 'Selisih.'), isNull);
      }
      expect(ops.recordJob(job, [4], '  '), isNull);
      expect(order.handedOver, isNull);
      expect(ops.sales.recent, isEmpty);
      expect(ops.supervisor.stockRevision, beforeHandover);
      expect(ops.supervisor.audit.length, beforeAudit);
      final handover = ops.recordJob(job, [4], 'Satu unit kurang.');
      expect(handover, isNotNull);
      expect(ops.recordJob(job, [5], ''), same(handover));
      expect(order.handedOver, 4);
      final missingReason = (
        item: (coffee, ''),
        amount: 3,
        second: 0,
        note: '',
      );
      expect(
        ops.saveToko(TokoKind.receipt, missingReason, order: order),
        isNull,
      );
      final input = (
        item: (coffee, ''),
        amount: 3,
        second: 0,
        note: 'Satu unit kurang.',
      );
      final receipt = ops.saveToko(TokoKind.receipt, input, order: order);
      expect(receipt?.status, 'Ada selisih');
      expect(
        ops.saveToko(TokoKind.receipt, input, order: order),
        same(receipt),
      );
      expect(ops.toko.stock[coffee], before! + 3);
    },
  );

  test('A verified warehouse report makes an old plan stale', () {
    final ops = createDemoOperations();
    final plan = ops.supervisor.pending!;
    ops.submitStock('Gudang distributor', coffee, 2, '', const []);
    final report = ops.supervisor.reports.first;
    expect(ops.decideReport(report, true, ''), isTrue);
    expect(ops.decidePlan(plan, PlanStatus.approved, ''), isFalse);
    expect(ops.sales.jobs.where((job) => job.planId == plan.id), isEmpty);
  });

  test(
    'Requests with stock can be planned while an older request waits',
    () async {
      final ops = createDemoOperations(planDelay: Duration.zero);
      final waiting = ops.saveToko(TokoKind.request, (
        item: ('Teh Melati 250 ml', ''),
        amount: 1,
        second: 0,
        note: '',
      ))!;
      final eligible = ops.saveToko(TokoKind.request, (
        item: (coffee, ''),
        amount: 5,
        second: 0,
        note: '',
      ))!;
      final selected = ops.waitingOrder!;
      expect(selected.entry.id, eligible.id);
      await ops.recalculatePlan(
        replacing: ops.supervisor.pending,
        order: selected,
      );
      final plan = ops.supervisor.pending!;
      expect(plan.jobs.single.order, same(selected));
      expect(ops.decidePlan(plan, PlanStatus.approved, ''), isTrue);
      expect(
        ops.toko.requests.singleWhere((entry) => entry.id == waiting.id).status,
        'Menunggu persetujuan',
      );
      expect(ops.waitingOrder?.entry.id, waiting.id);
    },
  );

  test('Receipt, return and stock limits apply before any state changes', () {
    final ops = createDemoOperations();
    final total = ops.toko.totalStock;
    final history = ops.toko.history.length;
    final quota = ops.toko.returnable[(coffee, '#0241')];
    expect(
      ops.saveToko(TokoKind.receipt, (
        item: (tea, '#0248'),
        amount: 11,
        second: 6,
        note: '',
      )),
      isNull,
    );
    expect(
      ops.saveToko(TokoKind.receipt, (
        item: (tea, '#0248'),
        amount: 9,
        second: 6,
        note: ' ',
      )),
      isNull,
    );
    expect(
      ops.saveToko(TokoKind.retur, (
        item: (coffee, '#0241'),
        amount: quota! + 1,
        second: 0,
        note: 'Kemasan rusak',
      )),
      isNull,
    );
    expect(
      ops.saveToko(TokoKind.stock, (
        item: (coffee, ''),
        amount: -1,
        second: 0,
        note: '',
      )),
      isNull,
    );
    expect(
      ops.saveToko(TokoKind.request, (
        item: (coffee, ''),
        amount: 0,
        second: 0,
        note: '',
      )),
      isNull,
    );
    expect(ops.toko.receipt, isNull);
    expect(ops.toko.totalStock, total);
    expect(ops.toko.history.length, history);
    expect(ops.toko.returnable[(coffee, '#0241')], quota);
  });

  test('A report cannot be decided or revised from another workspace', () {
    final source = createDemoOperations();
    final other = createDemoOperations();
    source.submitStock('Gudang distributor', coffee, 2, '', const []);
    final report = source.supervisor.reports.first;
    final revision = other.supervisor.stockRevision;
    final audit = other.supervisor.audit.length;
    expect(other.decideReport(report, true, ''), isFalse);
    expect(report.status, ReportStatus.pending);
    expect(source.decideReport(report, false, 'Cek ulang.'), isTrue);
    expect(
      other.submitStock(
        report.location,
        report.product,
        4,
        '',
        const [],
        revision: report,
      ),
      isNull,
    );
    expect(report.status, ReportStatus.returned);
    expect(report.actual, 2);
    expect(other.supervisor.stockRevision, revision);
    expect(other.supervisor.audit.length, audit);
    expect(other.sales.recent, isEmpty);
  });
}
