import '../application/stock_operations.dart';
import '../domain/products.dart';
import '../domain/sales_activity.dart';
import '../domain/supervisor_decision.dart';
import '../domain/toko_transaction.dart';

StockOperations createDemoOperations({
  bool empty = false,
  bool emptyReturnFilter = false,
  Duration planDelay = const Duration(milliseconds: 550),
}) => StockOperations(
  toko: TokoState(
    stock: empty
        ? const {}
        : {coffee: 8, 'Teh Melati 250 ml': 64, 'Air Mineral 600 ml': 176},
    returnable: {if (!empty) (coffee, '#0241'): 8},
    requests: empty
        ? const []
        : <TokoEntry>[
            _seedRequest,
            const TokoEntry(
              TokoKind.request,
              '#REQ-011',
              'Teh Melati 250 ml · 16 unit',
              'Dalam pengiriman',
            ),
            const TokoEntry(
              TokoKind.request,
              '#REQ-010',
              'Air Mineral 600 ml · 8 unit',
              'Selesai',
            ),
          ],
    history: empty
        ? const []
        : <TokoEntry>[
            _seedRequest,
            const TokoEntry(
              TokoKind.receipt,
              '#0241',
              '8 unit',
              'Diterima',
              '$coffee · 8 unit',
            ),
            if (!emptyReturnFilter)
              const TokoEntry(
                TokoKind.retur,
                '#RET-003',
                '$coffee · 2 unit',
                'Dalam peninjauan',
              ),
          ],
    manifest: const {tea: 10, coffee: 6},
  ),
  sales: SalesState(
    jobs: empty ? const [] : const [_deliveryTemplate, _pickupTemplate],
    hasSeedTasks: !empty,
  ),
  supervisor: SupervisorState(
    reports: [
      SupervisorReport(
        'LPR-021',
        immortalStore,
        bottledCoffee,
        12,
        4,
        'Delapan unit terjual sejak kunjungan sebelumnya. Stok fisik dihitung bersama penjaga toko.',
        reporter: 'Raka Pratama',
        time: '22 Des 2026, 08.15',
      ),
    ],
    audit: empty
        ? const []
        : <AuditEntry>[
            const AuditEntry(
              'Pengiriman selesai',
              'AI-021 · 12 unit diterima Toko Sejahtera. Dicatat oleh Raka Pratama.',
              history: true,
              time: '15.42',
            ),
            const AuditEntry(
              'Rencana disetujui',
              'AI-021 · Penugasan dikirim ke tim Sales oleh Supervisor.',
              history: true,
              time: '08.45',
            ),
          ],
    stock: <(String, String), int>{
      (warehouse, tea): 10,
      (warehouse, coffee): 6,
      (immortalStore, bottledCoffee): 12,
    },
    deliveryTemplate: _deliveryTemplate,
    pickupTemplate: _pickupTemplate,
    planDelay: planDelay,
    seedPlan: !empty,
  ),
);

const _seedRequest = TokoEntry(
  TokoKind.request,
  '#REQ-012',
  '$coffee · 24 unit',
  'Menunggu persetujuan',
);

const _deliveryTemplate = SalesJob(
  'KIR-024',
  'Pengiriman Barang',
  'Toko Immortal',
  'Jl. Raya Waru No. 24, Sidoarjo',
  '09.00–11.00',
  {tea: 10, coffee: 6},
);
const _pickupTemplate = SalesJob(
  'RTR-013',
  'Pengambilan Retur',
  'Toko Mexico',
  'Jl. Ahmad Yani No. 18, Sidoarjo',
  '13.00–15.00',
  {tea: 4},
  pickupJob: true,
  returnReason: 'Kemasan penyok',
);
