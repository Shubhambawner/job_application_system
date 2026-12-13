import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.mcp_server import mcp, apply_to_job, get_task_status, list_tasks, get_portal_memory

async def test_mcp():
    print("--- 1. Test MCP Tool list_tasks ---")
    res = list_tasks(page=1, page_size=2)
    print("Page:", res["page"], "Total:", res["total"], "Tasks count:", len(res["tasks"]))
    assert len(res["tasks"]) <= 2

    print("\n--- 2. Test MCP Tool get_task_status ---")
    first_id = res["tasks"][0]["id"]
    status_res = get_task_status(first_id)
    print("Task ID:", status_res["id"], "Status:", status_res["status"])
    print("Artifacts count:", len(status_res.get("artifacts", [])))
    assert status_res["id"] == first_id

    print("\n--- 3. Test MCP Tool get_portal_memory ---")
    mem = get_portal_memory("ashby")
    print("Portal:", mem["portal"], "Playbook characters:", len(mem["content"]))
    assert "Ashby" in mem["content"]

    print("\n--- 4. Test MCP Resources ---")
    res_list = await mcp.read_resource("tasks://list")
    print("Read resource tasks://list:")
    data = json.loads(res_list[0].text if hasattr(res_list[0], 'text') else res_list[0].content)
    print("Tasks found in resource:", len(data.get("tasks", [])))

    task_res = await mcp.read_resource(f"tasks://{first_id}")
    print(f"Read resource tasks://{first_id}:")
    task_data = json.loads(task_res[0].text if hasattr(task_res[0], 'text') else task_res[0].content)
    print("Task status from resource:", task_data.get("status"))

    print("\n[ALL MCP TESTS PASSED SUCCESSFULLY!]")

if __name__ == "__main__":
    asyncio.run(test_mcp())
