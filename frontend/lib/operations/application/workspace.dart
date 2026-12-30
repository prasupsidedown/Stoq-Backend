import 'operations.dart';

/// Sumber data satu sesi: simulasi di memori atau server STOQ.
abstract interface class Workspace {
  Operations get operations;
  WorkspaceInfo get info;

  /// Waktu data terakhir dimuat. Null berarti belum pernah berhasil dimuat.
  DateTime? get loadedAt;
  Future<void> load();
  Future<void> close();
}

/// Identitas sesi dan keterangan yang berbeda antara demo dan server.
class WorkspaceInfo {
  const WorkspaceInfo({
    required this.demo,
    required this.date,
    required this.area,
    required this.route,
    required this.warehouse,
    required this.storeRole,
    required this.storeGreeting,
    required this.salesRole,
    required this.salesGreeting,
    required this.photoLimitMb,
  });

  final bool demo;
  final String date, area, route, warehouse;
  final String storeRole, storeGreeting, salesRole, salesGreeting;
  final int photoLimitMb;
}
