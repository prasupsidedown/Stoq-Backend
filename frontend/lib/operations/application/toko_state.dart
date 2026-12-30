part of 'stock_operations.dart';

class TokoState implements TokoView {
  TokoState({
    required Map<String, int> stock,
    required Map<ReturnItem, int> returnable,
    required List<TokoEntry> requests,
    required List<TokoEntry> history,
    required this.manifest,
  }) : _stock = Map.of(stock),
       _returnable = Map.of(returnable),
       _requests = List.of(requests),
       _history = List.of(history);

  final Map<String, int> _stock;
  final Map<ReturnItem, int> _returnable;
  final List<TokoEntry> _requests, _history;
  @override
  final Map<String, int> manifest;
  @override
  late final stock = UnmodifiableMapView(_stock);
  @override
  late final returnable = UnmodifiableMapView(_returnable);
  @override
  late final requests = UnmodifiableListView(_requests);
  @override
  late final history = UnmodifiableListView(_history);
  @override
  late final orders = UnmodifiableListView(_orders);
  @override
  TokoEntry? get receipt => _receipt;
  @override
  Iterable<String> get catalog => {..._stock.keys, coffee, tea};

  int _nextRequest = 13;
  int _nextReturn = 4;
  int _nextStock = 1;
  int _nextShipment = 249;
  final _orders = <TokoOrder>[];
  TokoEntry? _receipt;

  @override
  int get totalStock => _stock.values.fold(0, (sum, count) => sum + count);
  @override
  bool isLow(String product) => (_stock[product] ?? 0) < 10;
  @override
  int get lowStock => _stock.keys.where(isLow).length;
  @override
  int get activeRequests => _requests.where((entry) => entry.pending).length;

  void _updateOrder(TokoOrder order, String status, {String? note}) {
    final old = order.entry;
    final entry = TokoEntry(
      old.kind,
      old.id,
      old.summary,
      status,
      note ?? old.note,
    );
    final index = _requests.indexOf(old);
    if (index >= 0) _requests[index] = entry;
    _history[_history.indexOf(old)] = entry;
    order.entry = entry;
  }

  void _assign(TokoOrder order) {
    if (!order.retur) {
      order.shipmentId = '#${(_nextShipment++).toString().padLeft(4, '0')}';
    }
    _updateOrder(
      order,
      order.retur ? 'Pengambilan dijadwalkan' : 'Dalam pengiriman',
    );
  }

  TokoEntry? _save(TokoKind kind, TokoInput input, {TokoOrder? order}) {
    if (order != null) {
      if (kind != TokoKind.receipt || !_orders.contains(order)) return null;
      if (order.receipt != null) return order.receipt;
      final handed = order.handedOver;
      final id = order.shipmentId;
      if (id == null ||
          handed == null ||
          handed <= 0 ||
          input.amount < 0 ||
          input.amount > handed ||
          (input.amount != handed && input.note.trim().isEmpty)) {
        return null;
      }
      final status = input.amount == handed ? 'Diterima' : 'Ada selisih';
      final entry = TokoEntry(
        kind,
        id,
        '${input.amount} unit diterima',
        status,
        '${order.product}: ${input.amount} dari $handed unit. ${order.entry.id}.${input.note.isEmpty ? '' : '\nAlasan: ${input.note}'}',
      );
      _stock.update(
        order.product,
        (n) => n + input.amount,
        ifAbsent: () => input.amount,
      );
      _returnable[(order.product, id)] = input.amount;
      _updateOrder(
        order,
        status,
        note: '${order.entry.note}\nPengiriman $id · ${entry.summary}'.trim(),
      );
      _history.insert(0, entry);
      return order.receipt = entry;
    }
    if (kind == TokoKind.receipt && _receipt != null) return _receipt;
    final (product, shipment) = input.item;
    final valid = switch (kind) {
      TokoKind.request => product.trim().isNotEmpty && input.amount > 0,
      TokoKind.stock => _stock.containsKey(product) && input.amount >= 0,
      TokoKind.retur =>
        input.amount > 0 &&
            input.amount <= (_returnable[input.item] ?? 0) &&
            input.note.trim().isNotEmpty,
      TokoKind.receipt => _validManifestReceipt(input),
    };
    if (!valid) return null;
    final units = '${input.amount} unit';
    final entry = switch (kind) {
      TokoKind.request => TokoEntry(
        kind,
        _id('REQ', _nextRequest++),
        '$product · $units',
        'Menunggu persetujuan',
        input.note,
      ),
      TokoKind.stock => TokoEntry(
        kind,
        _id('STK', _nextStock++),
        '$product · $units',
        'Jumlah aktual tercatat',
        'Sebelumnya tercatat ${_stock[product]} unit.',
      ),
      TokoKind.receipt => TokoEntry(
        kind,
        '#0248',
        '${input.amount + input.second} unit diterima',
        input.note.isEmpty ? 'Diterima' : 'Ada selisih',
        '$tea: $units dari ${manifest[tea]} unit.\n$coffee: ${input.second} unit dari ${manifest[coffee]} unit.${input.note.isEmpty ? '' : '\nAlasan: ${input.note}'}',
      ),
      TokoKind.retur => TokoEntry(
        kind,
        _id('RET', _nextReturn++),
        '$product · $units',
        'Dalam peninjauan',
        'Pengiriman $shipment. Alasan: ${input.note}',
      ),
    };
    switch (kind) {
      case TokoKind.request:
        _requests.insert(0, entry);
        _orders.add(TokoOrder(entry, product, input.amount));
      case TokoKind.stock:
        _stock[product] = input.amount;
      case TokoKind.receipt:
        _receipt = entry;
        _stock.update(
          tea,
          (n) => n + input.amount,
          ifAbsent: () => input.amount,
        );
        _stock.update(
          coffee,
          (n) => n + input.second,
          ifAbsent: () => input.second,
        );
        _returnable[(tea, '#0248')] = input.amount;
        _returnable[(coffee, '#0248')] = input.second;
      case TokoKind.retur:
        _returnable[input.item] = _returnable[input.item]! - input.amount;
        _orders.add(TokoOrder(entry, product, input.amount));
    }
    _history.insert(0, entry);
    return entry;
  }

  bool _validManifestReceipt(TokoInput input) {
    final first = manifest[tea] ?? 0;
    final second = manifest[coffee] ?? 0;
    return input.amount >= 0 &&
        input.amount <= first &&
        input.second >= 0 &&
        input.second <= second &&
        ((input.amount == first && input.second == second) ||
            input.note.trim().isNotEmpty);
  }

  String _id(String prefix, int number) =>
      '#$prefix-${number.toString().padLeft(3, '0')}';
}
