import 'dart:async';
import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../application/operations.dart';

typedef Json = Map<String, dynamic>;

/// Alamat API, diisi lewat `--dart-define=STOQ_API_URL=...`. Kosong berarti mode demo.
const apiUrl = String.fromEnvironment('STOQ_API_URL');

/// Kata sandi akun demo untuk mengisi form saat kartunya dipilih. Nilainya ikut ada di dalam
/// aplikasi hasil build, jadi hanya untuk akun demo dan tidak boleh ditulis di kode.
const demoPassword = String.fromEnvironment('STOQ_DEMO_PASSWORD');

class ApiException extends OperationException {
  const ApiException(
    super.message, {
    this.code = '',
    this.uncertain = false,
    super.sessionEnded,
  });

  final String code;

  /// Jawaban tidak diterima, jadi server mungkin sudah menyimpan datanya.
  final bool uncertain;
}

/// Klien HTTP untuk API STOQ. Token hanya disimpan di memori.
class ApiClient {
  ApiClient(
    String baseUrl, {
    http.Client? client,
    this.timeout = const Duration(seconds: 90),
  }) : _base = Uri.parse(
         baseUrl.endsWith('/')
             ? baseUrl.substring(0, baseUrl.length - 1)
             : baseUrl,
       ),
       _http = client ?? http.Client();

  final Uri _base;
  final http.Client _http;

  /// Harus lebih lama dari waktu bangun server gratis di Render, yaitu sekitar satu menit.
  final Duration timeout;
  String? _access, _refresh;
  Future<void>? _refreshing;

  /// Membangunkan server yang tidur. Kegagalannya diabaikan karena login akan melaporkannya.
  Future<void> wake() async {
    try {
      await _send('GET', '/health', null, null, null);
    } on ApiException {
      // Dilaporkan saat login.
    }
  }

  Future<Json> login(String email, String password) async {
    _access = _refresh = null;
    final body = {'email': email, 'password': password};
    Object? session;
    try {
      session = await _call('POST', '/auth/login', body);
    } on ApiException catch (error) {
      if (error.code != 'OFFLINE' && !_isGateway(error)) rethrow;
      await _untilReady();
      session = await _call('POST', '/auth/login', body);
    }
    _keep(session as Json);
    return session['user'] as Json;
  }

  /// Selama servernya bangun, Render bisa memutus koneksi atau menjawab 502 sebelum API siap.
  static bool _isGateway(ApiException error) =>
      const {'HTTP_502', 'HTTP_503', 'HTTP_504'}.contains(error.code);

  /// Menunggu paling lama sekitar satu menit, atau 16 detik bila perangkat memang offline.
  Future<void> _untilReady() async {
    for (var tries = 1, offline = 0; ; tries++) {
      await Future<void>.delayed(const Duration(seconds: 2));
      try {
        await _send('GET', '/health', null, null, null);
        return;
      } on ApiException catch (error) {
        if (error.code == 'OFFLINE') offline++;
        final waking = error.code == 'OFFLINE' || _isGateway(error);
        if (!waking || offline >= 8 || tries >= 30) rethrow;
      }
    }
  }

  /// Token dihapus dulu supaya sesi tetap berakhir walau server tidak terjangkau.
  Future<void> logout() async {
    final token = _access;
    _access = _refresh = null;
    if (token == null) return;
    try {
      await _send('POST', '/auth/logout', null, token, null);
    } on ApiException {
      // Refresh token kedaluwarsa sendiri di server.
    }
  }

  Future<Object> fetch(String path) async => (await _call('GET', path))!;

  Future<Json> post(String path, {Object? body, String? key}) async =>
      await _call('POST', path, body, key) as Json;

  Future<Json> putBytes(String path, Uint8List bytes) async =>
      await _call('PUT', path, bytes) as Json;

  Future<Uint8List> bytes(String path) async =>
      (await _authorized('GET', path)).bodyBytes;

  Future<Object?> _call(
    String method,
    String path, [
    Object? body,
    String? key,
  ]) async {
    final response = await _authorized(method, path, body, key);
    return response.bodyBytes.isEmpty
        ? null
        : jsonDecode(utf8.decode(response.bodyBytes));
  }

