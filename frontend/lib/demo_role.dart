enum DemoRole {
  toko(
    'Demo Toko',
    'Ajukan stok dan pantau kiriman',
    'stoq-login-store',
    'toko@stoq.example',
  ),
  sales(
    'Demo Sales',
    'Distribusi dan kunjungan',
    'stoq-login-truck',
    'sales@stoq.example',
  ),
  supervisor(
    'Demo Supervisor',
    'Monitoring dan approval AI',
    'stoq-login-shield',
    'spv@stoq.example',
  );

  const DemoRole(this.title, this.description, this.iconName, this.email);

  final String title;
  final String description;
  final String iconName;
  final String email;
}
