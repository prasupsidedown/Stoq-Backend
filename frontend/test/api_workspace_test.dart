import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:stoq/LoginScreen.dart';
import 'package:stoq/operations/application/operations.dart';
import 'package:stoq/operations/data/api_client.dart';
import 'package:stoq/operations/data/api_workspace.dart';
import 'package:stoq/operations/domain/toko_transaction.dart';

const _server = 'http://server.test';
const _product = {
  'id': 'p1',
  'sku': 'KRP-01',
  'name': 'Keripik',
  'unit': 'pcs',
};
const _store = {
  'id': 's1',
  'name': 'Toko Melati',
  'address': 'Jl. Contoh No. 1',
  'route': null,
};
const _user = {
  'id': 'u1',
  'name': 'Toko Melati',
  'email': 'toko@stoq.example',
  'role': 'store',
  'organization': {
    'id': 'o1',
    'name': 'STOQ',
    'area': 'Sidoarjo',
    'warehouse_name': 'Gudang Sidoarjo',
  },
  'store': {'id': 's1', 'name': 'Toko Melati'},
  'route': {'id': 'r1', 'name': 'Rute Utara'},
};

/// Server tiruan: menyimpan permintaan toko dan memeriksa token yang sedang berlaku.
class _Server {
  final requests = <Map<String, Object?>>[];
  final keys = <String?>[];
  final counted = <Object?>[];
  int refreshes = 0, token = 1;
  bool offlineOnce = false, refreshDenied = false;
  String shipment = 'arrived';

  http.Client get client => MockClient((request) async {
    final path = request.url.path;
    if (path == '/auth/login') {
      final body = jsonDecode(request.body) as Map;
      return body['password'] == 'uji'
          ? _json(_session)
          : _error(401, 'INVALID_CREDENTIALS', 'Email atau password salah.');
    }
    if (path == '/auth/refresh') {
      refreshes++;
      if (refreshDenied) {
        return _error(401, 'UNAUTHENTICATED', 'Sesi tidak valid.');
      }
      token++;
      return _json(_session);
    }
    if (request.headers['Authorization'] != 'Bearer token-$token') {
      return _error(401, 'UNAUTHENTICATED', 'Sesi tidak valid.');
    }
    if (request.method == 'POST' && path == '/requests') {
      keys.add(request.headers['Idempotency-Key']);
      final item = ((jsonDecode(request.body) as Map)['items'] as List).single;
      final row = {
        'id': 'q${requests.length + 1}',
        'code': 'REQ-00${requests.length + 1}',
        'store': _store,
        'status': 'submitted',
        'is_partial': false,
        'note': null,
        'rejection_reason': null,
        'items': [
          {
            'product': _product,
            'requested_qty': (item as Map)['qty'],
            'allocated_qty': 0,
            'received_qty': 0,
          },
        ],
        'created_at': '2026-12-30T01:00:00Z',
      };
      if (offlineOnce) {
        offlineOnce = false;
        throw http.ClientException('putus');
      }
      requests.insert(0, row);
      return _json(row);
    }
    if (path == '/assignments/a1/receive') {
      counted.add(jsonDecode(request.body));
      shipment = 'received_with_discrepancy';
      return _json(_assignment);
    }
    return switch (path) {
      '/stores/s1/inventory' => _json({
        'store': _store,
        'items': [
          {
            'product': _product,
            'recorded_qty': 4,
            'reorder_point': 5,
            'target_stock': 20,
            'stock_status': 'low',
          },
        ],
      }),
      '/requests' => _json(requests),
      '/assignments' => _json([_assignment]),
      _ => _json(const []),
    };
  });

  Map<String, Object?> get _session => {
    'access_token': 'token-$token',
    'refresh_token': 'refresh-$token',
    'expires_in': 3600,
    'user': _user,
  };

  Map<String, Object?> get _assignment => {
    'id': 'a1',
    'code': 'KIR-001',
    'type': 'delivery',
    'proposal_code': 'AI-001',
    'source_store': null,
    'destination_store': _store,
    'sales': {'id': 'x', 'name': 'Sales Demo 1'},
    'status': shipment,
    'scheduled_start': '2026-12-30T02:00:00Z',
    'scheduled_end': '2026-12-30T04:00:00Z',
    'total_units': 16,
    'items': [
      {
        'product': _product,
        'planned_qty': 16,
        'shipped_qty': 16,
        'handled_qty': 16,
        'received_qty': shipment == 'arrived' ? null : 15,
      },
    ],
    'arrived_at': '2026-12-30T03:00:00Z',
    'completed_at': shipment == 'arrived' ? null : '2026-12-30T03:30:00Z',
    'failure_reason': null,
    'sales_note': null,
    'receiver_note': shipment == 'arrived' ? null : 'Satu rusak',
  };
}

