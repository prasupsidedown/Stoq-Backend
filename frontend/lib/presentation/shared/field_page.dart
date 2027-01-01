part of '../dashboard_screen.dart';

class _FieldPage extends StatelessWidget {
  const _FieldPage({
    required this.title,
    required this.subtitle,
    required this.children,
    required this.info,
    this.action,
    this.back = true,
    this.roleLabel,
    this.backIcon = 'stoq-toko-back',
  });

  final String title, subtitle;
  final WorkspaceInfo info;
  final String? roleLabel;
  final String backIcon;
  final List<Widget> children;
  final Widget? action;
  final bool back;

  @override
  Widget build(BuildContext context) {
    final inline =
        MediaQuery.viewInsetsOf(context).bottom > 0 ||
        MediaQuery.sizeOf(context).height < 500 ||
        MediaQuery.textScalerOf(context).scale(15) > 23;
    final top = MediaQuery.paddingOf(context).top == 0 ? 20.0 : 4.0;
    final footer = action;
    return _frame(
      Column(
        children: [
          Expanded(
            child: SingleChildScrollView(
              padding: EdgeInsets.only(top: top, bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  ConstrainedBox(
                    constraints: const BoxConstraints(minHeight: 44),
                    child: Row(
                      children: [
                        if (back) ...[
                          _backButton(
                            backIcon,
                            () => Navigator.maybePop(context),
                          ),
                          const SizedBox(width: 12),
                        ],
                        Expanded(child: Text('STOQ', style: _heading(18))),
                        Flexible(
                          child: Align(
                            alignment: Alignment.centerRight,
                            child: _Tag(roleLabel ?? info.storeRole, (
                              Colors.white.withValues(alpha: .68),
                              _green,
                            )),
                          ),
                        ),
                      ],
                    ),
                  ),
                  _space,
                  Semantics(
                    header: true,
                    child: Text(title, style: _heading(24)),
                  ),
                  const SizedBox(height: 4),
                  Text(subtitle, style: _body(14)),
                  _space,
                  ...children,
                  if (info.demo) ...[
                    _smallSpace,
                    Text('Data demo', style: _body(12)),
                  ],
                  if (inline && footer != null) ...[_space, footer],
                ],
              ),
            ),
          ),
          if (!inline && footer != null) ...[
            SizedBox(width: double.infinity, child: footer),
            _space,
          ],
        ],
      ),
    );
  }
}

Widget _backButton(String icon, VoidCallback onPressed) => IconButton(
  onPressed: onPressed,
  tooltip: 'Kembali',
  style: IconButton.styleFrom(
    minimumSize: const Size.square(44),
    backgroundColor: const Color(0xB3FFFFFF),
    side: const BorderSide(color: Colors.white),
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
  ),
  icon: StoqIcon(icon, size: 18),
);

class _TokoCard extends StatelessWidget {
  const _TokoCard(
    this.title,
    this.subtitle, {
    this.status,
    this.pending = false,
    this.dark = false,
    this.onTap,
  });

  final String title, subtitle;
  final String? status;
  final bool pending, dark;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: StoqSurface(
      dark: dark,
      radius: dark ? 22 : 18,
      onTap: onTap,
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            title,
            style: _body(16, color: dark ? Colors.white : stoqInk, bold: true),
          ),
          const SizedBox(height: 4),
          Text(subtitle, style: _body(14, color: dark ? _navInk : stoqMuted)),
          if (status case final label?) ...[
            const SizedBox(height: 6),
            Text(
              label,
              style: _body(14, color: pending ? _brown : _green, bold: true),
            ),
          ],
        ],
      ),
    ),
  );
}

Widget _stackActions(List<Widget> actions) => Column(
  crossAxisAlignment: CrossAxisAlignment.stretch,
  children: [
    for (final (i, action) in actions.indexed) ...[
      if (i > 0) _smallSpace,
      action,
    ],
  ],
);
