import uuid

from langchain_core.messages import AIMessage


class FakeLLM:
    """Menjalankan langkah yang sudah ditentukan; langkah terakhir diulang terus."""

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def bind_tools(self, tools):
        self.tools = [tool.name for tool in tools]
        return self

    def invoke(self, messages):
        self.seen.append(messages)
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            return AIMessage(step)
        name, args = step
        return AIMessage("", tool_calls=[{"name": name, "args": args, "id": str(uuid.uuid4())}])


CREATE = ("create_restock_proposal", {"summary": "Isi ulang", "reasons": []})