http.Response _json(Object body) => http.Response.bytes(
  utf8.encode(jsonEncode(body)),
  200,
  headers: {'content-type': 'application/json'},
);
http.Response _error(int status, String code, String message) => http.Response(
  jsonEncode({
    'error': {'code': code, 'message': message, 'details': null},
  }),
  status,
);

Future<ApiWorkspace> _login(_Server server) => ApiWorkspace.login(
  ApiClient(_server, client: server.client),
  'toko@stoq.example',
  'uji',
);

const _input = (item: ('Keripik', ''), amount: 7, second: 0, note: '');

void main() {
  test('token kedaluwarsa diperbarui sekali untuk semua permintaan', () async {
    final server = _Server();
    final workspace = await _login(server);
    server.token = 5;
    await workspace.load();
    expect(server.refreshes, 1);
    expect(workspace.operations.toko.stock, {'Keripik': 4});
    expect(workspace.operations.toko.isLow('Keripik'), isTrue);
  });

  test('sesi yang tidak bisa diperpanjang dinyatakan berakhir', () async {
    final server = _Server()..refreshDenied = true;
    final workspace = await _login(server);
    server.token = 5;
    await expectLater(
      workspace.load(),
      throwsA(
        isA<OperationException>().having((e) => e.sessionEnded, 'ended', true),
      ),
    );
  });

  test('kirim ulang setelah putus memakai kunci yang sama', () async {
    final server = _Server()..offlineOnce = true;
    final operations = (await _login(server)).operations;
    await operations.load();
    Future<TokoEntry?> send() => operations.saveToko(TokoKind.request, _input);

    await expectLater(send(), throwsA(isA<ApiException>()));
    expect((await send())?.id, '#REQ-001');
    expect((await send())?.id, '#REQ-002');
    expect(server.keys[0], server.keys[1]);
    expect(server.keys[1], isNot(server.keys[2]));
    expect(
      server.keys[0],
      matches(RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab]')),
    );
  });

  test(
    'data setelah menyimpan tidak diambil dari pemuatan yang lebih lama',
    () async {
      final server = _Server();
      final operations = (await _login(server)).operations;
      final save = operations.saveToko(TokoKind.request, _input);
      final older = operations.load();
      await save;
      await older;
      expect(operations.toko.requests, hasLength(1));
    },
  );

  testWidgets('kartu akun demo mengisi email dan kata sandi', (tester) async {
    await tester.binding.setSurfaceSize(const Size(402, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      const MaterialApp(
        home: LoginScreen(serverUrl: _server, serverPassword: 'uji'),
      ),
    );
    String field(int index) => tester
        .widgetList<EditableText>(find.byType(EditableText))
        .elementAt(index)
        .controller
        .text;
    expect(field(1), isEmpty);

    // Supervisor sudah terpilih sejak awal, tetapi menekannya tetap harus mengisi.
    for (final (card, email) in [
      ('Demo Supervisor', 'spv@stoq.example'),
      ('Demo Sales', 'sales@stoq.example'),
      ('Demo Toko', 'toko@stoq.example'),
    ]) {
      await tester.ensureVisible(find.text(card));
      await tester.tap(find.text(card));
      await tester.pump();
      expect((field(0), field(1)), (email, 'uji'));
    }
    expect(
      tester
          .widgetList<EditableText>(find.byType(EditableText))
          .last
          .obscureText,
      isTrue,
    );
  });

  testWidgets('server yang baru bangun ditunggu sampai login selesai', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(402, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final server = _Server();
    final paths = <String>[];
    Future<void>? waking;
    final sleepy = MockClient((request) async {
      paths.add(request.url.path);
      await (waking ??= Future.delayed(const Duration(seconds: 60)));
      final copy = http.Request(request.method, request.url)
        ..headers.addAll(request.headers)
        ..bodyBytes = request.bodyBytes;
      return http.Response.fromStream(await server.client.send(copy));
    });
    const notice = 'Menyiapkan server';

    await http.runWithClient(() async {
      await tester.pumpWidget(
        const MaterialApp(
          home: LoginScreen(serverUrl: _server, serverPassword: 'uji'),
        ),
      );
      expect(paths, ['/health']);
      await tester.ensureVisible(find.text('Demo Toko'));
      await tester.tap(find.text('Demo Toko'));
      await tester.pump();
      await tester.ensureVisible(find.text('Masuk'));
      await tester.tap(find.text('Masuk'));
      await tester.pump(const Duration(seconds: 1));
      expect(find.textContaining(notice), findsNothing);
      await tester.pump(const Duration(seconds: 5));
      expect(find.textContaining(notice), findsOneWidget);
      await tester.pump(const Duration(seconds: 55));
      await tester.pumpAndSettle();
      expect(find.textContaining('Toko Melati!'), findsOneWidget);
      expect(find.text('4 unit'), findsOneWidget);
    }, () => sleepy);
  });

  testWidgets('koneksi putus dan 502 saat server bangun dicoba ulang', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(402, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final server = _Server();
    // Urutan yang teramati di Render: putus, 502 berupa HTML, lalu normal.
    final failures = <Object>['putus', 'putus', 502, 502];
    final waking = MockClient((request) async {
      if (failures.isNotEmpty) {
        final failure = failures.removeAt(0);
        if (failure is int) return http.Response('<html></html>', failure);
        throw http.ClientException('$failure');
      }
      if (request.url.path == '/health') return _json({'status': 'ok'});
      final copy = http.Request(request.method, request.url)
        ..headers.addAll(request.headers)
        ..bodyBytes = request.bodyBytes;
      return http.Response.fromStream(await server.client.send(copy));
    });

    await http.runWithClient(() async {
      await tester.pumpWidget(
        const MaterialApp(
          home: LoginScreen(serverUrl: _server, serverPassword: 'uji'),
        ),
      );
      await tester.ensureVisible(find.text('Demo Toko'));
      await tester.tap(find.text('Demo Toko'));
      await tester.pump();
      await tester.ensureVisible(find.text('Masuk'));
      await tester.tap(find.text('Masuk'));
      for (var i = 0; i < 10; i++) {
        await tester.pump(const Duration(seconds: 1));
      }
      await tester.pumpAndSettle();
      expect(failures, isEmpty);
      expect(find.textContaining('Toko Melati!'), findsOneWidget);
      expect(find.text('4 unit'), findsOneWidget);
    }, () => waking);
  });

  testWidgets('perangkat offline tetap mendapat pesan yang jelas', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(402, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await http.runWithClient(() async {
      await tester.pumpWidget(
        const MaterialApp(
          home: LoginScreen(serverUrl: _server, serverPassword: 'uji'),
        ),
      );
      await tester.ensureVisible(find.text('Demo Toko'));
      await tester.tap(find.text('Demo Toko'));
      await tester.pump();
      await tester.ensureVisible(find.text('Masuk'));
      await tester.tap(find.text('Masuk'));
      for (var i = 0; i < 18; i++) {
        await tester.pump(const Duration(seconds: 1));
      }
      expect(find.textContaining('Tidak bisa terhubung'), findsOneWidget);
      expect(find.text('Coba lagi'), findsOneWidget);
    }, () => MockClient((_) async => throw http.ClientException('offline')));
  });

  testWidgets('toko masuk, meminta barang, dan mencatat penerimaan', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(402, 1400));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final server = _Server();
    Future<void> tap(String text) async {
      await tester.pump();
      final target = find.text(text).last;
      await tester.ensureVisible(target);
      await tester.tap(target);
      await tester.pumpAndSettle();
    }

    await http.runWithClient(() async {
      await tester.pumpWidget(
        const MaterialApp(home: LoginScreen(serverUrl: _server)),
      );
      await tap('Masuk');
      expect(find.text('Masukkan password.'), findsOneWidget);

      await tap('Demo Toko');
      await tester.enterText(find.byType(TextFormField).last, 'salah');
      await tap('Masuk');
      expect(find.text('Email atau kata sandi tidak cocok.'), findsOneWidget);

      await tester.enterText(find.byType(TextFormField).last, 'uji');
      await tap('Masuk');
      expect(find.textContaining('Toko Melati!'), findsOneWidget);
      expect(find.text('4 unit'), findsOneWidget);
      expect(find.text('Data demo'), findsNothing);

      server.offlineOnce = true;
      await tap('Minta barang');
      await tester.enterText(find.byType(TextFormField).first, '7');
      await tap('Kirim permintaan');
      expect(find.textContaining('Tidak bisa terhubung'), findsOneWidget);
      expect(find.text('7'), findsOneWidget);
      ScaffoldMessenger.of(
        tester.element(find.byType(Scaffold).last),
      ).clearSnackBars();
      await tester.pumpAndSettle();
      await tap('Kirim permintaan');
      expect(find.text('Permintaan Terkirim'), findsOneWidget);
      expect(server.requests, hasLength(1));

      await tap('Kembali ke beranda');
      await tap('Pengiriman #KIR-001');
      await tester.enterText(find.byType(TextFormField).first, '15');
      await tap('Konfirmasi penerimaan');
      expect(
        find.text('Isi alasan untuk selisih 1 unit Keripik.'),
        findsOneWidget,
      );
      await tester.enterText(find.byType(TextFormField).last, 'Satu rusak');
      await tap('Konfirmasi penerimaan');
      await tap('Catat penerimaan');
      expect(find.text('Penerimaan Tercatat'), findsOneWidget);
      expect(server.counted.single, {
        'items': [
          {'product_id': 'p1', 'qty': 15},
        ],
        'note': 'Satu rusak',
      });
    }, () => server.client);
  });
}
