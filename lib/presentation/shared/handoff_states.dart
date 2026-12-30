part of '../dashboard_screen.dart';

extension _HandoffLists on _DashboardScreenState {
  DemoListRead? _readFor(_Tab tab) =>
      switch ((widget.role, tab, _demo?.scenario)) {
        (DemoRole.toko, _Tab.boxes, DemoScenario.readFailure) => _demoRead,
        (DemoRole.sales, _Tab.tasks, DemoScenario.readFailure) => _demoRead,
        _ => null,
      };

  Future<void> _refreshDemoList(DemoListRead read) async {
    if (read.working) return;
    final pending = read.load();
    _updateDashboard(() {});
    await pending;
    if (mounted) _updateDashboard(() {});
  }

  Widget? _readAction(_Tab tab) {
    final read = _readFor(tab);
    if (read == null || read.working || read.attempts == 0) return null;
    final label = switch ((tab, read.failed)) {
      (_Tab.boxes, true) => 'Muat ulang stok',
      (_Tab.tasks, true) => 'Muat ulang penugasan',
      (_Tab.boxes, false) => 'Segarkan stok',
      _ => 'Segarkan penugasan',
    };
    return _action(label, () => _refreshDemoList(read), primary: read.failed);
  }

  List<Widget> _handoffList({
    required bool toko,
    required DemoListRead read,
    required List<Widget> Function(bool) content,
  }) {
    final name = toko ? 'stok toko' : 'penugasan';
    return [
      if (read.working) ...[
        _HandoffStateCard(
          'Memuat $name',
          toko
              ? 'Memeriksa jumlah terakhir yang tercatat untuk setiap produk.'
              : 'Mengambil daftar pengiriman dan retur untuk Rute Waru.',
          toko ? 'stoq-boxes' : 'stoq-clipboard',
          loading: true,
        ),
        _space,
      ] else if (read.failed) ...[
        _HandoffStateCard(
          toko ? 'Stok belum bisa dimuat' : 'Tugas belum bisa dimuat',
          read.hasCache
              ? 'Data terakhir pukul ${_handoffTime(read.lastSuccess!)} masih ditampilkan. Muat ulang sebelum memakai aksi terkait.'
              : 'Koneksi simulasi terputus. Muat ulang untuk melihat data terbaru.',
          toko ? 'stoq-boxes' : 'stoq-clipboard',
          failed: true,
        ),
        _space,
        if (!read.hasCache) ..._handoffShortcuts(toko),
      ],
      if (read.hasCache) ...content(read.status != DemoReadStatus.ready),
    ];
  }

  List<Widget> _handoffShortcuts(bool toko) => [
    const _SectionTitle('Akses cepat'),
    _smallSpace,
    _InfoRow(
      toko ? 'Daftar permintaan' : 'Laporan stok',
      toko ? 'stoq-request' : 'stoq-report',
      detail: toko
          ? 'Lihat status permintaan barang'
          : 'Periksa stok yang kamu bawa',
      onTap: toko ? () => _select(_Tab.request) : () => _goSalesTab(_Tab.boxes),
    ),
    _smallSpace,
    _InfoRow(
      toko ? 'Riwayat transaksi' : 'Riwayat aktivitas',
      'stoq-history',
      detail: toko
          ? 'Penerimaan dan retur sebelumnya'
          : 'Lihat hasil tugas sebelumnya',
      onTap: () => _select(_Tab.history),
    ),
  ];
}

String _handoffTime(DateTime time) =>
    '${time.hour.toString().padLeft(2, '0')}.${time.minute.toString().padLeft(2, '0')}';

class _HandoffStateCard extends StatelessWidget {
  const _HandoffStateCard(
    this.title,
    this.detail,
    this.icon, {
    this.failed = false,
    this.loading = false,
  });

  final String title, detail, icon;
  final bool failed, loading;

  @override
  Widget build(BuildContext context) => Semantics(
    liveRegion: true,
    child: StoqSurface(
      dark: true,
      padding: const EdgeInsets.all(16),
      radius: 22,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              DecoratedBox(
                decoration: BoxDecoration(
                  color: const Color(0x22FFFFFF),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: StoqIcon(
                    icon,
                    color: failed ? const Color(0xFFFFCF85) : stoqLime,
                  ),
                ),
              ),
              const Spacer(),
              if (failed)
                const Flexible(
                  child: Align(
                    alignment: Alignment.centerRight,
                    child: _Tag('Gagal', _redStatus),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 12),
          Text(title, style: _heading(18, color: Colors.white)),
          _smallSpace,
          Text(detail, style: _body(14, color: _navInk)),
          if (loading) ...[
            _space,
            const LinearProgressIndicator(
              color: stoqLime,
              backgroundColor: Color(0xFF43594F),
            ),
          ],
        ],
      ),
    ),
  );
}
