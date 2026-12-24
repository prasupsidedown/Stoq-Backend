"""Aturan restock PRD 7.3. Murni hitungan: tanpa database dan tanpa LLM."""

import uuid
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

Key = tuple[uuid.UUID, uuid.UUID]  # (toko, produk)
LAST = datetime.max.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Need:
    store_id: uuid.UUID
    product_id: uuid.UUID
    route_id: uuid.UUID | None
    recorded_qty: int
    observed_qty: int | None  # laporan belum tervalidasi yang masih relevan
    incoming_qty: int  # sudah ditugaskan, belum diterima toko
    outgoing_qty: int  # transfer keluar yang belum diambil sales
    return_qty: int  # retur yang belum dijemput
    reorder_point: int
    target_stock: int
    request_need: int
    oldest_request: datetime | None

    @property
    def stock_basis(self) -> int:
        return self.recorded_qty if self.observed_qty is None else self.observed_qty

    @property
    def effective_stock(self) -> int:
        return self.stock_basis - self.outgoing_qty + self.incoming_qty

    @property
    def desired_qty(self) -> int:
        """Yang terbesar, bukan jumlah: request dan stok menipis bisa kebutuhan yang sama."""
        low = self.effective_stock <= self.reorder_point
        auto = max(0, self.target_stock - self.effective_stock) if low else 0
        return max(auto, self.request_need)

    @property
    def movable_qty(self) -> int:
        """Stok yang secara fisik bisa dipindah dari toko ini."""
        on_shelf = min(self.recorded_qty, self.stock_basis)
        return max(0, on_shelf - self.outgoing_qty - self.return_qty)

    @property
    def surplus_qty(self) -> int:
        """Kelebihan di atas target; hanya ini yang boleh diusulkan untuk transfer."""
        return 0 if self.desired_qty else max(0, self.movable_qty - self.target_stock)

    @property
    def priority(self) -> tuple:
        """Stok habis, lalu di bawah ambang, lalu request terlama."""
        level = 0 if self.effective_stock <= 0 else 1
        if self.effective_stock > self.reorder_point:
            level = 2
        return level, self.oldest_request or LAST, str(self.store_id), str(self.product_id)


def explain(need: Need) -> str:
    """Asal jumlah kebutuhan dalam kalimat siap pakai, supaya LLM tidak merangkai angka sendiri."""
    stock = f"Stok {need.stock_basis}"
    if need.observed_qty is not None:
        stock += " menurut laporan yang belum divalidasi"
    if need.outgoing_qty:
        stock += f", {need.outgoing_qty} akan dipindah ke toko lain"
    if need.incoming_qty:
        stock += f", {need.incoming_qty} sedang menuju toko"

    if need.desired_qty > need.request_need:
        text = f"{stock}, target {need.target_stock}, jadi perlu {need.desired_qty}."
        if need.request_need:
            text += f" Permintaan toko {need.request_need} sudah termasuk."
        return text
    if need.request_need:
        return f"Toko meminta {need.request_need}. {stock}, target {need.target_stock}."
    return f"{stock}, batas minimum {need.reorder_point}, jadi belum perlu diisi."


def allocate(needs: Collection[Need], available: Mapping[uuid.UUID, int]) -> dict[Key, int]:
    """Bagi stok gudang menurut prioritas tanpa pernah melebihi yang tersedia."""
    budget = {product: max(0, qty) for product, qty in available.items()}
    result = {}
    for need in sorted(needs, key=lambda n: n.priority):
        qty = min(need.desired_qty, budget.get(need.product_id, 0))
        if qty:
            budget[need.product_id] -= qty
            result[need.store_id, need.product_id] = qty
    return result


def plan_transfers(
    needs: Collection[Need],
    allocated: Mapping[Key, int],
    allowed: Callable[[uuid.UUID, uuid.UUID], bool],
) -> list[tuple[Need, Need, int]]:
    """Tutup kekurangan gudang dari kelebihan toko lain di rute yang sama: (asal, tujuan, qty)."""
    surplus = {(n.store_id, n.product_id): n.surplus_qty for n in needs}
    result = []
    for need in sorted(needs, key=lambda n: n.priority):
        missing = need.desired_qty - allocated.get((need.store_id, need.product_id), 0)
        sources = [
            n
            for n in needs
            if n.product_id == need.product_id
            and n.route_id == need.route_id
            and n.store_id != need.store_id
            and allowed(n.store_id, need.store_id)
        ]
        for source in sorted(sources, key=lambda n: (-n.surplus_qty, str(n.store_id))):
            key = source.store_id, source.product_id
            qty = min(missing, surplus[key])
            if qty > 0:
                surplus[key] -= qty
                missing -= qty
                result.append((source, need, qty))
    return result