  Future<http.Response> _authorized(
    String method,
    String path, [
    Object? body,
    String? key,
  ]) async {
    final token = _access;
    try {
      return await _send(method, path, body, token, key);
    } on ApiException catch (error) {
      // Aman diulang: GET tidak mengubah data dan key mencegah pencatatan ganda.
      if (_isGateway(error) && (method == 'GET' || key != null)) {
        await _untilReady();
        return _send(method, path, body, token, key);
      }
      if (error.code != 'UNAUTHENTICATED' || token == null) rethrow;
      // Permintaan lain mungkin sudah memperbarui token ini.
      if (_access == token) {
        await (_refreshing ??= _renew().whenComplete(() => _refreshing = null));
      }
      return _send(method, path, body, _access, key);
    }
  }

  /// Refresh token hanya berlaku sekali, jadi tidak boleh dipakai bersamaan.
  Future<void> _renew() async {
    const ended = ApiException(
      'Sesi berakhir. Silakan masuk lagi.',
      code: 'SESSION_ENDED',
      sessionEnded: true,
    );
    final refresh = _refresh;
    if (refresh == null) throw ended;
    try {
      final response = await _send(
        'POST',
        '/auth/refresh',
        {'refresh_token': refresh},
        null,
        null,
      );
      _keep(jsonDecode(utf8.decode(response.bodyBytes)) as Json);
    } on ApiException catch (error) {
      if (error.code != 'UNAUTHENTICATED' && error.code != 'FORBIDDEN') {
        rethrow;
      }
      _access = _refresh = null;
      throw ended;
    }
  }

  void _keep(Json session) {
    _access = session['access_token'] as String;
    _refresh = session['refresh_token'] as String;
  }

  Future<http.Response> _send(
    String method,
    String path,
    Object? body,
    String? token,
    String? key,
  ) async {
    final request = http.Request(method, Uri.parse('$_base$path'));
    if (token != null) request.headers['Authorization'] = 'Bearer $token';
    if (key != null) request.headers['Idempotency-Key'] = key;
    if (body is Uint8List) {
      request.headers['Content-Type'] = 'application/octet-stream';
      request.bodyBytes = body;
    } else if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.bodyBytes = utf8.encode(jsonEncode(body));
    }
    final http.Response response;
    try {
      response = await _http
          .send(request)
          .then(http.Response.fromStream)
          .timeout(timeout);
    } on TimeoutException {
      throw const ApiException(
        'Server terlalu lama menjawab. Coba lagi.',
        code: 'TIMEOUT',
        uncertain: true,
      );
    } on http.ClientException {
      throw const ApiException(
        'Tidak bisa terhubung ke server. Periksa koneksi lalu coba lagi.',
        code: 'OFFLINE',
        uncertain: true,
      );
    }
    if (response.statusCode < 300) return response;
    throw _error(response);
  }

  static ApiException _error(http.Response response) {
    final uncertain = response.statusCode >= 500;
    try {
      final body = jsonDecode(utf8.decode(response.bodyBytes)) as Json;
      final error = body['error'] as Json;
      return ApiException(
        error['message'] as String,
        code: error['code'] as String,
        uncertain: uncertain,
      );
    } catch (_) {
      return ApiException(
        'Server menjawab dengan kesalahan ${response.statusCode}.',
        code: 'HTTP_${response.statusCode}',
        uncertain: uncertain,
      );
    }
  }
}

final _random = Random.secure();

/// UUID versi 4 untuk header Idempotency-Key.
String newKey() {
  final bytes = List.generate(16, (_) => _random.nextInt(256));
  bytes[6] = bytes[6] & 0x0f | 0x40;
  bytes[8] = bytes[8] & 0x3f | 0x80;
  final hex = [for (final b in bytes) b.toRadixString(16).padLeft(2, '0')];
  return [
    hex.sublist(0, 4),
    hex.sublist(4, 6),
    hex.sublist(6, 8),
    hex.sublist(8, 10),
    hex.sublist(10),
  ].map((part) => part.join()).join('-');
}
