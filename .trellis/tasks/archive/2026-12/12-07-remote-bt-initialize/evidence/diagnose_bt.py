"""只读诊断当前受管 BT 实例，秘密仅用于远端内存认证与日志脱敏。"""

import json
import io
from pathlib import Path
import re
import subprocess
import tarfile
import urllib.error
import urllib.parse
import urllib.request

ROOT: Path = Path("/data/home/software/nas")  # 已授权部署根。


def main() -> None:
    """输出配置元数据、受限日志与固定发现接口状态，不输出密钥。"""
    config_path: Path = ROOT / "engines/jackett/Jackett/ServerConfig.json"
    config: dict[str, object] = json.loads(config_path.read_text()) if config_path.exists() else {}
    secrets: list[str] = [str(value) for key, value in config.items() if re.search(r"key|password|token|secret", key, re.I) and value]
    connections: list[Path] = list((ROOT / "engines/connections").glob("qbittorrent-*.json"))
    for path in connections:
        connection: dict[str, object] = json.loads(path.read_text())
        secrets += [str(connection[key]) for key in ("password", "apiKey") if connection.get(key)]
    manifest: dict[str, object] = json.loads((ROOT / "engines/connections/current.json").read_text())
    # 只诊断当前安装，避免多安装主机上读取其他实例的配置或日志。
    installation: str = str(manifest["installationId"])
    names: list[str] = subprocess.check_output(["docker", "ps", "-aq", "--filter", "label=nas.engines.component=jackett", "--filter", "label=nas.engines.installation=" + installation], text=True).split()
    assert len(names) == 1, "当前安装的Jackett实例数量不符合固定模板"
    for name in names:
        container: dict[str, object] = json.loads(subprocess.check_output(["docker", "inspect", name], text=True))[0]
        log: str = subprocess.run(["docker", "logs", "--tail", "65", name], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True).stdout
        for secret in secrets:
            log = log.replace(secret, "[REDACTED]")
        log = re.sub(r"(?i)(apikey|password|token)([=: ]+)[^\s&]+", r"\1\2[REDACTED]", log)
        print(json.dumps({"containerId": name, "running": container["State"]["Running"], "restartCount": container["RestartCount"], "sanitizedLog": log}, ensure_ascii=False))
    print(json.dumps({"configExists": config_path.exists(), "apiKeyLength": len(str(config.get("APIKey", ""))), "port": config.get("Port"), "allowExternal": config.get("AllowExternal"), "configMode": oct(config_path.stat().st_mode & 0o777) if config_path.exists() else None}, ensure_ascii=False))
    if config.get("APIKey"):
        query: str = urllib.parse.urlencode({"t": "indexers", "configured": "true", "apikey": config["APIKey"]})
        name: str = container["Name"].lstrip("/")
        ip: str = next(iter(container["NetworkSettings"]["Networks"].values()))["IPAddress"]
        for target in (name, ip):
            curl_config: str = 'url = "http://' + target + ':9117/api/v2.0/indexers/all/results/torznab/api?' + query + '"\nsilent\nshow-error\nmax-time = 10\nwrite-out = "\\nHTTP %{http_code}\\n"\n'
            probe: subprocess.CompletedProcess[str] = subprocess.run(["docker", "exec", "-i", "nas-nas-1", "curl", "--config", "-"], input=curl_config, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            safe_output: str = probe.stdout
            for secret in secrets:
                safe_output = safe_output.replace(secret, "[REDACTED]")
            print(json.dumps({"appProbeTarget": target, "exitCode": probe.returncode, "sanitizedOutput": safe_output[:2048]}, ensure_ascii=False))
        helper_container: dict[str, object] = json.loads(subprocess.check_output(["docker", "inspect", "nas-nas-engine-helper-1"], text=True))[0]
        archive: bytes = subprocess.check_output(["docker", "cp", "nas-nas-engine-helper-1:/managed/jackett/Jackett/ServerConfig.json", "-"])
        with tarfile.open(fileobj=io.BytesIO(archive)) as package:
            data: bytes = package.extractfile(package.getmembers()[0]).read()
        print(json.dumps({"sameConfig": data == config_path.read_bytes(), "configBytes": len(data), "validHexKey": bool(re.fullmatch(r"[0-9a-fA-F]{32}", str(config.get("APIKey", "")))), "parentSymlinks": [str(path) for path in config_path.parents if path.is_symlink()]}, ensure_ascii=False))
        helper_probe: subprocess.CompletedProcess[str] = subprocess.run(["docker", "run", "--rm", "--name", "nas-bt-diag-helper-7309cf4a", "--network", "container:nas-nas-engine-helper-1", "-i", "--entrypoint", "curl", "nas-content-manager:instabox-20261207", "--config", "-"], input=curl_config.replace(ip, name), text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        safe_output = helper_probe.stdout
        for secret in secrets:
            safe_output = safe_output.replace(secret, "[REDACTED]")
        print(json.dumps({"helperNetworkProbeExitCode": helper_probe.returncode, "sanitizedOutput": safe_output[:2048]}, ensure_ascii=False))
        try:
            with urllib.request.urlopen("http://127.0.0.1:19117/api/v2.0/indexers/all/results/torznab/api?" + query, timeout=12) as response:
                body: str = response.read(4096).decode("utf-8", errors="replace")
                for secret in secrets:
                    body = body.replace(secret, "[REDACTED]")
                print(json.dumps({"discoveryStatus": response.status, "sanitizedBody": body}, ensure_ascii=False))
        except urllib.error.HTTPError as error:
            print(json.dumps({"discoveryStatus": error.code}, ensure_ascii=False))
        except Exception as error:
            print(json.dumps({"discoveryErrorType": type(error).__name__}, ensure_ascii=False))
    app_log: str = subprocess.run(["docker", "logs", "--tail", "120", "nas-nas-1"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True).stdout
    safe_lines: list[str] = [line for line in app_log.splitlines() if "托管下载引擎已通过生产适配器并接入" in line or "托管引擎连接待处理" in line]
    print(json.dumps({"appManagedLogs": safe_lines}, ensure_ascii=False))


if __name__ == "__main__":
    main()
