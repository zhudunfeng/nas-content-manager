"""用真实主服务、worker和FFmpeg验证UAV会话、线路与兼容入口；上游为离线协议样例。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from project_env import run_cli
from verify_baseline import clean_environment, new_run_root
from verify_uav import UAVHarness
from verify_schema import CURRENT_SCHEMA_VERSION


LEGACY_URLS: dict[str, str] = {
    "jableorg": "https://www.jable.org/123.html",  # 旧Jable单视频页面。
    "thisav": "https://www.thisav.org/123.html",  # ThisAV单视频页面。
    "pigav": "https://www.pigav.org/123.html",  # PigAV单视频页面。
    "porn5f": "https://www.porn5f.org/123.html",  # Porn5F单视频页面。
    "tube85": "https://www.85tube.org/123.html",  # 85Tube单视频页面。
    "porn91": "https://www.91porn.best/123.html",  # 91Porn单视频页面。
    "pornbest": "https://www.pornbest.org/123",  # PornBest单视频页面。
    "javdblive": "https://www.javdb.live/123.html",  # JavDB兼容单视频页面。
    "hanimexyz": "https://www.hanime.xyz/123.html",  # Hanime兼容单视频页面。
    "porntw": "https://www.porntw.com/123.html",  # PornTW单视频页面。
    "pornjp": "https://www.pornjp.org/123.html",  # PornJP单视频页面。
    "pornhk": "https://www.pornhk.org/123.html",  # PornHK单视频页面。
    "pornhoho": "https://www.pornhoho.com/123.html",  # PornHoHo单视频页面。
    "pornnvr": "https://www.pornnvr.me/123.html",  # PornNVR单视频页面。
    "video01": "https://www.video01.org/mp4/sample",  # Video01固定路径入口。
    "pornlulu": "https://www.pornlulu.com/v/sample",  # PornLuLu固定路径入口。
    "mien321": "https://www.mien321.cc/index.php/vodplay/123-1-1.html",  # MIEN321固定播放路径。
    "aapp11": "https://www.aapp11.life/index.php/vod/play/id/123/sid/1/nid/1.html",  # AApp11固定播放路径。
    "seselah": "https://www.seselah.com/v/123/sample",  # Seselah固定单视频入口。
    "xjishi": "https://forum.xjishi.site/detail.html?id=123",  # XJISHI唯一编号查询。
}


class FullUAVHarness(UAVHarness):
    """复用既有资源生命周期，在独占根中核验新增跨层字段。"""

    def save_source(self, source: dict[str, Any], **changes: Any) -> dict[str, Any]:
        """通过完整来源表单修改配置，显式保留修订版本。"""
        body: dict[str, Any] = {key: source[key] for key in ("kind", "name", "enabled", "rootId", "path", "allowPrivate", "refreshMinutes", "outputProfile", "externalUrl", "revision")}
        body.update(changes)
        return self.client.json("/api/collection/sources/" + source["id"], "PATCH", body)["source"]

    def options_records(self) -> list[dict[str, Any]]:
        """读取协议样例的脱敏选项记录，不读取真实用户会话。"""
        path: Path = self.fixture_dir / "options.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line] if path.is_file() else []

    def selected_preview(self, source: dict[str, Any], site: str, video_id: str = "", raw_url: str = "", options: dict[str, Any] | None = None) -> dict[str, Any]:
        """预览一次固定站点选择，不经浏览器传递凭据。"""
        body: dict[str, Any] = {"sourceId": source["id"], "uavSite": site}
        if video_id:
            body["videoId"] = video_id
        if raw_url:
            body["uavUrl"] = raw_url
        if options is not None:
            body["uavOptions"] = options
        return self.client.json("/api/collection/previews", "POST", body)["preview"]

    def submit_preview(self, preview: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """冻结原始UUID与预览，供获取、重试和重启核对。"""
        body: dict[str, Any] = {"requestId": str(uuid4()), "previewId": preview["id"], "contentType": "video", "createLibrary": True, "libraryId": 0}
        return self.client.json("/api/collection/tasks", "POST", body)["task"], body

    def persisted_request(self, task: dict[str, Any]) -> dict[str, Any]:
        """仅在自有验证目录读取worker私密快照以核验冻结值。"""
        return json.loads((self.worker_root / "private-state" / (task["id"] + ".json")).read_text(encoding="utf-8"))["request"]

    def run_full(self) -> None:
        """核验来源秘密生命周期、选择绑定、失败重试与二十个固定入口。"""
        source: dict[str, Any] = self.initialize()
        client = self.client
        endpoint: str = "/api/collection/sources/" + source["id"] + "/uav/search"
        search: dict[str, Any] = {"site": "jable", "query": "fixture", "page": 1}
        auth: list[dict[str, str]] = [
            {"host": "jable.tv", "cookie": "cf_clearance=fixture-jable-session", "userAgent": "Fixture Browser Jable"},
            {"host": "fs1.app", "cookie": "cf_clearance=fixture-backup-session", "userAgent": "Fixture Browser Backup"},
            {"host": "missav.ai", "cookie": "cf_clearance=fixture-missav-session", "userAgent": "Fixture Browser MissAV"},
        ]  # 全部为本次离线生成的虚构会话，不可用于真实站点。
        source = self.save_source(source, uavAuth=auth)
        client.check(set(source.get("uavAuthHosts", [])) == {item["host"] for item in auth}, "来源只公开已配置会话域名")
        source = self.save_source(source, name="保留会话的普通编辑")
        client.check(len(source.get("uavAuthHosts", [])) == 3, "普通编辑不清除已保存会话")
        for payload in (dict(search, uavOptions={"auth": []}), dict(search, uavOptions={"auth": None}), dict(search, uavOptions={"auth": auth}), dict(search, uavOptions={"mirror": "attacker.invalid"}), dict(search, uavOptions={"route": "EVS"}), dict(search, uavOptions={"resolution": "2160"})):
            client.check(client.request(endpoint, "POST", payload)[0] == 400, "公开搜索拒绝私有会话注入或无效跨站选项")
        for forbidden in ({"auth": []}, {"auth": None}, {"auth": auth}):
            client.check(client.request("/api/collection/previews", "POST", {"sourceId": source["id"], "uavSite": "jable", "videoId": "1201", "uavOptions": forbidden})[0] == 400, "公开预览严格拒绝私有auth字段")
        modes: list[dict[str, str]] = [
            {"accessMode": "anonymous", "mirror": "jable.tv", "resolution": "lowest"},
            {"accessMode": "authenticated", "mirror": "fs1.app", "resolution": "720"},
            {"accessMode": "auto", "mirror": "jable.tv", "resolution": "1080"},
        ]  # 每次分别核验匿名、强制认证与自动访问。
        for options in modes:
            response = client.json(endpoint, "POST", dict(search, uavOptions=options))
            record = self.options_records()[-1]
            expected_hosts: list[str] = [] if options["accessMode"] == "anonymous" else [options["mirror"]]
            client.check(len(response["items"]) == 2 and record["accessMode"] == options["accessMode"] and record["mirror"] == options["mirror"] and record["resolution"] == options["resolution"] and record["authHosts"] == expected_hosts, "搜索端到端传递访问模式、镜像和画质且仅注入匹配域会话")
        client.json(endpoint, "POST", {"site": "hanime1", "query": "fixture", "page": 1, "uavOptions": {"accessMode": "auto"}})
        client.check(self.options_records()[-1]["authHosts"] == [], "自动模式在未配置站点保持匿名且不携带其他站点会话")
        missing_status: int = client.request(endpoint, "POST", {"site": "hanime1", "query": "fixture", "page": 1, "uavOptions": {"accessMode": "authenticated"}})[0]
        client.check(missing_status in {400, 409, 422}, "强制认证缺少匹配会话时明确拒绝")
        for invalid_auth in ([dict(auth[0], host="attacker.invalid")], [dict(auth[0], cookie="cf_clearance=bad\r\nX-Evil: yes")], [dict(auth[0], userAgent="bad\nheader")], [auth[0], auth[0]]):
            body: dict[str, Any] = {key: source[key] for key in ("kind", "name", "enabled", "revision")}
            client.check(client.request("/api/collection/sources/" + source["id"], "PATCH", dict(body, uavAuth=invalid_auth))[0] == 400, "来源拒绝外部域、换行注入或重复会话域名")
        current = client.json("/api/collection/sources")["sources"]
        client.check(next(item for item in current if item["id"] == source["id"])["revision"] == source["revision"], "无效会话输入不修改来源版本")
        options = {"accessMode": "authenticated", "mirror": "fs1.app", "resolution": "480"}
        flag: Path = self.fixture_dir / "fail-download"
        flag.write_text("controlled failure", encoding="utf-8")
        preview = self.selected_preview(source, "jable", "1008", options=options)
        task, accepted = self.submit_preview(preview)
        failed = self.wait_collection(task["id"], lambda item: item["state"] == "failed")
        frozen: dict[str, Any] = self.persisted_request(task)
        client.check(frozen["uavOptions"]["mirror"] == "fs1.app" and frozen["uavOptions"]["auth"][0]["host"] == "fs1.app" and len(frozen["uavOptions"]["auth"]) == 1, "已接受任务私密快照冻结镜像画质和唯一匹配会话")
        source = self.save_source(source, uavAuth=[dict(auth[1], cookie="cf_clearance=fixture-replaced-session")])
        flag.unlink()
        self.stop()
        self.stop_worker()
        self.start_worker()
        self.start()
        client.json("/api/login", "POST", self.credentials)
        client.check(client.json("/api/collection/tasks", "POST", accepted)["task"]["id"] == task["id"], "来源会话变化和服务重启后原UUID仍定位旧任务")
        failed = client.json("/api/collection/tasks/" + task["id"])["task"]
        client.json("/api/collection/tasks/" + task["id"] + "/actions", "POST", {"action": "retry", "revision": failed["revision"]})
        imported = self.wait_collection(task["id"], lambda item: item["importState"] == "imported" or item["state"] == "failed")
        self.verify_video(imported)
        client.check(self.persisted_request(task) == frozen and self.download_count("1008") == 2, "失败重试保持原凭据和完整选择快照并完成实际发布扫描")
        for route in ("EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST"):
            preview = self.selected_preview(source, "supjav", "1211", options={"route": route, "resolution": "360"})
            record = self.options_records()[-1]
            client.check(preview["kind"] == "uav" and record["route"] == route and record["resolution"] == "360", "SupJav显式线路和画质完整传到worker桥接")
        manual_preview = self.selected_preview(source, "supjav", "1212", options={"route": "FST", "resolution": "720"})
        manual_task, _ = self.submit_preview(manual_preview)
        self.verify_video(self.wait_collection(manual_task["id"], lambda item: item["importState"] == "imported" or item["state"] == "failed"))
        manual_failed_preview = self.selected_preview(source, "supjav", "1105", options={"route": "EVS"})
        manual_failed, _ = self.submit_preview(manual_failed_preview)
        manual_failed = self.wait_collection(manual_failed["id"], lambda item: item["state"] == "failed")
        client.check(not manual_failed["itemIds"] and self.download_count("1105") == 1, "显式线路获取失败不改用另一条线路或发布文件")
        for site, url in LEGACY_URLS.items():
            legacy_preview = self.selected_preview(source, site, raw_url=url, options={"resolution": "lowest"})
            client.check(legacy_preview["kind"] == "uav" and legacy_preview["files"] == [] and "mediaUrl" not in legacy_preview, site + "固定链接可预览且不泄露媒体地址")
            if site == "jableorg":
                legacy_task, _ = self.submit_preview(legacy_preview)
                self.verify_video(self.wait_collection(legacy_task["id"], lambda item: item["importState"] == "imported" or item["state"] == "failed"))
                request = self.persisted_request(legacy_task)
                client.check(request["videoId"] == hashlib.sha256(url.encode()).hexdigest() and request["uavUrl"] == url, "兼容站点的规范URL摘要身份与任务输入一致")
            client.check(client.request(endpoint, "POST", dict(search, site=site))[0] == 400, "兼容站点明确拒绝不支持的关键词搜索")
        for raw_url in ("https://attacker.invalid/123.html", "https://www.jable.org/../123.html", "https://www.jable.org/123.html?token=fixture", "https://user:pass@www.jable.org/123.html", "http://www.jable.org/123.html", "https://www.jable.org:444/123.html"):
            client.check(client.request("/api/collection/previews", "POST", {"sourceId": source["id"], "uavSite": "jableorg", "uavUrl": raw_url})[0] == 400, "兼容URL拒绝外域、上级路径、额外查询、凭据或非规范协议端口")
        source = self.save_source(source, clearUAVAuth=True)
        client.check(not source.get("uavAuthHosts"), "明确清除来源会话后公开状态同步清空")
        client.check(client.request(endpoint, "POST", dict(search, uavOptions={"accessMode": "authenticated", "mirror": "fs1.app"}))[0] in {400, 409, 422}, "清除会话后新认证搜索不会继续使用历史秘密")
        public: str = json.dumps(client.json("/api/collection/sources")) + json.dumps(client.json("/api/collection/tasks")) + json.dumps(client.json("/api/collection/tasks/" + task["id"] + "/events"))
        log_text: str = "".join(path.read_text(encoding="utf-8", errors="replace") for path in self.root.glob("*.log"))
        with sqlite3.connect(self.root / "data/library.db") as database:
            stored: str = "".join(str(row) for row in database.execute("SELECT body FROM collection_sources"))
            client.check(database.execute("PRAGMA user_version").fetchone()[0] == CURRENT_SCHEMA_VERSION and database.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "会话扩展保持schema12并通过实际数据库完整性检查")
        client.check(all(item["cookie"] not in public + stored + log_text and item["userAgent"] not in public + stored + log_text for item in auth), "公开API、普通数据库与日志不回显会话或浏览器标识")


def main() -> None:
    """在新建项目验证目录运行，不访问真实视频站点或读取用户凭据。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True, help="提前构建的真实主服务路径")
    parser.add_argument("--worker-binary", type=Path, required=True, help="提前构建的真实worker路径")
    parser.add_argument("--ffmpeg", type=Path, required=True, help="生成、封装与完整解码的真实FFmpeg路径")
    parser.add_argument("--root", type=Path, help="项目.runtime/verify下尚不存在的专用目录")
    parser.set_defaults(rclone=None, ytdlp=None, web_url="")
    args = parser.parse_args()
    if any(not path.is_file() for path in (args.binary, args.worker_binary, args.ffmpeg)):
        parser.error("请提供已构建的应用、worker与真实FFmpeg")
    root: Path = new_run_root(str(args.root) if args.root else None, "uav-full")
    environment = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    harness = FullUAVHarness(args, root)
    passed: bool = False
    try:
        harness.run_full()
        passed = True
    finally:
        harness.close()
        report: dict[str, Any] = {"passed": passed, "assertions": harness.client.passed, "realApplication": True, "realWorker": True, "realFFmpeg": True, "upstreamProtocolFixture": True, "realSiteSearch": False, "realSiteDownload": False, "realCredentials": False, "dockerExecuted": False}
        (root / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"passed": passed, "assertions": harness.client.passed, "evidence": str(root)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    raise SystemExit(run_cli(main))
