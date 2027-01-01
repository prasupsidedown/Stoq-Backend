import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:stoq/demo_role.dart';
import 'package:stoq/operations/data/api_client.dart';
import 'package:stoq/operations/data/api_workspace.dart';
import 'package:stoq/presentation/dashboard_screen.dart';

const _reason = 'Kebutuhan Keripik di Toko Melati berubah menjadi 17 unit.';

http.Response _json(Object body, [int status = 200]) => http.Response.bytes(
  utf8.encode(jsonEncode(body)),
  status,
  headers: {'content-type': 'application/json'},
);

/// Server tiruan dengan satu rencana yang bisa menjadi usang.
class _Server {
  var blockers = <String>[];
  var status = 'pending_approval';

  Future<http.Response> call(http.Request request) async =>
      switch (request.url.path) {
        '/auth/login' => _json({
          'access_token': 'a',
          'refresh_token': 'r',
          'expires_in': 3600,
          'user': {
            'id': 'u1',
            'name': 'Supervisor Demo',
            'email': 'spv@stoq.example',
            'role': 'supervisor',
            'organization': {
              'id': 'o1',
              'name': 'STOQ',
              'area': 'Sidoarjo',
              'warehouse_name': 'Gudang Sidoarjo',
            },
            'store': null,
            'route': null,
          },
        }),
        '/supervisor/dashboard' => _json({
          'open_requests': 0,
          'scheduled_return_units': 0,
          'tasks_today': {'done': 0, 'total': 0},
        }),
        '/supervisor/stock' => _json({
          'total_units': 10,
          'updated_at': '2027-01-01T01:00:00Z',
          'warehouse': {
            'name': 'Gudang Sidoarjo',
            'total_units': 10,
            'items': <Object>[],
          },
          'sales': <Object>[],
          'stores': <Object>[],
          'needs_attention': <Object>[],
        }),
        '/supervisor/sales' => _json({'recent': <Object>[]}),
        '/proposals' => _json([
          {
            'id': 'p1',
            'code': 'AI-001',
            'revision': 1,
            'status': status,
            'route': {'id': 'r1', 'name': 'Rute Utara'},
            'plan_date': '2027-01-02',
            'tasks': <Object>[],
            'decision_note': null,
            'blockers': blockers,
          },
        ]),
        '/proposals/p1/approve' => () {
          status = 'needs_revision';
          return _json({
            'error': {
              'code': 'PROPOSAL_OUTDATED',
              'message': _reason,
              'details': null,
            },
          }, 409);
        }(),
        _ => _json(const <Object>[]),
      };
}

Future<void> _review(WidgetTester tester, _Server server) async {
  await tester.binding.setSurfaceSize(const Size(402, 1400));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  final workspace = await ApiWorkspace.login(
    ApiClient('http://server.test', client: MockClient(server.call)),
    'spv@stoq.example',
    'uji',
  );
  await tester.pumpWidget(
    MaterialApp(
      home: DashboardScreen(role: DemoRole.supervisor, workspace: workspace),
    ),
  );
  await tester.pumpAndSettle();
  await _tap(tester, 'AI Agent');
  await _tap(tester, 'Buka pengajuan AI Agent');
}

Future<void> _tap(WidgetTester tester, String label) async {
  await tester.ensureVisible(find.text(label).last);
  await tester.tap(find.text(label).last);
  await tester.pumpAndSettle();
}

VoidCallback? _button(WidgetTester tester, String label) => tester
    .widget<FilledButton>(find.widgetWithText(FilledButton, label))
    .onPressed;

void main() {
  testWidgets('rencana usang diperingatkan sebelum disetujui', (tester) async {
    final server = _Server();
    await _review(tester, server);
    // Stok berubah setelah daftar rencana dimuat.
    server.blockers = [_reason];
    await _tap(tester, 'Tinjau keputusan');
    expect(find.text('Data berubah sejak rencana dibuat'), findsOneWidget);
    expect(find.text(_reason), findsOneWidget);
    expect(_button(tester, 'Setujui rencana'), isNull);
    expect(_button(tester, 'Minta AI susun ulang'), isNotNull);
    expect(_button(tester, 'Tolak rencana'), isNotNull);
    expect(find.text('Muat rencana terbaru'), findsNothing);
  });

  testWidgets('layar mengikuti penolakan server tanpa dibuka ulang', (
    tester,
  ) async {
    await _review(tester, _Server());
    await _tap(tester, 'Tinjau keputusan');
    expect(find.text('Menunggu'), findsOneWidget);
    await _tap(tester, 'Setujui rencana');
    await _tap(tester, 'Konfirmasi persetujuan');
    expect(find.text('Menunggu'), findsNothing);
    expect(find.text('Setujui rencana'), findsNothing);
    expect(find.textContaining('harus disusun ulang'), findsOneWidget);
  });
}
