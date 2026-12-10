"""核验正式 BT 引擎及主应用接入，秘密仅留在远端内存。"""

from datetime import datetime, timezone
import http.cookiejar
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import tarfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from initialize_bt import OUTPUT, ROOT, helper

NETWORK: str = "nas_instabox_engines"  # 固定专用引擎网络。
PUBLIC: str = "https://8090-agretztk6jvgdgjzjqgjca36ou.instabox.tech"  # 用户指定公网入口。
PINNED: dict[str, str] = {
    "qbittorrent": "qbittorrentofficial/qbittorrent-nox:5.2.4-1@sha256:92bfd78d731e254ba64f62b77b0696add6447a33642ee5feda106a26b285aa7f",
    "jackett": "ghcr.io/linuxserver/jackett:v0.24.3065-ls36@sha256:31b58c6acfae963dbb334ffd1b721fbefebed498a3df872f058d1e5544f8b02d",
}  # 项目固定模板的镜像摘要，不由网页输入。


def command(args: list[str]) -> str:
    """读取有界命令输出，调用方仅持久化安全字段。"""
    return subprocess.check_output(args, text=True, timeout=30)


def get_json(url: str) -> dict[str, object]:
    """获取无凭据的健康或匿名状态。"""
    with urllib.request.urlopen(url, timeout=20) as response:
        assert response.status == 200
        return json.load(response)


