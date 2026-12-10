"""通过私有助手提交已获用户告知确认的固定 BT 初始化任务。"""

import json
from pathlib import Path
import subprocess
import uuid

ROOT: Path = Path("/data/home/software/nas")  # 当前部署根，不接触其他安装。
OUTPUT: Path = ROOT / ".runtime/deploy"  # 脱敏部署任务与验收记录目录。
SOCKET: Path = ROOT / "run/engine-helper/helper.sock"  # 既有受限 Unix 控制接口。


def helper(path: str, body: dict[str, object] | None = None) -> dict[str, object]:
    """使用私有接口执行固定操作，不读取或打印引擎凭据。"""
    args: list[str] = ["curl", "--fail-with-body", "--silent", "--show-error", "--unix-socket", str(SOCKET)]
    payload: str | None = None
    if body is not None:
        args += ["-H", "Content-Type: application/json", "--data-binary", "@-"]
        payload = json.dumps(body)
    args.append("http://localhost" + path)
    return json.loads(subprocess.check_output(args, input=payload, text=True, timeout=30))


def main() -> None:
    """保留既有容器身份，以持久请求键提交一次双引擎初始化。"""
    status: dict[str, object] = helper("/api/engines")
    assert status["helper"] == "ready"
    baseline_path: Path = OUTPUT / "bt-baseline.json"
    if not baseline_path.exists():
        containers: list[dict[str, str]] = [json.loads(line) for line in subprocess.check_output(["docker", "ps", "--format", "json"], text=True).splitlines()]
        baseline_path.write_text(json.dumps({"engineStatus": status, "containers": [{key: item[key] for key in ("ID", "Names", "Image", "Ports")} for item in containers]}, ensure_ascii=False, indent=2), encoding="utf-8")
    request_path: Path = OUTPUT / "bt-initialization-request.json"
    if request_path.exists():
        request: dict[str, object] = json.loads(request_path.read_text())
    else:
        # 用户已在当前聊天明确选择“接受告知并启动 qBittorrent”，与应用要求的版本绑定。
        request = {"requestId": "instabox-bt-" + uuid.uuid4().hex, "components": ["qbittorrent", "jackett"], "noticeVersion": status["noticeVersion"], "acceptNotice": True}
        request_path.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
        request_path.chmod(0o600)
    result: dict[str, object] = helper("/api/engines/initializations", request)
    (OUTPUT / "bt-initialization-task.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
