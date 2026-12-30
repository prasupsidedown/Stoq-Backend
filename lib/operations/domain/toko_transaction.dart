enum TokoKind {
  request('Permintaan'),
  stock('Laporan stok'),
  receipt('Penerimaan'),
  retur('Retur');

  const TokoKind(this.label);
  final String label;
}

class TokoEntry {
  const TokoEntry(
    this.kind,
    this.id,
    this.summary,
    this.status, [
    this.note = '',
  ]);

  final TokoKind kind;
  final String id, summary, status, note;
  String get title => '${kind.label} $id';
  bool get pending => const {
    'Menunggu persetujuan',
    'Dalam pengiriman',
    'Dalam peninjauan',
    'Pengambilan dijadwalkan',
    'Menunggu penerimaan',
    'Ada selisih',
    'Pengiriman dijadwalkan',
    'Menunggu validasi',
    'Perlu diperbaiki',
  }.contains(status);
}

typedef ReturnItem = (String product, String shipment);

class TokoOrder {
  TokoOrder(
    this.entry,
    this.product,
    this.units, {
    this.shipmentId,
    this.handedOver,
    this.receipt,
    this.serverId,
    this._sent,
  });

  TokoEntry entry;
  final String product;
  final int units;
  String? shipmentId;
  int? handedOver;
  TokoEntry? receipt;
  final String? serverId;
  final Map<String, int>? _sent;

  /// Barang yang diserahkan sales, per produk.
  Map<String, int> get sent => _sent ?? {product: handedOver ?? 0};
  bool get receivable => _sent == null
      ? (handedOver ?? 0) > 0
      : entry.status == 'Menunggu penerimaan';
  bool get retur => entry.kind == TokoKind.retur;
  bool get waiting =>
      entry.status == (retur ? 'Dalam peninjauan' : 'Menunggu persetujuan');
}

typedef TokoInput = ({ReturnItem item, int amount, int second, String note});
