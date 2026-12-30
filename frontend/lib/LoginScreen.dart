// Nama file mengikuti nama yang diminta untuk layar ini.
// ignore_for_file: file_names

import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'operations/data/api_client.dart';
import 'operations/data/api_workspace.dart';
import 'operations/data/demo_workspace.dart';
import 'presentation/dashboard_screen.dart';
import 'demo_role.dart';
import 'stoq_surface.dart';

export 'demo_role.dart';

const loginAccent = stoqLime;
const _ink = Color(0xFF161814);
const _muted = stoqMuted;
const _glass = Color(0xB8FFFFFF);
const _outline = Colors.white;
const _selectedFill = Color(0xB8D4FB99);
const _green = Color(0xFF36551F);
const _danger = Color(0xFF852421);

class LoginScreen extends StatefulWidget {
  const LoginScreen({
    super.key,
    this.onLogin,
    this.onDemoSelected,
    this.serverUrl = apiUrl,
    this.serverPassword = demoPassword,
  });

  final void Function(String email, String password)? onLogin;
  final ValueChanged<DemoRole>? onDemoSelected;

  /// Kosong berarti mode demo tanpa server.
  final String serverUrl;

  /// Kosong berarti pengguna mengetik kata sandi sendiri.
  final String serverPassword;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController(text: DemoRole.supervisor.email);
  final _password = TextEditingController();
  var _workspace = DemoWorkspace();
  DemoRole _selectedRole = DemoRole.supervisor;
  bool _hidePassword = true;
  bool _credentialsRejected = false, _offline = false, _offlineUsed = false;
  bool _signingIn = false, _slow = false;
  Timer? _slowTimer;
  String? _serverError;

  bool get _online => widget.serverUrl.isNotEmpty;
  bool get _isDemo =>
      !_online &&
      widget.onLogin == null &&
      _email.text.trim() == _selectedRole.email;

  @override
  void initState() {
    super.initState();
    if (_online) unawaited(ApiClient(widget.serverUrl).wake());
  }

