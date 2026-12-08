"""使用空 JSON 验证代理后的来源边界，不提交账号或创建管理员。"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request


def request_json(base: str, path: str, headers: dict[str, str], method: str = "POST") -> tuple[int, dict[str, object], bool]:
    """发送无凭据请求，只保留状态、JSON 响应和是否设置会话。"""
    body: bytes | None = b"{}" if method == "POST" else None
    request: urllib.request.Request = urllib.request.Request(
        base + path, data=body, headers={"Content-Type": "application/json", **headers}, method=method
    )
    try:
        response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response), response.headers.get("Set-Cookie") is not None


def main() -> None:
    """核验同源、跨站和伪造代理头，并保存不含凭据的验收证据。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="待验证部署的 HTTP 或 HTTPS 根地址")
    parser.add_argument("--public-origin", required=True, help="部署显式允许的完整公网来源")
    parser.add_argument("--output", type=Path, required=True, help="保存不含凭据的验证 JSON 路径")
    args: argparse.Namespace = parser.parse_args()
    base: str = args.base_url.rstrip("/")
    origin: str = args.public_origin
    before_status, before, _ = request_json(base, "/api/status", {}, "GET")
    assert before_status == 200
    wrong_scheme: str = ("http://" if origin.startswith("https://") else "https://") + origin.split("://", 1)[1]
    parsed_origin: urllib.parse.SplitResult = urllib.parse.urlsplit(origin)
    origin_host: str = parsed_origin.hostname or ""
    if ":" in origin_host:
        origin_host = "[" + origin_host + "]"
    wrong_port: int = 444 if parsed_origin.port != 444 else 445
    wrong_port_origin: str = urllib.parse.urlunsplit(parsed_origin._replace(netloc=f"{origin_host}:{wrong_port}"))
    cases: list[tuple[str, dict[str, str], bool]] = [
        ("公网同源空请求进入业务参数校验", {"Origin": origin, "Sec-Fetch-Site": "same-origin"}, True),
        ("省略 Fetch Metadata 的同源请求兼容", {"Origin": origin}, True),
        ("无 Origin 的命令行请求保持兼容", {}, True),
        ("外站来源被拒绝", {"Origin": "https://foreign.invalid"}, False),
        ("相同域名错误协议被拒绝", {"Origin": wrong_scheme}, False),
        ("相同域名错误端口被拒绝", {"Origin": wrong_port_origin}, False),
        ("含用户信息的来源被拒绝", {"Origin": origin.replace("://", "://probe@", 1)}, False),
        ("显式空来源被拒绝", {"Origin": ""}, False),
        ("带路径的来源被拒绝", {"Origin": origin + "/"}, False),
        ("带查询的来源被拒绝", {"Origin": origin + "?probe=1"}, False),
        ("带片段的来源被拒绝", {"Origin": origin + "#probe"}, False),
        ("空安全来源被拒绝", {"Origin": "null"}, False),
        ("多来源文本被拒绝", {"Origin": origin + " https://foreign.invalid"}, False),
        ("跨站标记不能被合法来源覆盖", {"Origin": origin, "Sec-Fetch-Site": "cross-site"}, False),
        ("伪造代理头不能放行外站", {"Origin": "https://foreign.invalid", "X-Forwarded-Host": "foreign.invalid", "X-Forwarded-Proto": "https", "Forwarded": "host=foreign.invalid;proto=https"}, False),
    ]
    checks: list[dict[str, object]] = []
    for name, headers, allowed in cases:
        status, payload, cookie = request_json(base, "/api/setup", headers)
        # setup 在账号存在性检查之前验证用户名，空 JSON 必须返回参数错误而非任意业务失败。
        expected_status: int = 400 if allowed else 403
        expected_error: str = "用户名需为 2–40 字" if allowed else "不允许跨站修改请求"
        assert status == expected_status and payload.get("error") == expected_error, (name, status, payload)
        assert not cookie, (name, "空请求不得创建会话")
        checks.append({"name": name, "status": status, "response": payload})
    after_status, after, _ = request_json(base, "/api/status", {}, "GET")
    assert after_status == 200 and before == after, "验证前后首次设置状态须保持一致"
    result: dict[str, object] = {
        "passed": True, "timestampUTC": datetime.now(timezone.utc).isoformat(),
        "baseURL": base, "publicOrigin": origin, "assertionCount": len(checks) * 2 + 2,
        "checks": checks, "statusBefore": before, "statusAfter": after, "administratorCreated": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": True, "assertionCount": result["assertionCount"], "status": after}, ensure_ascii=False))


if __name__ == "__main__":
    main()
