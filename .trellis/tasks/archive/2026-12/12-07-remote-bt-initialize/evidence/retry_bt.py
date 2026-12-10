"""按最新乐观版本重试原初始化任务，保留成功步骤与首次失败证据。"""

import json
import uuid
from initialize_bt import OUTPUT, helper


def main() -> None:
    """使用持久重试键，只为失败步骤提交一次显式重试。"""
    record = OUTPUT / "bt-initialization-task.json"
    task_id: str = json.loads(record.read_text())["task"]["id"]
    response: dict[str, object] = helper("/api/engines/initializations/" + task_id)
    task: dict[str, object] = response["task"]
    if task["state"] in ("completed", "queued", "running"):
        print(json.dumps({"id": task_id, "state": task["state"]}, ensure_ascii=False))
        return
    assert task["state"] in ("failed", "interrupted")
    failure = OUTPUT / "bt-first-attempt.json"
    if not failure.exists():
        failure.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    request_path = OUTPUT / f"bt-retry-{task['revision']}.json"
    if request_path.exists():
        request: dict[str, object] = json.loads(request_path.read_text())
    else:
        request = {"requestId": "instabox-bt-retry-" + uuid.uuid4().hex, "revision": task["revision"]}
        request_path.write_text(json.dumps(request, indent=2), encoding="utf-8")
        request_path.chmod(0o600)
    response = helper("/api/engines/initializations/" + task_id + "/retry", request)
    record.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"id": task_id, "state": response["task"]["state"], "revision": response["task"]["revision"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