  @override
  void dispose() {
    _slowTimer?.cancel();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _signIn() async {
    setState(() {
      _signingIn = true;
      _offline = _slow = false;
    });
    _slowTimer = Timer(const Duration(seconds: 5), () {
      if (mounted) setState(() => _slow = true);
    });
    try {
      final workspace = await ApiWorkspace.login(
        ApiClient(widget.serverUrl),
        _email.text.trim(),
        _password.text,
      );
      if (!mounted) return unawaited(workspace.close());
      _password.clear();
      setState(() => _signingIn = false);
      Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (_) =>
              DashboardScreen(role: workspace.role, workspace: workspace),
        ),
      );
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _signingIn = false;
        _hidePassword = true;
        _credentialsRejected = error.code == 'INVALID_CREDENTIALS';
        _offline = !_credentialsRejected;
        _serverError = error.message;
      });
    } finally {
      _slowTimer?.cancel();
    }
  }

  void _submit() {
    if (_credentialsRejected || _signingIn) return;
    if (!_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    final onLogin = widget.onLogin;
    if (onLogin != null) {
      onLogin(_email.text.trim(), _password.text);
      return;
    }
    if (_online) {
      _signIn();
      return;
    }
    if (_isDemo) {
      if (_workspace.scenario == DemoScenario.badCredentials &&
          _password.text.isNotEmpty) {
        setState(() {
          _credentialsRejected = true;
          _hidePassword = true;
        });
        return;
      }
      if (_workspace.scenario == DemoScenario.loginOffline && !_offlineUsed) {
        setState(() {
          _offline = true;
          _offlineUsed = true;
        });
        return;
      }
      _password.clear();
      if (_offline) setState(() => _offline = false);
      final role = _selectedRole;
      Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (_) => DashboardScreen(role: role, workspace: _workspace),
        ),
      );
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Login belum terhubung. Pilih akun demo.')),
    );
  }

  Future<void> _chooseScenario() async {
    FocusScope.of(context).unfocus();
    final scenario = await showModalBottomSheet<DemoScenario>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const ListTile(
                title: Text('Skenario handoff'),
                subtitle: Text(
                  'Memilih skenario memulai ulang data sesi demo.',
                ),
              ),
              for (final scenario in DemoScenario.values)
                ListTile(
                  selected: scenario == _workspace.scenario,
                  title: Text(scenario.label),
                  subtitle: Text(scenario.description),
                  onTap: () => Navigator.pop(sheet, scenario),
                ),
            ],
          ),
        ),
      ),
    );
    if (!mounted || scenario == null) return;
    setState(() {
      _workspace = DemoWorkspace(scenario);
      _offline = _offlineUsed = _credentialsRejected = false;
      _password.clear();
      _hidePassword = true;
    });
  }

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.dark,
      child: Scaffold(
        body: StoqBackdrop(
          child: SafeArea(
            child: SingleChildScrollView(
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: EdgeInsets.fromLTRB(
                22,
                math.max(0.0, 64 - MediaQuery.paddingOf(context).top),
                22,
                19,
              ),
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 346),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const _Brand(),
                      const SizedBox(height: 24),
                      AutofillGroup(
                        onDisposeAction: AutofillContextAction.cancel,
                        child: Form(
                          key: _form,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              _fieldLabel('Email'),
                              TextFormField(
                                controller: _email,
                                onChanged: (_) => setState(
                                  () => _credentialsRejected = false,
                                ),
                                style: const TextStyle(
                                  fontSize: 16,
                                  letterSpacing: 0,
                                ),
                                decoration: _fieldDecoration('Email'),
                                keyboardType: TextInputType.emailAddress,
                                textInputAction: TextInputAction.next,
                                autofillHints: const [AutofillHints.username],
                                validator: (value) =>
                                    value == null ||
                                        !RegExp(
                                          r'^[^\s@]+@[^\s@]+\.[^\s@]+$',
                                        ).hasMatch(value.trim())
                                    ? 'Masukkan alamat email yang valid.'
                                    : null,
                              ),
                              const SizedBox(height: 20),
                              _fieldLabel('Password'),
                              TextFormField(
                                controller: _password,
                                onChanged: (_) {
                                  if (_credentialsRejected) {
                                    setState(
                                      () => _credentialsRejected = false,
                                    );
                                  }
                                },
                                style: const TextStyle(
                                  fontSize: 16,
                                  letterSpacing: 0,
                                ),
                                obscureText: _hidePassword,
                                autofillHints: const [AutofillHints.password],
                                textInputAction: TextInputAction.done,
                                onFieldSubmitted: (_) => _submit(),
                                validator: (value) =>
                                    !_isDemo && (value == null || value.isEmpty)
                                    ? 'Masukkan password.'
                                    : null,
                                decoration:
                                    _fieldDecoration(
                                      _isDemo
                                          ? 'Opsional untuk demo'
                                          : 'Masukkan password',
                                    ).copyWith(
                                      errorText: _credentialsRejected
                                          ? 'Email atau kata sandi tidak cocok.'
                                          : null,
                                      errorMaxLines: 3,
                                      errorStyle: const TextStyle(
                                        color: _danger,
                                        fontWeight: FontWeight.w600,
                                      ),
                                      suffixIcon: Padding(
                                        padding:
                                            const EdgeInsetsDirectional.only(
                                              end: 8,
                                            ),
                                        child: IconButton(
                                          tooltip: _hidePassword
                                              ? 'Lihat password'
                                              : 'Sembunyikan password',
                                          onPressed: () => setState(() {
                                            _hidePassword = !_hidePassword;
                                          }),
                                          icon: StoqIcon(
                                            _hidePassword
                                                ? 'stoq-login-eye'
                                                : 'eye-off',
                                          ),
                                        ),
                                      ),
                                    ),
                              ),
                              if (_offline) ...[
                                const SizedBox(height: 12),
                                Semantics(
                                  liveRegion: true,
                                  child: Text(
                                    _serverError ??
                                        'Tidak bisa terhubung. Periksa koneksi lalu coba lagi.',
                                    style: const TextStyle(
                                      color: _danger,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ),
                              ],
                              if (_signingIn && _slow) ...[
                                const SizedBox(height: 12),
                                Semantics(
                                  liveRegion: true,
                                  child: const Text(
                                    'Menyiapkan server. Ini bisa memakan waktu sekitar satu menit.',
                                    style: TextStyle(color: _green),
                                  ),
                                ),
                              ],
                              const SizedBox(height: 28),
                              FilledButton(
                                onPressed: _credentialsRejected || _signingIn
                                    ? null
                                    : _submit,
                                style: FilledButton.styleFrom(
                                  backgroundColor: loginAccent,
                                  foregroundColor: _ink,
                                  minimumSize: const Size.fromHeight(48),
                                  shape: RoundedRectangleBorder(
                                    borderRadius: BorderRadius.circular(16),
                                  ),
                                  textStyle: const TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                child: Text(
                                  _signingIn
                                      ? 'Sedang masuk…'
                                      : _offline
                                      ? 'Coba lagi'
                                      : 'Masuk',
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 26),
                      const Row(
                        children: [
                          Expanded(child: Divider(color: _outline)),
                          Flexible(
                            flex: 4,
                            child: Padding(
                              padding: EdgeInsets.symmetric(horizontal: 15),
                              child: Text(
                                'Atau coba akun demo',
                                textAlign: TextAlign.center,
                                style: TextStyle(color: _muted, fontSize: 14),
                              ),
                            ),
                          ),
                          Expanded(child: Divider(color: _outline)),
                        ],
                      ),
                      const SizedBox(height: 18),
                      for (final role in DemoRole.values)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 12),
                          child: _DemoCard(
                            role: role,
                            selected: role == _selectedRole,
                            onTap: () {
                              setState(() {
                                if (_selectedRole != role ||
                                    _email.text != role.email) {
                                  _email.text = role.email;
                                  _password.clear();
                                  _hidePassword = true;
                                }
                                if (_online &&
                                    widget.serverPassword.isNotEmpty) {
                                  _password.text = widget.serverPassword;
                                  _hidePassword = true;
                                }
                                _selectedRole = role;
                                _credentialsRejected = _offline = false;
                              });
                              widget.onDemoSelected?.call(role);
                            },
                          ),
                        ),
                      if (widget.onLogin == null && !_online)
                        TextButton(
                          onPressed: _chooseScenario,
                          style: TextButton.styleFrom(
                            foregroundColor: stoqInk,
                            minimumSize: const Size(48, 48),
                          ),
                          child: Text(
                            _workspace.scenario == DemoScenario.normal
                                ? 'Skenario handoff'
                                : 'Skenario handoff · ${_workspace.scenario.label}',
                            textAlign: TextAlign.center,
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

Widget _fieldLabel(String text) {
  return Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Text(
      text,
      style: const TextStyle(color: _ink, fontWeight: FontWeight.w600),
    ),
  );
}

InputDecoration _fieldDecoration(String hint) {
  final border = OutlineInputBorder(
    borderRadius: BorderRadius.circular(18),
    borderSide: const BorderSide(color: _outline),
  );
  return InputDecoration(
    hintText: hint,
    hintStyle: const TextStyle(color: _muted),
    filled: true,
    fillColor: _glass,
    constraints: const BoxConstraints(minHeight: 56),
    contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
    border: border,
    enabledBorder: border,
    errorBorder: border.copyWith(borderSide: const BorderSide(color: _danger)),
    focusedErrorBorder: border.copyWith(
      borderSide: const BorderSide(color: _danger, width: 2),
    ),
    focusedBorder: border.copyWith(
      borderSide: const BorderSide(color: _green, width: 2),
    ),
  );
}

class _Brand extends StatelessWidget {
  const _Brand();

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        const SizedBox(
          width: 80,
          height: 80,
          child: StoqSurface(
            dark: true,
            radius: 22,
            child: Center(
              child: Text(
                'S',
                style: TextStyle(
                  color: loginAccent,
                  fontSize: 36,
                  fontFamily: 'Montserrat',
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
        ),
        const SizedBox(height: 16),
        const Text(
          'Stoq',
          style: TextStyle(
            color: _ink,
            fontSize: 38,
            height: 46 / 38,
            fontFamily: 'Montserrat',
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 4),
        const Text(
          'Intelligent Distribution System',
          textAlign: TextAlign.center,
          style: TextStyle(color: _green, fontSize: 16),
        ),
      ],
    );
  }
}

class _DemoCard extends StatelessWidget {
  const _DemoCard({
    required this.role,
    required this.selected,
    required this.onTap,
  });

  final DemoRole role;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(selected ? 20 : 18),
      side: BorderSide(
        color: selected ? const Color(0xFF78A744) : _outline,
        width: selected ? 1.5 : 1,
      ),
    );

    return Semantics(
      selected: selected,
      child: Material(
        color: selected ? _selectedFill : _glass,
        surfaceTintColor: Colors.transparent,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          focusColor: const Color(0x5536551F),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                Container(
                  width: 48,
                  height: 48,
                  decoration: BoxDecoration(
                    color: const Color(0xCCFFFFFF),
                    shape: BoxShape.circle,
                  ),
                  child: Center(child: StoqIcon(role.iconName, size: 24)),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        role.title,
                        style: const TextStyle(
                          color: _ink,
                          fontSize: 17,
                          fontFamily: 'Montserrat',
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      Text(
                        role.description,
                        style: const TextStyle(color: _muted, fontSize: 13),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Icon(
                  selected ? Icons.check : Icons.chevron_right,
                  color: selected ? _green : _muted,
                  size: 22,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
