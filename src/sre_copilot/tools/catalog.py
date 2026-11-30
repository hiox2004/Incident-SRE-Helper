"""The only list of tools the graph may call. A name not listed here is refused."""

from sre_copilot.tools.metrics import read_metrics

TOOLS = {
    "read_metrics": read_metrics,
}


def call_tool(name: str, **args) -> dict:
    """Run a tool from the catalog, or refuse if the name is not in it."""
    if name not in TOOLS:
        raise ValueError(f"tool not in catalog: {name}")
    return TOOLS[name](**args)
