"""用真实应用和worker核验UAV收集闭环；站点及下载器由明确的离线协议样例代替。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
import time
from typing import Any
import urllib.error
import urllib.request
import uuid
from uuid import uuid4

sys.dont_write_bytecode = True

from project_env import ROOT, run_cli
from verify import Client, generate_password
from verify_baseline import Blocked, clean_environment, new_run_root
from verify_collection import CollectionHarness
from verify_schema import CURRENT_SCHEMA_VERSION


FIXTURE_GO: str = r'''// 此工具只在本次隔离验证中编译，不进入发行包或生产配置。
package main

import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "io"
    "net/url"
    "os"
    "path"
    "path/filepath"
    "strings"
    "time"
)

// request 接收正式桥接的有界输入，不执行传入Python脚本。
type request struct {
    Action string `json:"action"` // 固定动作。
    Site string `json:"site"` // 固定站点。
    Query string `json:"query"` // 已验证关键词。
    Page int `json:"page"` // 已验证页码。
    VideoID string `json:"videoId"` // 规范视频编号。
    SourceOffset int `json:"sourceOffset"` // 仅私有SupJav解析使用的线路起点。
    ID string `json:"id"` // 固定下载意图携带的规范视频编号。
    URL string `json:"url"` // 仅下载器协议的私有媒体地址。
    Protocol string `json:"protocol"` // 原生HLS输出真实TS样例，直链输出真实MP4。
    UAVURL string `json:"uavUrl"` // 固定兼容站点的规范页面链接。
    UAVOptions *uavOptions `json:"uavOptions"` // 当前请求冻结的非秘密选择与测试会话。
    AllowPrivate bool `json:"allowPrivate"` // 父执行端注入的来源网络授权。
    Proxy string `json:"proxy"` // 仅内存比较代理环境一致性，不能记录凭据。
}

// uavAuth 接收隔离样例会话，只把摘要写入验证记录。
type uavAuth struct {
    Host string `json:"host"` // 固定来源域名。
    Cookie string `json:"cookie"` // 仅本次生成的虚构会话。
    UserAgent string `json:"userAgent"` // 本次虚构浏览器标识。
}

// uavOptions 对齐正式桥接选项，不自行执行登录或网络请求。
type uavOptions struct {
    AccessMode string `json:"accessMode"` // 匿名、认证或自动访问模式。
    Mirror string `json:"mirror"` // 固定入口域名。
    Route string `json:"route"` // 固定播放线路。
    Resolution string `json:"resolution"` // 画质偏好。
    Auth []uavAuth `json:"auth"` // 仅供快照传递断言的虚构会话。
}

// recordOptions 仅记录选项、域名和不可逆摘要，不记录Cookie或UA原文。
func recordOptions(directory string, input request) {
    if input.Action != "search" && input.Action != "resolve" { return }
    options := input.UAVOptions
    if options == nil { options = &uavOptions{} }
    hosts := []string{}
    digests := []string{}
    for _, auth := range options.Auth {
        hosts = append(hosts,auth.Host)
        body,_ := json.Marshal(auth)
        sum := sha256.Sum256(body)
        digests = append(digests,hex.EncodeToString(sum[:]))
    }
    file,err := os.OpenFile(filepath.Join(directory,"options.jsonl"),os.O_APPEND|os.O_CREATE|os.O_WRONLY,0600)
    if err != nil { os.Exit(2) }
    _ = json.NewEncoder(file).Encode(map[string]any{"action":input.Action,"site":input.Site,"videoId":input.VideoID,"accessMode":options.AccessMode,"mirror":options.Mirror,"route":options.Route,"resolution":options.Resolution,"authHosts":hosts,"authDigests":digests,"allowPrivate":input.AllowPrivate,"proxyMatchesEnvironment":input.Proxy!="" && input.Proxy==os.Getenv("HTTPS_PROXY")})
    _ = file.Close()
}

// record 只保存样例动作和编号，不保存网址、令牌或搜索词。
func record(directory string, action string, id string) {
    file, err := os.OpenFile(filepath.Join(directory,"calls.jsonl"),os.O_APPEND|os.O_CREATE|os.O_WRONLY,0600)
    if err != nil { os.Exit(2) }
    _ = json.NewEncoder(file).Encode(map[string]string{"action":action,"videoId":id})
    _ = file.Close()
}

// main 同时模拟固定桥接和下载器协议，实际视频及后处理仍由真实FFmpeg生成与校验。
func main() {
    executable, err := os.Executable()
    if err != nil { os.Exit(2) }
    directory := filepath.Dir(executable)
    downloader := false
    outputPath := ""
    for index, value := range os.Args[1:] {
        if value == "--version" { _, _ = os.Stdout.WriteString("2026.10.26\n"); return }
        if value == "--load-info-json" { downloader = true }
        if (value == "--output" || value == "-o") && index+2 < len(os.Args) { outputPath = os.Args[index+2] }
    }
    var input request
    if json.NewDecoder(io.LimitReader(os.Stdin, 1<<20)).Decode(&input) != nil { os.Exit(2) }
    if downloader {
        if os.Getenv("HTTPS_PROXY") == "" || outputPath == "" { os.Exit(3) }
        media, err := url.Parse(input.URL)
        if err != nil { os.Exit(2) }
        id := input.ID
        if id == "" { id = strings.TrimSuffix(path.Base(media.Path),".mp4") }
        record(directory,"download",id)
        if id == "1105" { os.Exit(4) }
        if id == "1104" {
            flag := filepath.Join(directory,"supjav-first-download-failed")
            if _, err := os.Stat(flag); os.IsNotExist(err) {
                if os.WriteFile(flag,[]byte("controlled failure"),0600) != nil { os.Exit(5) }
                os.Exit(4)
            }
        }
        if id == "1008" { if _, err := os.Stat(filepath.Join(directory,"fail-download")); err == nil { os.Exit(4) } }
        if id == "1009" { time.Sleep(45*time.Second) }
        outputPath = strings.ReplaceAll(outputPath,"%(ext)s","mp4")
        if id == "1007" { return }
        if id == "1006" { if os.WriteFile(outputPath,[]byte("invalid video"),0600) != nil { os.Exit(5) }; return }
        fixtureName := "fixture.mp4"
        if input.Protocol == "m3u8_native" { fixtureName = "fixture.ts" }
        source, err := os.Open(filepath.Join(directory,fixtureName))
        if err != nil { os.Exit(5) }
        defer source.Close()
        target, err := os.Create(outputPath)
        if err != nil { os.Exit(5) }
        if _, err := io.Copy(target,source); err != nil { os.Exit(5) }
        if target.Close() != nil { os.Exit(5) }
        return
    }
    record(directory,input.Action,input.VideoID)
    recordOptions(directory,input)
    var output any
    switch input.Action {
    case "probe":
        output = map[string]any{"version":"3.8.8","commit":"cf41621c10555786632c2d95eb97d7059677ce47","protocolVersion":1}
    case "search":
        if os.Getenv("HTTPS_PROXY") == "" { os.Exit(3) }
        if input.Query == "error" {
            _ = json.NewEncoder(os.Stdout).Encode(map[string]string{"error":"视频站点暂时无法完成本页搜索"})
            return
        }
        if input.Query == "slow" { time.Sleep(3*time.Second) }
        items := []map[string]any{}
        if input.Query != "empty" && input.Page == 1 {
            items = append(items,map[string]any{"videoId":"1001","title":"本地样例视频：搜索 / 下载 [中文标题]","duration":"00:02"})
            items = append(items,map[string]any{"videoId":"1002","title":"第二部样例视频","duration":""})
        } else if input.Query != "empty" && input.Page == 2 { items = append(items,map[string]any{"videoId":"1003","title":"后续页样例视频","duration":"00:02"}) }
        if input.Site == "huangguo" { for _, item := range items { item["videoId"] = "huangguo-42-ep-" + map[string]string{"1001":"1","1002":"2","1003":"3"}[item["videoId"].(string)] } }
        if input.Site == "supjav" { for _, item := range items { item["videoId"] = map[string]string{"1001":"1101","1002":"1102","1003":"1103"}[item["videoId"].(string)] } }
        output = map[string]any{"site":input.Site,"query":input.Query,"page":input.Page,"hasNext":input.Query!="empty"&&input.Page==1,"items":items}
    case "resolve":
        if os.Getenv("HTTPS_PROXY") == "" { os.Exit(3) }
        if input.VideoID == "1999" {
            _ = json.NewEncoder(os.Stdout).Encode(map[string]string{"error":"视频站点拒绝了当前视频编号"})
            return
        }
        if input.VideoID == "1998" {
            _ = json.NewEncoder(os.Stdout).Encode(map[string]string{"error":"视频详情失败，位置 /private-state/token=fixture-secret"})
            return
        }
        output = map[string]any{"site":input.Site,"videoId":input.VideoID,"title":"本地样例视频 "+input.VideoID,"mediaUrl":"https://example.com/uav/"+input.VideoID+".mp4","headers":map[string]string{},"manifest":""}
        if input.VideoID == "1001" { output.(map[string]any)["title"] = "本地样例视频：搜索 / 下载 [中文标题]" }
        if input.VideoID == "1010" { output.(map[string]any)["title"] = strings.Repeat("中",200) }
        if input.Site == "huangguo" {
            output.(map[string]any)["mediaUrl"] = "https://example.com/uav/fixture.m3u8"
            output.(map[string]any)["manifest"] = "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:2,\nhttps://example.com/uav/segment.ts\n#EXT-X-ENDLIST\n"
        }
        if input.Site == "supjav" {
            if input.SourceOffset < 0 || input.SourceOffset > 6 { os.Exit(2) }
            output.(map[string]any)["sourceIndex"] = 6
            if (input.VideoID == "1104" || input.VideoID == "1105") && input.SourceOffset == 0 {
                output.(map[string]any)["sourceIndex"] = 0
                output.(map[string]any)["mediaUrl"] = "https://example.com/uav/fixture.m3u8"
                output.(map[string]any)["manifest"] = "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:2,\nhttps://example.com/uav/segment.ts\n#EXT-X-ENDLIST\n"
            }
            if input.UAVOptions != nil && input.UAVOptions.Route != "" && input.UAVOptions.Route != "auto" {
                slot,ok := map[string]int{"EVS":0,"FST":1,"VAS":2,"LUC":3,"VOE":4,"TV":5,"ST":6}[input.UAVOptions.Route]
                if !ok { os.Exit(2) }
                output.(map[string]any)["sourceIndex"] = slot
                if slot != 6 {
                    output.(map[string]any)["mediaUrl"] = "https://example.com/uav/fixture.m3u8"
                    output.(map[string]any)["manifest"] = "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:2,\nhttps://example.com/uav/segment.ts\n#EXT-X-ENDLIST\n"
                }
            }
        } else if input.UAVURL != "" && input.Site != "jable" && input.Site != "missav" && input.Site != "hanime1" && input.Site != "huangguo" {
            output.(map[string]any)["mediaUrl"] = "https://example.com/uav/fixture.m3u8"
            output.(map[string]any)["manifest"] = "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:2,\nhttps://example.com/uav/segment.ts\n#EXT-X-ENDLIST\n"
        }
    default:
        os.Exit(2)
    }
    if json.NewEncoder(os.Stdout).Encode(output) != nil { os.Exit(2) }
}
'''  # 仅验证正式协议和状态机，不能证明真实Python、yt-dlp或公网站点工作正常。


class UAVHarness(CollectionHarness):
    """管理真实收集服务、离线固定工具和真实可解码视频。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """先生成受控工具和MP4，再启动任何来源线程。"""
        self.fixture_dir: Path = root / 'fixture-tool'  # 本次所有生成源码和二进制的隔离位置。
        self.fixture_dir.mkdir()
        source = self.fixture_dir / 'main.go'
        source.write_text(FIXTURE_GO, encoding='utf-8')
        self.fixture_binary: Path = self.fixture_dir / ('uav-fixture.exe' if os.name == 'nt' else 'uav-fixture')  # 固定受信协议样例。
        subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/project_env.py'), '--', 'go', 'build', '-o', str(self.fixture_binary), str(source)], cwd=ROOT, check=True, timeout=180)
        subprocess.run([str(args.ffmpeg.resolve()), '-hide_banner', '-loglevel', 'error', '-nostdin', '-f', 'lavfi', '-i', 'testsrc2=size=160x90:rate=12', '-t', '2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(self.fixture_dir / 'fixture.mp4')], check=True, timeout=30)
        subprocess.run([str(args.ffmpeg.resolve()), '-hide_banner', '-loglevel', 'error', '-nostdin', '-i', str(self.fixture_dir / 'fixture.mp4'), '-c', 'copy', '-f', 'mpegts', str(self.fixture_dir / 'fixture.ts')], check=True, timeout=30)
        args.ytdlp = self.fixture_binary
        super().__init__(args, root)
        self.worker_env.update({
            'NAS_COLLECTION_WORKER_UAV_ENABLED': 'true',  # 显式开启本次固定视频样例。
            'NAS_COLLECTION_WORKER_UAV_PYTHON': str(self.fixture_binary),  # 受信协议替身，不执行Python或联网。
        })
        # 用远超隔离卷余量的硬上限复现生产条件，确认小视频不被未知总大小预留拒绝。
        uav_budget: str = str(1 << 40)  # 1 TiB 仅作为单任务硬上限，不代表样例实际写入量。
        self.worker_env['NAS_COLLECTION_WORKER_MAX_BYTES'] = uav_budget
        self.env['NAS_COLLECTION_MAX_BYTES'] = uav_budget
        self.credentials: dict[str, str] = {'username': 'uav-verify', 'password': generate_password()}  # 仅保存到本次私有文件供浏览器登录。

    def initialize(self) -> dict[str, Any]:
        """启动真实服务，创建本次专用用户和视频来源。"""
        self.start_worker()
        self.start()
        self.client.json('/api/setup', 'POST', self.credentials)
        private = self.root / 'app-credentials.json'
        private.write_text(json.dumps(self.credentials), encoding='utf-8')
        if os.name != 'nt':
            private.chmod(0o600)
        return self.source('uav', 'UAV 隔离视频样例')

    def worker_request(self, path: str, method: str = 'GET', data: dict[str, Any] | None = None, authenticated: bool = True) -> tuple[int, dict[str, Any]]:
        """直接检查worker令牌认证，不回显认证或原始工具输出。"""
        headers: dict[str, str] = {'Content-Type': 'application/json'}  # 固定JSON协议。
        if authenticated:
            headers['Authorization'] = 'Bearer ' + self.token_file.read_text(encoding='utf-8').strip()
        request = urllib.request.Request(self.worker_base + path, data=None if data is None else json.dumps(data).encode(), headers=headers, method=method)
        try:
            response = urllib.request.urlopen(request, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read(1 << 20))

    def set_source_enabled(self, source: dict[str, Any], enabled: bool) -> dict[str, Any]:
        """经正式完整表单更新来源，保留实际修订号。"""
        body: dict[str, Any] = {key: source[key] for key in ('kind', 'name', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}
        body['enabled'] = enabled
        return self.client.json('/api/collection/sources/' + source['id'], 'PATCH', body)['source']

    def preview(self, source: dict[str, Any], video_id: str, site: str = 'jable') -> dict[str, Any]:
        """只读取选定站点和编号的元数据，不启动下载器。"""
        return self.client.json('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': site, 'videoId': video_id})['preview']

    def create(self, source: dict[str, Any], video_id: str, site: str = 'jable') -> tuple[dict[str, Any], dict[str, Any]]:
        """先取有效预览再以稳定UUID创建视频任务。"""
        preview = self.preview(source, video_id, site)
        body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'video', 'createLibrary': True, 'libraryId': 0}
        return self.client.json('/api/collection/tasks', 'POST', body)['task'], body

    def download_count(self, video_id: str) -> int:
        """读取本次样例下载调用数，核验幂等和取消是否真正触发。"""
        file = self.fixture_dir / 'calls.jsonl'
        calls: list[dict[str, str]] = [json.loads(line) for line in file.read_text(encoding='utf-8').splitlines() if line] if file.exists() else []
        return sum(item['action'] == 'download' and item['videoId'] == video_id for item in calls)

    def verify_video(self, task: dict[str, Any]) -> None:
        """确认真实视频以获取标题入库，继续使用鉴权Range读取。"""
        client = self.client
        client.check(task['importState'] == 'imported' and len(task['itemIds']) == 1, '实际视频校验、发布和扫描后才关联一个入库项目')
        item_id = task['itemIds'][0]
        item: dict[str, Any] = client.json(f'/api/items/{item_id}')['item']  # 读取实际扫描条目，不以任务标题代替入库证据。
        client.check(item['type'] == 'video', 'UAV产物固定导入视频库')
        client.check(item['title'] == task['title'], '入库视频名称严格等于插件获取并持久化的标题')
        client.check(Path(item['relativePath']).name == 'media.mp4', '视频展示名称独立于固定安全磁盘文件名')
        status, headers, body = client.request(f'/api/items/{item_id}/file', headers={'Range': 'bytes=0-31'})
        client.check(status == 206 and len(body) == 32 and b'ftyp' in body and headers['Content-Range'].startswith('bytes 0-31/'), '真实后处理MP4通过现有Range播放接口读取')
        client.check(Client(self.base).request(f'/api/items/{item_id}/file')[0] == 401, '已发布视频继续要求会话鉴权')

    def legacy_title(self, task: dict[str, Any]) -> None:
        """仅在本次隔离数据库模拟修复前按文件名入库的历史标题。"""
        with sqlite3.connect(self.root / 'data/library.db') as database:
            database.execute("UPDATE items SET title='media' WHERE id=? AND library_id=?", (task['itemIds'][0], task['libraryId']))

    def verify_title_rescan(self, task: dict[str, Any]) -> dict[str, Any]:
        """核验真实重扫与独立入库重试纠正标题并保留条目和用户状态。"""
        endpoint: str = f'/api/items/{task["itemIds"][0]}'  # 原视频条目的鉴权接口。
        self.client.json(endpoint + '/favorite', 'POST', {'favorite': True})
        self.client.json(endpoint + '/tags', 'PUT', {'tags': ['视频名称回归']})
        self.client.json(endpoint + '/progress', 'PUT', {'position': 1, 'total': 2, 'locator': 'uav-title-regression'})
        before: dict[str, Any] = self.client.json(endpoint)['item']  # 保存改名前条目和个人状态。
        self.legacy_title(task)
        job: dict[str, Any] = self.client.json(f'/api/libraries/{task["libraryId"]}/scan', 'POST', {})['job']  # 正式扫描任务。
        deadline: float = time.monotonic() + 30  # 等待本次扫描的时间上限。
        current: dict[str, Any] = {}  # 最后读取的扫描状态。
        while time.monotonic() < deadline:
            current = next((entry for entry in self.client.json('/api/jobs')['jobs'] if entry['id'] == job['id']), {})
            if current.get('status') in ('completed', 'failed', 'cancelled'):
                break
            time.sleep(.1)
        self.client.check(current.get('status') == 'completed', '旧文件名标题的修复通过真实视频扫描完成')
        after: dict[str, Any] = self.client.json(endpoint)['item']  # 按原ID读取扫描结果。
        fields: tuple[str, ...] = ('id', 'libraryId', 'relativePath', 'size', 'addedAt', 'favorite', 'tags', 'progress')  # 标题变更不应影响的字段。
        self.client.check(after['title'] == task['title'] and all(after[field] == before[field] for field in fields), '重扫纠正名称并保留原条目、路径、收藏、标签和播放进度')
        # 模拟原产物仍发布、入库失败的旧记录，通过正式动作覆盖无需补扫的早返回分支。
        self.legacy_title(task)
        with sqlite3.connect(self.root / 'data/library.db') as database:
            database.execute("UPDATE collection_tasks SET state='importing',import_state='failed',revision=revision+1 WHERE id=?", (task['id'],))
        failed: dict[str, Any] = self.client.json('/api/collection/tasks/' + task['id'])['task']  # 重试使用真实最新修订。
        self.client.json('/api/collection/tasks/' + task['id'] + '/actions', 'POST', {'action': 'retry_import', 'revision': failed['revision']})
        retried: dict[str, Any] = self.wait_collection(task['id'], lambda entry: entry['importState'] in ('imported', 'failed'))  # 已发布文件独立入库重试。
        repaired: dict[str, Any] = self.client.json(endpoint)['item']  # 原条目必须原地纠正。
        self.client.check(retried['importState'] == 'imported' and retried['itemIds'] == task['itemIds'] and repaired['title'] == task['title'], '已覆盖视频的独立入库重试恢复获取名称并保留原ID')
        self.client.check(all(repaired[field] == before[field] for field in fields) and self.download_count('1001') == 1, '名称修复不重新下载视频且用户状态保持不变')
        return before

    def run_uav(self) -> None:
        """覆盖五站搜索、黄果单集、SupJav导入、严格参数和持久任务恢复。"""
        source = self.initialize()
        client = self.client
        bridge_namespace: dict[str, Any] = runpy.run_path(str(ROOT / 'internal/collectionworker/uav_bridge.py'), run_name='uav_diagnostic_verification')
        safe_bridge_error = bridge_namespace['safe_bridge_error']
        unsafe_diagnostic: str = safe_bridge_error(ValueError('视频详情失败，位置 /private-state/token=fixture-secret'))
        controlled_diagnostic: str = safe_bridge_error(ValueError('视频详情失败\x1b[31m'))
        client.check(safe_bridge_error(ValueError('视频站点拒绝了当前视频编号')) == '视频站点拒绝了当前视频编号' and safe_bridge_error(TimeoutError('fixture timeout')) == '视频站点或媒体资源请求超时' and '/private-state/' not in unsafe_diagnostic and 'fixture-secret' not in unsafe_diagnostic and '\x1b' not in controlled_diagnostic, '桥接诊断保留安全中文原因并拒绝路径、凭据和控制字符')
        endpoint = '/api/collection/sources/' + source['id'] + '/uav/search'
        search: dict[str, Any] = {'site': 'jable', 'query': 'fixture', 'page': 1}  # 固定有界样例请求。
        client.check(Client(self.base).request(endpoint, 'POST', search)[0] == 401, '视频搜索复用管理员会话鉴权')
        client.check(client.request(endpoint, 'POST', search, {'Origin': 'https://foreign.invalid'})[0] == 403, '视频搜索拒绝跨站请求')
        client.check(self.worker_request('/v1/uav/search', 'POST', search, False)[0] == 401, 'worker视频搜索必须持有专用令牌')
        caps = client.json('/api/collection/capabilities')
        capability = next(item for item in caps['capabilities'] if item['kind'] == 'uav')
        client.check(caps['workerReady'] and capability['available'] and capability['version'] == '3.8.8', '真实worker确认固定桥接版本、下载依赖与共享根')
        client.check(client.json('/api/collection/sources/' + source['id'] + '/test', 'POST', {})['ok'], 'UAV来源测试复用真实插件能力探测')
        for site in ('jable', 'missav', 'hanime1', 'huangguo', 'supjav'):
            first = client.json(endpoint, 'POST', dict(search, site=site))
            client.check(first['site'] == site and first['page'] == 1 and first['hasNext'] and len(first['items']) == 2 and 'total' not in first, site + '搜索只返回当前页和下一页提示，不编造总数')
            if site == 'huangguo':
                client.check([item['videoId'] for item in first['items']] == ['huangguo-42-ep-1', 'huangguo-42-ep-2'], '黄果搜索以作品和集号组成的规范单集编号选择')
                later = client.json(endpoint, 'POST', dict(search, site=site, page=2))
                client.check(not later['hasNext'] and later['items'][0]['videoId'] == 'huangguo-42-ep-3', '黄果后续页保留实际单集编号与分页语义')
            if site == 'supjav':
                later = client.json(endpoint, 'POST', dict(search, site=site, page=2))
                client.check(first['items'][0]['videoId'] == '1101' and not later['hasNext'] and later['items'][0]['videoId'] == '1103', 'SupJav搜索保留规范视频编号和真实分页契约')
                client.check(client.json(endpoint, 'POST', dict(search, site=site, query='empty'))['items'] == [], 'SupJav空搜索返回空数组')
                client.check(client.request(endpoint, 'POST', dict(search, site=site, query='error'))[0] == 502, 'SupJav站点失败不伪装成空结果')
        second = client.json(endpoint, 'POST', dict(search, page=2))
        client.check(not second['hasNext'] and second['items'][0]['videoId'] == '1003' and isinstance(second['items'][0]['duration'], str), '第二页保持视频编号和时长的字符串类型')
        client.check(client.json(endpoint, 'POST', dict(search, query='empty'))['items'] == [], '成功空搜索返回空数组')
        search_status, _, search_body = client.request(endpoint, 'POST', dict(search, query='error'))
        search_error: str = json.loads(search_body).get('error', '')
        client.check(search_status == 502 and search_error == '视频站点暂时无法完成本页搜索' and client.request('/api/libraries')[0] == 200, '站点搜索诊断保留具体原因且应用会话保持有效')
        preview_status, _, preview_body = client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'jable', 'videoId': '1999'})
        preview_error: str = json.loads(preview_body).get('error', '')
        client.check(preview_status == 422 and preview_error == '视频站点拒绝了当前视频编号', 'UAV预览诊断从worker执行端完整传递到应用API')
        unsafe_status, _, unsafe_body = client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'jable', 'videoId': '1998'})
        unsafe_error: str = json.loads(unsafe_body).get('error', '')
        worker_events: list[dict[str, Any]] = [json.loads(line) for line in (self.root / 'worker.log').read_text(encoding='utf-8').splitlines() if line.startswith('{')]
        application_events: list[dict[str, Any]] = [json.loads(line) for line in (self.root / 'application.log').read_text(encoding='utf-8').splitlines() if line.startswith('{')]
        search_log: dict[str, Any] | None = next((event for event in worker_events if event.get('msg') == '视频搜索未完成' and event.get('site') == 'jable' and event.get('page') == 1), None)
        preview_log: dict[str, Any] | None = next((event for event in worker_events if event.get('msg') == 'UAV视频预览失败' and event.get('videoId') == '1999'), None)
        unsafe_log: dict[str, Any] | None = next((event for event in worker_events if event.get('msg') == 'UAV视频预览失败' and event.get('videoId') == '1998'), None)
        application_search_log: dict[str, Any] | None = next((event for event in application_events if event.get('msg') == 'UAV视频搜索被执行端拒绝' and event.get('site') == 'jable' and event.get('page') == 1), None)
        application_preview_log: dict[str, Any] | None = next((event for event in application_events if event.get('msg') == 'UAV视频预览被执行端拒绝' and event.get('videoId') == '1999'), None)
        application_unsafe_log: dict[str, Any] | None = next((event for event in application_events if event.get('msg') == 'UAV视频预览被执行端拒绝' and event.get('videoId') == '1998'), None)
        client.check(search_log is not None and search_log.get('reason') == search_error and 'query' not in search_log, 'worker搜索日志记录具体原因但不记录关键词')
        client.check(preview_log is not None and preview_log.get('reason') == preview_error and preview_log.get('site') == 'jable', 'worker预览日志记录具体原因、站点和视频编号')
        client.check(application_search_log is not None and application_search_log.get('reason') == search_error and 'query' not in application_search_log, '应用搜索日志复用具体诊断且不记录关键词')
        client.check(application_preview_log is not None and application_preview_log.get('reason') == preview_error and application_preview_log.get('videoId') == '1999', '应用预览日志记录具体原因、站点和视频编号')
        client.check(unsafe_status == 422 and '/private-state/' not in unsafe_error and 'fixture-secret' not in unsafe_error and unsafe_log is not None and '/private-state/' not in str(unsafe_log.get('reason', '')) and 'fixture-secret' not in str(unsafe_log.get('reason', '')) and application_unsafe_log is not None and '/private-state/' not in str(application_unsafe_log.get('reason', '')) and 'fixture-secret' not in str(application_unsafe_log.get('reason', '')), '不安全预览诊断不会进入API、worker或应用日志')
        for invalid in (dict(search, site='unknown'), dict(search, query=''), dict(search, query='a\nb'), dict(search, query='字' * 121), dict(search, page=-1), dict(search, page=1001), dict(search, command='arbitrary')):
            client.check(client.request(endpoint, 'POST', invalid)[0] == 400, '搜索拒绝不支持站点、无效关键词页码或附加命令')
        for video_id in ('../escape', 'https://example.com/video', 'x/y', 'a' * 201, '１２'):
            client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'jable', 'videoId': video_id})[0] == 400, '预览编号不能携带URL路径或非规范文本')
        for video_id in ('fc2', 'FC2', '1pondo', '1PONDO'):
            client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'missav', 'videoId': video_id})[0] == 400, 'MissAV分类入口不能作为单条视频预览')
        for video_id in ('42', 'huangguo-42', 'huangguo-42-ep-0', 'huangguo-042-ep-1', 'huangguo-42-ep-01', 'huangguo-9223372036854775808-ep-1', 'huangguo-42-ep-2147483648'):
            client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'huangguo', 'videoId': video_id})[0] == 400, '黄果拒绝整剧、缺集号、前导零及越界编号')
        for video_id in ('0', '01', '-1', 'abc123', '1101.html', 'https://supjav.com/1101.html', '１２'):
            client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'supjav', 'videoId': video_id})[0] == 400, 'SupJav拒绝非规范数字编号和网址输入')
        for extra in ({'url': 'https://example.com'}, {'rootId': 'fixture-local'}, {'externalUrl': 'https://example.com'}, {'path': 'escape'}):
            body: dict[str, Any] = {'kind': 'uav', 'name': '拒绝无关配置', 'enabled': True, 'rootId': '', 'path': '', 'allowPrivate': False, 'refreshMinutes': 30, 'outputProfile': 'video', 'externalUrl': ''}
            body.update(extra)
            client.check(client.request('/api/collection/sources', 'POST', body)[0] == 400, '固定插件来源拒绝网址和目录等隐藏参数')
        preview = self.preview(source, '1001')
        client.check(preview['kind'] == 'uav' and preview['profile'] == 'video' and preview['files'] == [] and self.download_count('1001') == 0, '预览固定视频类型，只取元数据且不下载媒体')
        client.check(preview['title'] == client.json(endpoint, 'POST', search)['items'][0]['title'], '中文标点与路径字符样例在搜索和预览中保留相同获取名称')
        client.check(self.preview(source, '1010')['title'] == '中' * 200, '合法长中文视频标题在搜索与预览边界保持兼容')
        huangguo_preview = self.preview(source, 'huangguo-42-ep-1', 'huangguo')
        client.check(huangguo_preview['files'] == [] and self.download_count('huangguo-42-ep-1') == 0 and 'mediaUrl' not in huangguo_preview and 'cdn' not in huangguo_preview, '黄果预览不获取媒体，不向浏览器暴露CDN资料')
        body = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}
        client.check(client.request('/api/collection/tasks', 'POST', body)[0] == 400, 'UAV预览不能改用非视频类型')
        source = self.set_source_enabled(source, False)
        client.check(client.request(endpoint, 'POST', search)[0] == 409, '来源停用禁止新搜索')
        client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'uavSite': 'jable', 'videoId': '1001'})[0] == 409, '来源停用禁止新预览')
        client.check(client.request('/api/collection/tasks', 'POST', dict(body, contentType='video'))[0] == 409, '来源修订后的旧预览失效')
        source = self.set_source_enabled(source, True)
        task, accepted = self.create(source, '1001')
        client.check(client.json('/api/collection/tasks', 'POST', accepted)['task']['id'] == task['id'], '未知提交结果复用原UUID定位同一持久任务')
        client.check(client.request('/api/collection/tasks', 'POST', dict(accepted, requestId=str(uuid.uuid4())))[0] == 409, '同一视频的新请求明确冲突')
        imported = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_video(imported)
        preserved: dict[str, Any] = self.verify_title_rescan(imported)  # 后续重启继续核对相同用户状态。
        long_task, _ = self.create(source, '1010')
        long_imported: dict[str, Any] = self.wait_collection(long_task['id'], lambda item: item['importState'] in ('imported', 'failed'))  # 超过旧512字节限制的真实视频下载入库。
        self.verify_video(long_imported)
        client.check(long_imported['title'] == '中' * 200, '600字节中文视频名称在实际下载入库后完整保留')
        client.check(imported['importState'] == 'imported', '视频实际体积小于硬上限时不因暂存卷低于上限而误判空间不足')
        client.check(self.download_count('1001') == 1, '重复提交只启动一次下载器')
        client.check(bool(client.json('/api/collection/tasks/' + task['id'] + '/events')['events']), 'UAV沿用原任务中文持久事件流')
        huangguo_task, _ = self.create(source, 'huangguo-42-ep-1', 'huangguo')
        huangguo_imported = self.wait_collection(huangguo_task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_video(huangguo_imported)
        client.check(self.download_count('huangguo-42-ep-1') == 1, '黄果任务只下载选择的单集，复用原发布入库门禁')
        supjav_preview = self.preview(source, '1101', 'supjav')
        client.check(supjav_preview['files'] == [] and self.download_count('1101') == 0 and 'mediaUrl' not in supjav_preview and 'headers' not in supjav_preview, 'SupJav预览仅含公开元数据且不下载媒体')
        supjav_task, supjav_accepted = self.create(source, '1101', 'supjav')
        client.check(client.json('/api/collection/tasks', 'POST', supjav_accepted)['task']['id'] == supjav_task['id'], 'SupJav重复提交定位同一持久任务')
        supjav_imported = self.wait_collection(supjav_task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_video(supjav_imported)
        client.check(self.download_count('1101') == 1, 'SupJav只获取所选视频并完成原发布扫描流程')
        fallback, _ = self.create(source, '1104', 'supjav')
        fallback = self.wait_collection(fallback['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_video(fallback)
        client.check(self.download_count('1104') == 2, 'SupJav首线路获取失败后清理旧产物并改用后续线路')
        exhausted, _ = self.create(source, '1105', 'supjav')
        exhausted = self.wait_collection(exhausted['id'], lambda item: item['state'] == 'failed')
        client.check(self.download_count('1105') == 2 and not exhausted['itemIds'] and not (self.worker_root / 'complete' / exhausted['id']).exists(), 'SupJav全部候选线路获取失败时不发布或入库')
        for video_id in ('1006', '1007'):
            failed, _ = self.create(source, video_id)
            failed = self.wait_collection(failed['id'], lambda item: item['state'] == 'failed')
            client.check(not failed['itemIds'] and not (self.worker_root / 'complete' / failed['id']).exists(), '损坏或缺失视频不能通过后处理及发布门禁')
        flag = self.fixture_dir / 'fail-download'
        flag.write_text('controlled failure', encoding='utf-8')
        client.check(not source['allowPrivate'], 'UAV来源默认不授权NAS私网')
        source = self.set_source_enabled(dict(source, allowPrivate=True), True)
        saved_source = next(entry for entry in client.json('/api/collection/sources')['sources'] if entry['id'] == source['id'])
        client.check(saved_source['allowPrivate'], 'UAV私网授权可保存并重新读取')
        client.check(client.request(endpoint, 'POST', dict(search, allowPrivate=True))[0] == 400, 'UAV公开搜索不能直接注入私网权限')
        client.json(endpoint, 'POST', search)
        observations = [json.loads(line) for line in (self.fixture_dir / 'options.jsonl').read_text(encoding='utf-8').splitlines()]
        client.check(observations[-1]['allowPrivate'] and observations[-1]['proxyMatchesEnvironment'], 'UAV搜索使用来源授权且桥接与进程环境选择同一代理')
        retry, _ = self.create(source, '1008')
        retry = self.wait_collection(retry['id'], lambda item: item['state'] == 'failed')
        worker_record = json.loads((self.worker_root / 'private-state' / (retry['id'] + '.json')).read_text(encoding='utf-8'))
        client.check(worker_record['request']['allowPrivate'], 'UAV预览授权冻结进执行端持久任务')
        source = self.set_source_enabled(dict(source, allowPrivate=False), True)
        flag.unlink()
        client.json('/api/collection/tasks/' + retry['id'] + '/actions', 'POST', {'action': 'retry', 'revision': retry['revision']})
        retried = self.wait_collection(retry['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        client.check(retried['importState'] == 'imported' and self.download_count('1008') == 2, '明确失败任务沿用原操作重试并完成入库')
        observations = [json.loads(line) for line in (self.fixture_dir / 'options.jsonl').read_text(encoding='utf-8').splitlines()]
        client.check(all(entry['allowPrivate'] and entry['proxyMatchesEnvironment'] for entry in observations if entry.get('videoId') == '1008'), 'UAV来源关闭私网后已提交任务重试保持原授权与一致代理')
        canceled, _ = self.create(source, '1009')
        deadline = time.monotonic() + 15
        while self.download_count('1009') == 0 and time.monotonic() < deadline:
            time.sleep(.1)
        client.check(self.download_count('1009') == 1, '慢速下载真正启动后再验证取消')
        canceled = client.json('/api/collection/tasks/' + canceled['id'])['task']
        client.json('/api/collection/tasks/' + canceled['id'] + '/actions', 'POST', {'action': 'cancel', 'revision': canceled['revision']})
        canceled = self.wait_collection(canceled['id'], lambda item: item['state'] == 'canceled', timeout=25)
        client.check(not canceled['itemIds'] and not (self.worker_root / 'complete' / canceled['id']).exists(), '取消中的视频不会发布或入库')
        local_root = next(item['id'] for item in caps['roots'] if Path(item['path']).resolve() == (self.root / 'media').resolve())
        original = self.collect(self.source('local', '原本地收集兼容样例', rootId=local_root, path='music'))
        with sqlite3.connect(self.root / 'data/library.db') as database:
            client.check(database.execute('PRAGMA user_version').fetchone()[0] == CURRENT_SCHEMA_VERSION and database.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'UAV保持schema 12且数据库完整')
        self.stop()
        self.legacy_title(imported)
        self.legacy_title(long_imported)
        self.stop_worker()
        self.start_worker()
        self.start()
        client.json('/api/login', 'POST', self.credentials)
        restored = client.json('/api/collection/tasks/' + task['id'])['task']
        client.check(restored['itemIds'] == imported['itemIds'] and restored['importState'] == 'imported', '主服务与worker重启后视频任务关联仍保留')
        deadline = time.monotonic() + 15
        repaired_items: list[dict[str, Any]] = []  # 同时核对普通标题和长中文标题的历史纠正。
        while time.monotonic() < deadline:
            repaired_items = [client.json(f'/api/items/{entry["itemIds"][0]}')['item'] for entry in (restored, long_imported)]
            if all(item['title'] == entry['title'] for item, entry in zip(repaired_items, (restored, long_imported))):
                break
            time.sleep(.1)
        client.check(all(item['title'] == entry['title'] for item, entry in zip(repaired_items, (restored, long_imported))), '发布复核自动纠正历史视频与长中文名称，无需重新下载或手动扫描')
        client.check(all(repaired_items[0][field] == preserved[field] for field in ('id', 'relativePath', 'size', 'favorite', 'tags', 'progress')), '历史视频名称修正保持个人收藏、标签和播放进度')
        client.check(client.json('/api/collection/tasks', 'POST', accepted)['task']['id'] == task['id'] and self.download_count('1001') == 1, '重启后原请求不会再次下载')
        client.check(client.json('/api/collection/tasks', 'POST', supjav_accepted)['task']['id'] == supjav_task['id'] and self.download_count('1101') == 1 and client.json('/api/collection/tasks/' + supjav_task['id'])['task']['itemIds'] == supjav_imported['itemIds'], 'SupJav重启后保留原任务和入库关联且不重复获取')
        client.check(client.json('/api/collection/tasks/' + original['id'])['task']['importState'] == 'imported', '旧本地收集任务重启后保持兼容')
        self.stop_worker()
        self.worker_env['NAS_COLLECTION_WORKER_UAV_ENABLED'] = 'false'
        self.start_worker()
        disabled = client.json('/api/collection/capabilities')
        client.check(disabled['workerReady'] and not next(item for item in disabled['capabilities'] if item['kind'] == 'uav')['available'], '关闭插件仅禁用UAV能力')
        client.check(client.request(endpoint, 'POST', search)[0] == 503, '禁用插件时搜索明确不可用')
        self.stop_worker()
        self.worker_env['NAS_COLLECTION_WORKER_UAV_ENABLED'] = 'true'
        self.worker_env['NAS_COLLECTION_WORKER_UAV_PYTHON'] = str(self.fixture_dir / 'missing-python.exe')
        self.start_worker()
        missing = client.json('/api/collection/capabilities')
        client.check(missing['workerReady'] and not next(item for item in missing['capabilities'] if item['kind'] == 'uav')['available'], '缺可选解释器不妨碍worker基础启动')
        self.stop_worker()
        unavailable = client.json('/api/collection/capabilities')
        client.check(not unavailable['workerReady'] and bool(unavailable['workerReason']), '执行端离线有明确原因')
        client.check(client.request(f'/api/items/{restored["itemIds"][0]}/file', 'HEAD')[0] == 200, '插件关闭或执行端离线仍可播放已发布视频')
        print(f'UAV协议集成验证通过：{client.passed}项；真实应用、worker及FFmpeg，桥接与下载器为离线协议样例。', flush=True)

    def serve_uav(self) -> None:
        """保留本次自有实例供浏览器验收，凭据不打印。"""
        source = self.initialize()
        info: dict[str, str] = {'base': self.base, 'root': str(self.root), 'sourceId': source['id'], 'credentialFile': str(self.root / 'app-credentials.json'), 'stopFile': str(self.root / 'stop')}
        (self.root / 'browser.json').write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')
        print(json.dumps(info, ensure_ascii=False), flush=True)
        while not (self.root / 'stop').exists():
            time.sleep(.5)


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

    def run_uav(self) -> None:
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
        for site in ("jable", "missav", "hanime1", "supjav"):
            site_search: dict[str, Any] = client.json(endpoint, "POST", dict(search, site=site))
            client.check(site_search["site"] == site and len(site_search["items"]) == 2, site + "关键词搜索返回可验证的固定解析结果")
            video_id: str = site_search["items"][1]["videoId"]
            site_preview: dict[str, Any] = self.selected_preview(source, site, video_id=video_id)
            client.check(site_preview["kind"] == "uav" and site_preview["files"] == [] and "mediaUrl" not in site_preview, site + "搜索结果可预览且不泄露临时媒体地址")
            site_task, _ = self.submit_preview(site_preview)
            site_task = self.wait_collection(site_task["id"], lambda item: item["importState"] == "imported" or item["state"] == "failed")
            self.verify_video(site_task)
            request: dict[str, Any] = self.persisted_request(site_task)
            client.check(request["videoId"] == video_id, site + "预览任务保留搜索选中的视频身份并完成获取")
        for site, url in LEGACY_URLS.items():
            legacy_preview = self.selected_preview(source, site, raw_url=url, options={"resolution": "lowest"})
            client.check(legacy_preview["kind"] == "uav" and legacy_preview["files"] == [] and "mediaUrl" not in legacy_preview, site + "固定链接可预览且不泄露媒体地址")
            legacy_task, _ = self.submit_preview(legacy_preview)
            legacy_task = self.wait_collection(legacy_task["id"], lambda item: item["importState"] == "imported" or item["state"] == "failed")
            self.verify_video(legacy_task)
            request: dict[str, Any] = self.persisted_request(legacy_task)
            client.check(request["videoId"] == hashlib.sha256(url.encode()).hexdigest() and request["uavUrl"] == url, site + "规范URL身份冻结在真实获取与入库任务中")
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
    """只创建.runtime下全新隔离根，所有子进程继承仓库缓存约束。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=('core', 'access'), default='core', help='仅执行所选场景：core基础协议；access会话、线路和兼容入口')
    parser.add_argument('--binary', type=Path, required=True, help='提前构建的真实主服务')
    parser.add_argument('--worker-binary', type=Path, required=True, help='提前构建的真实worker')
    parser.add_argument('--ffmpeg', type=Path, required=True, help='用于生成、离线重封装和解码校验的真实FFmpeg')
    parser.add_argument('--root', type=Path, help='必须为仓库.runtime/verify下不存在的隔离根')
    parser.add_argument('--serve', action='store_true', help='保留自有浏览器实例直到根目录出现stop文件')
    parser.set_defaults(rclone=None, ytdlp=None, web_url='')
    args = parser.parse_args()
    if any(not binary.is_file() for binary in (args.binary, args.worker_binary, args.ffmpeg)):
        parser.error('请提供已经构建的应用、worker和FFmpeg')
    try:
        root = new_run_root(str(args.root) if args.root is not None else None, 'uav' if args.case == 'core' else 'uav-access')
    except Blocked as error:
        parser.error(str(error))
    environment = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    harness_type: type[UAVHarness] = FullUAVHarness if args.case == 'access' else UAVHarness  # 每次只初始化一个所选场景。
    harness = harness_type(args, root)
    passed = False
    try:
        if args.serve:
            harness.serve_uav()
        else:
            print('开始UAV验证场景：' + args.case, flush=True)
            harness.run_uav()
            passed = True
    finally:
        harness.close()
        if not args.serve:
            result: dict[str, Any] = {'passed': passed, 'case': args.case, 'assertions': harness.client.passed, 'realApplication': True, 'realWorker': True, 'realFFmpeg': True, 'pythonBridgeExecuted': False, 'realYtdlpExecuted': False, 'upstreamProtocolFixture': True, 'realSiteSearch': False, 'realSiteDownload': False, 'dockerExecuted': False}
            # 只有基础场景执行过标题修复与中继登记，专项不能继承未运行的覆盖声明。
            if args.case == 'core':
                result.update({'sites': ['jable', 'missav', 'hanime1', 'huangguo', 'supjav'], 'videoTitleConsistency': passed, 'historicalVideoTitleRepair': passed, 'relayRegistrationExecuted': True, 'realRelayTransferExecuted': False})
            else:
                result['realCredentials'] = False
            (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'passed': passed, 'case': args.case, 'assertions': harness.client.passed, 'evidence': str(root)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
