"""有界跟进已有初始化任务，只显示真实步骤和镜像层字节。"""

import json
import time
from initialize_bt import OUTPUT, helper


def main() -> None:
    """最多观察四十五秒，保存真实任务结果后交还控制。"""
    record = OUTPUT / "bt-initialization-task.json"
    task_id: str = json.loads(record.read_text())["task"]["id"]
    deadline: float = time.monotonic() + 45
    previous: str = ""
    while True:
        result: dict[str, object] = helper("/api/engines/initializations/" + task_id)
        record.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        task: dict[str, object] = result["task"]
        compact: dict[str, object] = {"id": task_id, "state": task["state"], "revision": task["revision"], "message": task["message"], "steps": task["steps"]}
        text: str = json.dumps(compact, ensure_ascii=False)
        if text != previous:
            print(text, flush=True)
            previous = text
        if task["state"] in ("completed", "failed", "interrupted") or time.monotonic() >= deadline:
            return
        time.sleep(3)


if __name__ == "__main__":
    main()
