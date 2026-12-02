"""通过真实Windows桌面与受控qB/Torznab验证能力设置、私密落盘和明确重启。"""

from __future__ import annotations

import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import time
from typing import Any

from project_env import verification_directory
from verify import Client, generate_password
from verify_windows_bt import WindowsBTHarness


class CapabilityHarness(WindowsBTHarness):
    """复用真实原生入口和本机协议样本，能力保存只操作本轮私密profile。"""

    def __init__(self, binary: Path, root: Path) -> None:
        """复制程序以隔离同级.env，并建立可区分的环境覆盖来源。"""
        program: Path = root / "程序目录 中文"
        program.mkdir()
        copied: Path = program / "nas-desktop.exe"
        shutil.copy2(binary, copied)
        (program / ".env").write_text("NAS_COLLECTION_WORKER_JMCOMIC_ENABLED=false\n", encoding="utf-8")
        super().__init__(copied, root)
        # 隔离网页副本避免并行前端构建替换共享dist，后续重启始终读取同一份资源。
        web_source: Path = Path(self.env["NAS_WEB_DIR"])
        web_copy: Path = root / "frontend"
        shutil.copytree(web_source, web_copy)
        self.env["NAS_WEB_DIR"] = str(web_copy)
        self.env["NAS_COLLECTION_WORKER_UAV_ENABLED"] = "false"  # 进程开关必须高于网页保存值。

    def wait_settings(self, revision: str) -> dict[str, Any]:
        """等待内部重启完成，保留重启前登录会话并校验实际载入修订。"""
        deadline: float = time.monotonic() + 40
        while time.monotonic() < deadline:
            if self.process and self.process.poll() is not None:
                raise AssertionError("能力应用导致桌面进程提前退出")
            try:
                status, _, body = self.client.request("/api/capabilities")
                if status == 200:
                    settings: dict[str, Any] = json.loads(body)
                    if settings["revision"] == revision and not settings["restartPending"]:
                        return settings
            except OSError:
                pass
            time.sleep(.1)
        raise AssertionError("保存能力未在内部重启后生效")

    def run(self) -> None:
        """验证仅保存、明确应用、覆盖来源、秘密不回显及失败原子性。"""
        self.start()
        client: Client = self.client
        password: str = generate_password()
        client.json("/api/setup", "POST", {"username": "verify", "password": password})
        client.check(Client(self.base).request("/api/capabilities")[0] == 401, "统一能力接口需要管理员会话")
        settings: dict[str, Any] = client.json("/api/capabilities")
        fields: dict[str, Any] = {field["key"]: field for field in settings["fields"]}
        client.check(settings["editable"] and settings["mode"] == "native", "原生入口公开真实可写所有权")
        client.check(fields["comicEnabled"]["source"] == "dotenv" and fields["videoEnabled"]["source"] == "process" and fields["collectionMode"]["source"] == "cli", "分别报告同级文件、进程与命令行来源")
        requested: int = len(self.indexer.requests)
        client.json("/api/capabilities")
        client.check(len(self.indexer.requests) == requested and not (self.profile / "capabilities-private").exists(), "GET不访问索引服务、不安装、不初始化私密设置")
        patch: dict[str, Any] = {"revision": settings["revision"], "requestId": secrets.token_hex(16), "apply": False, "values": {"comicEnabled": "true", "videoEnabled": "true", "sourceName": "网页配置单源", "sourceURL": self.indexer.base + "/api/v2.0/indexers/main/results/torznab/api", "sourceAPIKey": self.indexer.key, "searchMode": "external", "qbPassword": self.engine.password}}
        saved: dict[str, Any] = client.json("/api/capabilities", "PUT", patch)
        client.check(saved["restartPending"] and len(client.json("/api/torrent-search/status")["sources"]) == 2, "仅保存保留当前搜索快照和现有服务")
        serialized: str = json.dumps(saved)
        client.check(self.indexer.key not in serialized and self.engine.password not in serialized, "保存响应只公开秘密存在性，密码和API密钥均不回显")
        updated: dict[str, Any] = {field["key"]: field for field in saved["fields"]}
        client.check(updated["comicEnabled"]["savedValue"] == "true" and updated["comicEnabled"]["value"] == "false" and updated["comicEnabled"]["overridden"], "保存值、当前有效值及上层覆盖如实分开")
        replay: dict[str, Any] = client.json("/api/capabilities", "PUT", patch)
        client.check(replay["revision"] == saved["revision"], "相同请求重试复用保存修订")
        conflict: dict[str, Any] = {**patch, "values": {"videoEnabled": "false"}}
        client.check(client.request("/api/capabilities", "PUT", conflict)[0] == 409, "同一请求编号的不同意图被拒绝")
        stale: dict[str, Any] = {**patch, "requestId": secrets.token_hex(16), "values": {}}
        client.check(client.request("/api/capabilities", "PUT", stale)[0] == 409, "过期页面修订不能覆盖新保存设置")
        unchanged: dict[str, Any] = {"revision": saved["revision"], "requestId": secrets.token_hex(16), "apply": False, "values": {"qbURL": self.engine.base, "qbUsername": "verify"}}
        saved = client.json("/api/capabilities", "PUT", unchanged)
        client.check(saved["restartPending"], "未改变旧bt.json连接身份时保留密码，无需重复输入")
        invalid: dict[str, Any] = {"revision": saved["revision"], "requestId": secrets.token_hex(16), "apply": False, "values": {"sourceURL": "http://127.0.0.1:1/other"}}
        client.check(client.request("/api/capabilities", "PUT", invalid)[0] == 400, "修改身份必须重新输入API密钥")
        invalid["values"] = {"downloadMode": "external", "downloadRoot": str(self.root / "不存在的下载根")}
        client.check(client.request("/api/capabilities", "PUT", invalid)[0] == 400 and client.json("/api/capabilities")["revision"] == saved["revision"], "共享下载根校验失败保留原私密配置指针")
        invalid["values"] = {"untrustedCommand": "execute"}
        client.check(client.request("/api/capabilities", "PUT", invalid)[0] == 400, "固定参数白名单拒绝任意命令配置")
        apply: dict[str, Any] = {"revision": saved["revision"], "requestId": secrets.token_hex(16), "apply": True, "values": {}}
        accepted: dict[str, Any] = client.json("/api/capabilities", "PUT", apply)
        active: dict[str, Any] = self.wait_settings(accepted["revision"])
        client.check(not active["restartPending"] and len(client.json("/api/torrent-search/status")["sources"]) == 1, "明确应用响应成功后内部重启并载入私密单源文件")
        count: int = (self.root / "application.log").read_text(encoding="utf-8").count("本机媒体库已就绪")
        client.json("/api/capabilities", "PUT", apply)
        time.sleep(.5)
        client.check((self.root / "application.log").read_text(encoding="utf-8").count("本机媒体库已就绪") == count, "应用原UUID重试不会重复重启")
        checked: dict[str, Any] = client.json("/api/capabilities/check", "POST", {})
        client.check(next(state for state in checked["states"] if state["kind"] == "search")["state"] == "ready", "独立检测复用当前受控Torznab连接")
        self.stop()
        self.start()
        restored: dict[str, Any] = client.json("/api/capabilities")
        client.check(restored["revision"] == active["revision"] and len(client.json("/api/torrent-search/status")["sources"]) == 1, "桌面进程完全重启后仍使用网页保存的私密配置")
        self.stop()
        log: str = (self.root / "application.log").read_text(encoding="utf-8")
        client.check(self.indexer.key not in log and self.engine.password not in log, "保存、应用、检测与重启日志均不泄漏秘密")
        print(f"统一能力设置通过：{client.passed}项断言；真实Windows桌面、受控qB/Torznab，无公共站点或Peer传输。", flush=True)


def main() -> None:
    """仅在全新项目内verify目录执行真实桌面能力设置回归。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True, help="本次构建的Windows桌面EXE")
    parser.add_argument("--root", type=Path, default=verification_directory() / ("capabilities 中文-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)), help="全新且包含verify段的隔离目录")
    args: argparse.Namespace = parser.parse_args()
    binary: Path = args.binary.resolve()
    root: Path = args.root.resolve()
    if os.name != "nt" or not binary.is_file() or root.exists() or "verify" not in root.parts:
        parser.error("需要真实Windows、已构建桌面程序与全新verify目录")
    root.mkdir(parents=True)
    harness: CapabilityHarness = CapabilityHarness(binary, root)
    passed: bool = False
    try:
        harness.run()
        passed = True
    finally:
        harness.close()
        (root / "result.json").write_text(json.dumps({"passed": passed, "assertions": harness.client.passed, "realWindowsDesktop": True, "providers": "controlled Torznab and qB", "realSiteSearch": False, "realPeerTransfer": False}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