def main() -> None:
    """逐项验证实际容器、永久认证、私有清单和数据库保留情况。"""
    checks: list[str] = []

    def check(condition: bool, message: str) -> None:
        """只为实际满足的验收条件记录通过。"""
        assert condition, message
        checks.append(message)

    baseline: dict[str, object] = json.loads((OUTPUT / "bt-baseline.json").read_text())
    containers: list[dict[str, object]] = json.loads(command(["docker", "inspect", *command(["docker", "ps", "-q"]).split()]))
    by_name: dict[str, dict[str, object]] = {item["Name"].lstrip("/"): item for item in containers}
    # 兼容性修复仅更新助手，其他基线容器须维持原身份。
    for item in baseline["containers"]:
        name: str = item["Names"]
        check(name in by_name, name + " 仍在运行")
        if name != "nas-nas-engine-helper-1":
            check(by_name[name]["Id"].startswith(item["ID"]), name + " 容器身份未变")
    task_id: str = json.loads((OUTPUT / "bt-initialization-task.json").read_text())["task"]["id"]
    task_result: dict[str, object] = helper("/api/engines/initializations/" + task_id)
    check(task_result["task"]["state"] == "completed", "原双引擎初始化任务已完成")
    check({step["component"]: step["attempt"] for step in task_result["task"]["steps"]} == {"qbittorrent": 1, "jackett": 2}, "仅Jackett失败步骤重试，qB成功步骤保留")
    engine_status: dict[str, object] = helper("/api/engines")
    check(engine_status["helper"] == "ready", "助手恢复ready")
    check(all(item["presence"] == "present" and item["runtime"] == "running" for item in engine_status["components"]), "两引擎实际存在且运行")
    manifest: dict[str, object] = json.loads((ROOT / "engines/connections/current.json").read_text())
    check(manifest["qbGeneration"] > 0 and manifest["jackettGeneration"] > 0, "两个私有连接版本已原子发布")
    safe_engines: list[dict[str, object]] = []
    connection_paths: dict[str, Path] = {}
    engine_by_component: dict[str, dict[str, object]] = {}
    for component, generation in (("qbittorrent", manifest["qbGeneration"]), ("jackett", manifest["jackettGeneration"])):
        connection_path: Path = ROOT / f"engines/connections/{component}-{generation}.json"
        connection_paths[component] = connection_path
        connection: dict[str, object] = json.loads(connection_path.read_text())
        container: dict[str, object] = next(item for item in containers if item["Id"] == connection["containerId"])
        engine_by_component[component] = container
        observed_ids: dict[str, str] = {"qbittorrent": "fa160370eba6", "jackett": "14665e893b12"}  # 首次失败后的只读诊断观察，区别于安装前基线。
        check(container["Id"].startswith(observed_ids[component]), component + " 保留首次失败后的原引擎容器")
        labels: dict[str, str] = container["Config"]["Labels"]
        host: dict[str, object] = container["HostConfig"]
        check(container["State"]["Running"] and container["RestartCount"] == 0, component + " 运行且无异常重启")
        check(labels["nas.engines.installation"] == manifest["installationId"] and labels["nas.engines.component"] == component and labels["nas.engines.template"] == "2026-11-18.1", component + " 归属和模板标签匹配")
        image: dict[str, object] = json.loads(command(["docker", "image", "inspect", PINNED[component]]))[0]
        check(image["Id"] == container["Image"], component + " 实际镜像与固定摘要一致")
        check(set(container["NetworkSettings"]["Networks"]) == {NETWORK}, component + " 仅加入固定网络")
        check(host["RestartPolicy"]["Name"] == "unless-stopped" and not host["Privileged"], component + " 恢复策略正确且无特权")
        check("no-new-privileges:true" in host["SecurityOpt"] and not any("unconfined" in value for value in host["SecurityOpt"]), component + " 保留默认安全策略")
        mounts: dict[str, dict[str, object]] = {item["Destination"]: item for item in container["Mounts"] if item["Type"] != "tmpfs"}
        expected_mounts: dict[str, str] = {"/config": str(ROOT / "engines" / component)}
        if component == "qbittorrent":
            expected_mounts["/downloads"] = str(ROOT / "engines/downloads")
        check(set(mounts) == set(expected_mounts) and all(mounts[target]["Type"] == "bind" and mounts[target]["Source"] == path and mounts[target]["RW"] for target, path in expected_mounts.items()), component + " 只挂载固定配置和下载目录")
        mode: int = connection_path.stat().st_mode & 0o777
        check(mode in (0o600, 0o640), component + " 私有连接权限为0600或0640")
        safe_engines.append({"component": component, "containerId": container["Id"], "imageId": container["Image"], "pinnedImage": PINNED[component], "labels": {key: value for key, value in labels.items() if key.startswith("nas.engines.")}, "mounts": list(mounts.values()), "ports": container["NetworkSettings"]["Ports"], "restartPolicy": host["RestartPolicy"], "securityOpt": host["SecurityOpt"], "tmpfs": host.get("Tmpfs"), "connectionMode": oct(mode), "networks": list(container["NetworkSettings"]["Networks"])} )
    qb: dict[str, object] = engine_by_component["qbittorrent"]
    check(not qb["NetworkSettings"]["Ports"].get("8080/tcp"), "qB WebUI没有发布宿主端口")
    for protocol in ("tcp", "udp"):
        check(qb["NetworkSettings"]["Ports"]["6881/" + protocol] == [{"HostIp": "0.0.0.0", "HostPort": "6881"}], "qB peer " + protocol + "端口固定为6881")
    tmpfs: str = qb["HostConfig"]["Tmpfs"]["/tmp"]
    check(all(option in tmpfs.split(",") for option in ("rw", "noexec", "nosuid")) and any(option in tmpfs for option in ("size=64m", "size=65536k", "size=67108864")), "qB tmpfs保留64MiB和禁止执行约束")
    jackett: dict[str, object] = engine_by_component["jackett"]
    check(jackett["NetworkSettings"]["Ports"]["9117/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "19117"}], "Jackett管理端口仅宿主回环19117")
    # 永久密码、会话Cookie和API Key仅用于内存请求，不进入证据。
    qb_connection: dict[str, object] = json.loads(connection_paths["qbittorrent"].read_text())
    qb_ip: str = qb["NetworkSettings"]["Networks"][NETWORK]["IPAddress"]
    qb_base: str = f"http://{qb_ip}:8080"
    jar: http.cookiejar.CookieJar = http.cookiejar.CookieJar()
    opener: urllib.request.OpenerDirector = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))
    headers: dict[str, str] = {"Origin": qb_base, "Referer": qb_base + "/"}
    data: bytes = urllib.parse.urlencode({"username": qb_connection["username"], "password": qb_connection["password"]}).encode()
    with opener.open(urllib.request.Request(qb_base + "/api/v2/auth/login", data=data, headers=headers), timeout=12) as response:
        login_status: int = response.status
        check(login_status in (200, 204) and response.read(1024).strip() in (b"Ok.", b""), "qB永久凭据实际登录通过")
    check(any(cookie.value and (cookie.name == "SID" or cookie.name.startswith("QBT_SID_")) for cookie in jar), "qB返回真实认证会话")
    with opener.open(urllib.request.Request(qb_base + "/api/v2/app/version", headers=headers), timeout=12) as response:
        qb_version: str = response.read(128).decode().strip()
    check(qb_version in ("v5.2.4", "5.2.4"), "qB实际版本为5.2.4")
    with opener.open(urllib.request.Request(qb_base + "/api/v2/torrents/info", headers=headers), timeout=12) as response:
        torrents: list[dict[str, object]] = json.load(response)
    check(len(torrents) == 0, "qB无载荷下载任务")
    app_log: str = subprocess.run(["docker", "logs", "nas-nas-1"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True, timeout=30).stdout
    activation_logs: list[dict[str, object]] = []
    for line in app_log.splitlines():
        if "托管下载引擎已通过生产适配器并接入" in line:
            event: dict[str, object] = json.loads(line)
            activation_logs.append({key: event[key] for key in ("time", "level", "msg", "version")})
    check(any(item["version"] == qb_version for item in activation_logs), "主应用生产适配器认证接入得到真实日志验证")
    identity: dict[str, object] = json.loads((ROOT / "data/engine-download-identity.json").read_text())
    check(identity == {"installationId": manifest["installationId"], "containerId": qb["Id"], "root": "/downloads"}, "主应用持久下载身份绑定匹配")
    jackett_connection: dict[str, object] = json.loads(connection_paths["jackett"].read_text())
    query: str = urllib.parse.urlencode({"t": "indexers", "configured": "true", "apikey": jackett_connection["apiKey"]})
    with urllib.request.urlopen("http://127.0.0.1:19117/api/v2.0/indexers/all/results/torznab/api?" + query, timeout=12) as response:
        xml_root: ET.Element = ET.fromstring(response.read(2 * 1024 * 1024))
        check(response.status == 200 and xml_root.tag == "indexers", "Jackett API Key认证发现通过")
    indexer_count: int = len(xml_root.findall("indexer"))
    check(indexer_count == 0, "Jackett当前未配置站点，搜索仍待配置")
    app: dict[str, object] = by_name["nas-nas-1"]
    check(app["State"]["Health"]["Status"] == "healthy", "主应用Docker健康正常")
    app_mounts: dict[str, dict[str, object]] = {item["Destination"]: item for item in app["Mounts"]}
    check(app_mounts["/downloads"]["Source"] == str(ROOT / "engines/downloads") and not app_mounts["/downloads"]["RW"], "主应用下载根保持只读")
    check("NAS_MEDIA_ROOTS=/media:/downloads/complete:/collection-media/library:/collection/complete" in app["Config"]["Env"], "四类媒体授权根保持完整")
    for directory in ("engines/downloads/staging", "engines/downloads/complete"):
        info = (ROOT / directory).stat()
        check(info.st_uid == 1000 and info.st_gid == 1000, directory + " 为1000:1000")
    # SSH用户不能遍历助手root私有状态目录；仅从Docker归档元信息检查权限，不提取凭据。
    archive: bytes = subprocess.check_output(["docker", "cp", "nas-nas-engine-helper-1:/managed/state/qb-password", "-"], timeout=15)
    with tarfile.open(fileobj=io.BytesIO(archive)) as package:
        secret_metadata: tarfile.TarInfo = package.getmembers()[0]
        check(secret_metadata.mode == 0o600 and secret_metadata.uid == 0, "qB助手永久凭据文件为root所有且0600")
    with sqlite3.connect((ROOT / "data/library.db").as_uri() + "?mode=ro", uri=True) as database:
        schema: int = database.execute("PRAGMA user_version").fetchone()[0]
        users: int = database.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        admins: int = database.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
        downloads: int = database.execute("SELECT COUNT(*) FROM downloads").fetchone()[0]
        integrity: str = database.execute("PRAGMA quick_check").fetchone()[0]
    check(schema == 8 and users == 1 and admins == 1 and downloads == 0 and integrity == "ok", "用户已有管理员保留、数据库完整且无下载任务")
    local_health: dict[str, object] = get_json("http://127.0.0.1:8090/healthz")
    public_health: dict[str, object] = get_json(PUBLIC + "/healthz")
    public_status: dict[str, object] = get_json(PUBLIC + "/api/status")
    check(local_health == {"status": "ok"} and public_health == local_health, "宿主和公网HTTPS健康通过")
    check(public_status["setupRequired"] is False and public_status["user"] is None, "公网已完成管理员创建且匿名无用户会话")
    # 清理验收同时检查停止容器，避免只看运行列表遗漏残留实例。
    all_container_names: list[str] = command(["docker", "ps", "-a", "--format", "{{.Names}}"]).splitlines()
    check("nas-bt-diag-helper-7309cf4a" not in all_container_names, "本轮诊断容器已自动清理")
    result: dict[str, object] = {"passed": True, "timestampUTC": datetime.now(timezone.utc).isoformat(), "assertionCount": len(checks), "checks": checks, "task": task_result, "engineStatus": engine_status, "manifest": manifest, "engines": safe_engines, "appDownloadIdentity": identity, "appActivationLogs": activation_logs, "qbVersion": qb_version, "qbTorrentCount": len(torrents), "jackettIndexerCount": indexer_count, "searchState": "configuration_required", "database": {"schema": schema, "users": users, "admins": admins, "downloads": downloads, "quickCheck": integrity}, "publicHealth": public_health, "publicSetupRequired": public_status["setupRequired"], "baselinePreserved": [item["Names"] for item in baseline["containers"] if item["Names"] != "nas-nas-engine-helper-1"], "helperContainer": {"id": by_name["nas-nas-engine-helper-1"]["Id"], "imageId": by_name["nas-nas-engine-helper-1"]["Image"]}, "limitations": ["未配置站点或执行关键词搜索", "未添加BT载荷任务或验证Peer传输", "未做真实大影片性能验收"]}
    result["qbLoginStatus"] = login_status
    serialized: str = json.dumps(result, ensure_ascii=False, indent=2)
    check(all(str(value) not in serialized for value in (qb_connection["password"], jackett_connection["apiKey"])), "脱敏证据不含引擎密码或API Key")
    result["assertionCount"] = len(checks)
    (OUTPUT / "bt-verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": True, "assertionCount": len(checks), "qbVersion": qb_version, "searchState": "configuration_required", "database": result["database"]}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # 网络异常可能包含私有URL，失败时仅输出受控类型；断言文本来自本脚本。
        print(json.dumps({"passed": False, "errorType": type(error).__name__, "assertion": str(error) if isinstance(error, AssertionError) else "只读检查未完成，未输出上游异常原文"}, ensure_ascii=False))
        raise SystemExit(1)
