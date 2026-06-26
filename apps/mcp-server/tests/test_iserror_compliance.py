"""Regression test for isError-compliance in taskflow_mcp task tools.

9 `except APIError as e:` and 9 `except Exception as e:` handlers in
`apps/mcp-server/src/taskflow_mcp/tools/tasks.py` returned a JSON-encoded
`{"error": True, "message": ...}` string. FastMCP wraps the return
value as success content with `isError=false`, so MCP clients treat
the failure as data and the LLM often proceeds as if the call had
succeeded.

The fix replaces each swallowed-error return with bare `raise` so the
original exception propagates and FastMCP sets `isError=true` on the
wire.

Reference: https://composio.dev/blog/mcp-security-vulnerabilities (Dayna
Blackwell MCP security audit, June 2026).
"""
import pytest

try:
    from fastmcp.exceptions import ToolError
except ImportError:
    ToolError = None  # type: ignore

pytestmark = pytest.mark.skipif(
    ToolError is None, reason="fastmcp not installed; skip when unavailable"
)


@pytest.mark.asyncio
async def test_create_task_api_error_raises_tool_error(monkeypatch):
    """An APIError during create_task must surface as ToolError
    → isError=true on the wire, not as JSON success content."""
    from taskflow_mcp.tools import tasks

    async def _raise(*args, **kwargs):
        raise tasks.APIError("upstream down")

    monkeypatch.setattr(tasks, "get_api_client", lambda: _make_client(_raise))

    with pytest.raises(ToolError) as exc_info:
        await tasks.create_task.fn(
            user_id="u1",
            project_id="p1",
            title="t",
            description="d",
            is_recurring=False,
        )
    assert "upstream down" in str(exc_info.value) or "Error" in str(exc_info.value)


def _make_client(_raise):
    class _C:
        async def create_task(self, *args, **kwargs):
            return await _raise(*args, **kwargs)
    return _C()
