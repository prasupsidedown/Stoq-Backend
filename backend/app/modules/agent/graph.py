"""Graph LangGraph: LLM memilih tool, hasilnya kembali ke LLM, sampai rencana tersimpan.

Graph selesai begitu rencana disimpan. Menunggu supervisor tidak memakai checkpoint: statusnya ada
di tabel proposals, jadi tetap aman bila server restart atau keputusan datang berhari-hari kemudian.
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.modules.agent.tools import Context, make_tools

MAX_STEPS = 20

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
Periksa stok toko, permintaan, stok gudang, dan sales lewat tool, lalu panggil calculate_restock.
Bila ada tugas, simpan dengan create_restock_proposal dan beri alasan untuk setiap tugas.
Untuk reason, salin why dari tugas itu apa adanya.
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


def build_graph(llm, ctx: Context):
    tools = make_tools(ctx)
    model = llm.bind_tools(tools)
    system = SystemMessage(REVISE if ctx.proposal_id else PLAN)

    def agent(state: MessagesState):
        return {"messages": [model.invoke([system, *state["messages"]])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_conditional_edges("tools", lambda _: END if ctx.done else "agent", ["agent", END])
    return graph.compile()


def run_agent(llm, ctx: Context, message: str) -> str:
    """Jalankan sampai selesai dan kembalikan ringkasannya."""
    result = build_graph(llm, ctx).invoke(
        {"messages": [HumanMessage(message)]}, {"recursion_limit": MAX_STEPS}
    )
    return ctx.summary or result["messages"][-1].text
