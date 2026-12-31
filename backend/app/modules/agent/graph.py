"""Graph LangGraph: LLM memilih tool, hasilnya kembali ke LLM, sampai rencana tersimpan.

Graph selesai begitu rencana disimpan. Menunggu supervisor tidak memakai checkpoint: statusnya ada
di tabel proposals, jadi tetap aman bila server restart atau keputusan datang berhari-hari kemudian.
"""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.modules.agent.tools import Context, make_tools

MAX_STEPS = 20

logger = logging.getLogger("stoq.agent")

RULES = """
Aturan:
- Semua angka harus berasal dari hasil tool. Jangan menghitung atau mengarang sendiri.
- Bila provisional bernilai true, sebutkan bahwa stoknya berdasarkan laporan yang belum divalidasi.
- Bila still_missing lebih dari 0, sebutkan kekurangannya.
- Rencana hanya usulan. Jangan menyebut barang sudah dikirim atau tugas sudah dibuat.
- Tulis summary dan reason dalam bahasa Indonesia yang singkat. Summary maksimal 2 kalimat pendek.
- Panggil beberapa tool sekaligus bila tidak saling bergantung."""

PLAN = (
    """Kamu agent perencana distribusi barang konsinyasi untuk satu rute.
Rencana resmi sudah dihitung dan ada di pesan pertama, jadi tidak perlu memeriksa datanya lagi.
Langsung simpan dengan create_restock_proposal dan beri alasan untuk setiap tugas.
Untuk reason, salin why dari tugas itu apa adanya.
Summary wajib menyebut toko, barang, dan jumlah yang masih kurang (still_missing lebih dari 0),
serta toko yang stoknya dari laporan belum divalidasi (provisional true). Itu lebih penting dari
daftar tugas. Bila keduanya tidak ada, jangan disebut.
Pakai tool lain hanya bila penyimpanan ditolak; hitung ulang dengan calculate_restock.
Bila tidak ada tugas, jangan simpan apa pun dan jelaskan kendalanya."""
    + RULES
)

REVISE = (
    """Kamu agent yang merevisi rencana distribusi sesuai catatan supervisor.
Baca get_current_plan, periksa data lain seperlunya, lalu simpan dengan submit_revision.
Ubah hanya yang diminta. Angka yang disebut supervisor di catatan boleh dipakai apa adanya.
Pakai base "recalculated" hanya bila supervisor meminta hitung ulang atau datanya sudah berubah.
Bila permintaan tidak bisa dipenuhi, jangan simpan apa pun dan jelaskan alasannya."""
    + RULES
)


def build_graph(llm, ctx: Context, usage: list[dict] | None = None):
    tools = make_tools(ctx)
    model = llm.bind_tools(tools)
    system = SystemMessage(REVISE if ctx.proposal_id else PLAN)

    def agent(state: MessagesState):
        reply = model.invoke([system, *state["messages"]])
        if usage is not None:
            usage.append(reply.response_metadata.get("token_usage") or {})
        return {"messages": [reply]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_conditional_edges("tools", lambda _: END if ctx.done else "agent", ["agent", END])
    return graph.compile()


def _log_usage(ctx: Context, usage: list[dict]) -> None:
    def total(key: str) -> int:
        return sum(item.get(key) or 0 for item in usage)

    # Nama field cache khusus DeepSeek; provider lain tercatat 0.
    logger.info(
        "token run=%s rute=%s jenis=%s panggilan=%d input=%d cache_hit=%d cache_miss=%d output=%d",
        ctx.run_id,
        ctx.route_id,
        "revisi" if ctx.proposal_id else "rencana",
        len(usage),
        total("prompt_tokens"),
        total("prompt_cache_hit_tokens"),
        total("prompt_cache_miss_tokens"),
        total("completion_tokens"),
    )


def run_agent(llm, ctx: Context, message: str) -> str:
    """Jalankan sampai selesai dan kembalikan ringkasannya."""
    usage: list[dict] = []
    try:
        result = build_graph(llm, ctx, usage).invoke(
            {"messages": [HumanMessage(message)]}, {"recursion_limit": MAX_STEPS}
        )
    finally:
        # Run yang gagal juga memakai token, jadi tetap dicatat.
        _log_usage(ctx, usage)
    return ctx.summary or result["messages"][-1].text
