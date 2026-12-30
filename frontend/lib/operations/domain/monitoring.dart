enum StockPlace { warehouse, sales, stores }

class StockLocation {
  const StockLocation(this.place, this.name, this.detail, this.units);
  final StockPlace place;
  final String name, detail;
  final int units;
}

class StockAlert {
  const StockAlert(this.store, this.status, this.detail);
  final String store, status, detail;
}

class FieldTask {
  const FieldTask(this.sales, this.task, this.badge);
  final String sales, task, badge;
}
