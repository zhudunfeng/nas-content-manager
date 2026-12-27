"""用真实主服务与获取执行端验证漫画插件协议、任务发布和阅读；上游由本机协议样例替代。"""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
from typing import Any
import urllib.error
import urllib.request
import uuid

sys.dont_write_bytecode = True

from project_env import ROOT
from verify import Client, business_json, generate_password
from verify_baseline import Blocked, clean_environment, new_run_root
from verify_collection import CollectionHarness
from verify_schema import CURRENT_SCHEMA_VERSION


FIXTURE_GO: str = r'''// 此文件仅由隔离验证脚本生成，不编入应用或发行包。
package main

import (
    "bytes"
    "crypto/sha256"
    "encoding/json"
    "fmt"
    "image"
    "image/color"
    "image/jpeg"
    "io"
    "os"
    "path/filepath"
    "strings"
    "time"
)

// request 保存由真实执行端发来的固定插件协议。
type request struct {
    Action string `json:"action"` // 固定业务动作。
    Query string `json:"query"` // 已验证查询。
    Page int `json:"page"` // 实际页码。
    OrderBy string `json:"orderBy"` // 固定白名单排序，不作为任意上游参数。
    Time string `json:"time"` // 固定白名单时间范围。
    AlbumID string `json:"albumId"` // 已验证编号。
    ChapterIDs []string `json:"chapterIds"` // 明确选择的章节编号，省略或空值表示全本。
    OutputDir string `json:"outputDir"` // 本任务的隔离暂存目录。
    CheckpointDir string `json:"checkpointDir"` // 真实worker分配的私密进度目录。
    Binding string `json:"binding"` // 不可逆的任务与预览摘要，不写入调用日志。
    MaxBytes int64 `json:"maxBytes"` // 总字节预算。
    MaxFiles int `json:"maxFiles"` // 文件数量预算。
    Proxy string `json:"proxy"` // 真实worker分配的公网代理，不在样例中使用网络。
    JMComicAddresses json.RawMessage `json:"jmcomicAddresses"` // 来源冻结的地址配置，只记录摘要用于验证跨层透传。
}

// chapterInfo 保存固定协议样例的完整章节目录。
type chapterInfo struct {
    ID string `json:"id"` // 章节正整数编号。
    Title string `json:"title"` // 不含来源地址的中文标题。
    PageCount int `json:"pageCount"` // 完整章节页数。
}

// chapters 返回本地确定性目录，不读取任何真实漫画内容。
func chapters(albumID string) []chapterInfo {
    if albumID == "1017" { return []chapterInfo{{"21","与漫画主标题不同的单章名",2}} }
    if albumID == "1010" { return []chapterInfo{{"11","第一章：两页样例",2},{"12","第二章：三页样例",3},{"13","第三章：进度样例",3}} }
    if albumID == "1011" { return []chapterInfo{{"11","可下载的小章节",2},{"12","超预算的大章节",1500}} }
    if albumID == "1020" { return []chapterInfo{{"11","默认预算边界1500页",1500}} }
    if albumID == "1021" { return []chapterInfo{{"11","默认预算溢出1501页",1501}} }
    if albumID == "1022" { return []chapterInfo{{"11","自定义预算1600页",1600}} }
    return []chapterInfo{{"11","第一章：隔离样例",2},{"12","第二章：隔离样例",2}}
}

// selected 保留上游顺序，元数据阶段也返回完整目录用于验证执行端选章校验。
func selected(directory []chapterInfo, ids []string) []string {
    result := []string{}
    for _, chapter := range directory {
        include := len(ids) == 0
        for _, id := range ids { if id == chapter.ID { include = true } }
        if include { result = append(result,chapter.ID) }
    }
    return result
}

// progress 在媒体目录之外原子保存四字段页面进度，不包含路径或凭据。
func progress(input request, completed int, total int, bytes int64) {
    if input.CheckpointDir == "" { return }
    if len(input.Binding) != 64 || strings.Trim(input.Binding,"0123456789abcdef") != "" { os.Exit(6) }
    if os.MkdirAll(input.CheckpointDir,0700) != nil { os.Exit(6) }
    body, err := json.Marshal(map[string]any{"completedPages":completed,"totalPages":total,"bytes":bytes,"reusedPages":0})
    if err != nil { os.Exit(6) }
    temporary := filepath.Join(input.CheckpointDir,"progress.json.tmp")
    if os.WriteFile(temporary,body,0600) != nil { os.Exit(6) }
    // Windows读取快照时可能短暂持有不共享删除的句柄；只对本任务原子替换做有界等待。
    for attempt := 0; attempt < 25; attempt++ {
        if err := os.Rename(temporary,filepath.Join(input.CheckpointDir,"progress.json")); err == nil { return } else if !os.IsPermission(err) { os.Exit(6) }
        time.Sleep(20*time.Millisecond)
    }
    os.Exit(6)
}

// addressStatus 用固定本地域名模拟依赖发现结果，独立于输入配置摘要。
func addressStatus(input request) map[string]any {
    addresses := map[string]any{"apiDomains":[]string{"discovered-api.example.com"},"imageDomains":[]string{"discovered-images.example.com"},"htmlDomains":[]string{},"domainServerUrls":[]string{"https://discovery.example.com/nodes"},"redirectUrl":"https://entry.example.com/go","publicationUrl":"https://publication.example.com/","autoUpdateApi":true,"autoUpdateImages":true}
    if len(input.JMComicAddresses) > 0 {
        if json.Unmarshal(input.JMComicAddresses,&addresses) != nil { os.Exit(2) }
        if enabled, _ := addresses["autoUpdateApi"].(bool); enabled { addresses["apiDomains"] = []string{"discovered-api.example.com"} }
        if enabled, _ := addresses["autoUpdateImages"].(bool); enabled { addresses["imageDomains"] = []string{"discovered-images.example.com"} }
    }
    return map[string]any{"addresses":addresses,"updatedAt":time.Now().UTC().Format(time.RFC3339Nano)}
}

// main 用固定本地图片模拟桥接协议，不执行传入的Python代码或访问站点。
func main() {
    var input request
    if json.NewDecoder(io.LimitReader(os.Stdin, 65537)).Decode(&input) != nil { os.Exit(2) }
    executable, err := os.Executable()
    if err != nil { os.Exit(2) }
    directory := filepath.Dir(executable)
    log, err := os.OpenFile(filepath.Join(directory, "calls.jsonl"), os.O_WRONLY|os.O_APPEND|os.O_CREATE, 0600)
    if err != nil { os.Exit(2) }
    addressesHash := ""
    if len(input.JMComicAddresses) > 0 {
        // 只记录规范对象的摘要，验证证据和业务日志均不出现目标地址。
        var addresses map[string]any
        if json.Unmarshal(input.JMComicAddresses,&addresses) != nil { os.Exit(2) }
        canonical, err := json.Marshal(addresses)
        if err != nil { os.Exit(2) }
        addressesHash = fmt.Sprintf("%x",sha256.Sum256(canonical))
    }
    _ = json.NewEncoder(log).Encode(map[string]any{"action":input.Action,"albumId":input.AlbumID,"page":input.Page,"orderBy":input.OrderBy,"time":input.Time,"chapterIds":input.ChapterIDs,"maxFiles":input.MaxFiles,"hasCheckpoint":input.CheckpointDir!="","hasBinding":len(input.Binding)==64,"proxyMatchesEnvironment":input.Proxy!="" && input.Proxy==os.Getenv("HTTPS_PROXY"),"addressesHash":addressesHash})
    _ = log.Close()
    var output any
    switch input.Action {
    case "probe":
        output = map[string]any{"version":"2.7.12","protocolVersion":1}
    case "addresses":
        if input.Proxy == "" { os.Exit(3) }
        if _, err := os.Stat(filepath.Join(directory,"slow-addresses")); err == nil {
            if os.WriteFile(filepath.Join(directory,"addresses-entered"),[]byte("entered"),0600) != nil { os.Exit(2) }
            time.Sleep(2*time.Second)
        }
        output = addressStatus(input)
        if fixed, err := os.ReadFile(filepath.Join(directory,"address-status-override.json")); err == nil {
            if json.Unmarshal(fixed,&output) != nil { os.Exit(2) }
        }
        if _, err := os.Stat(filepath.Join(directory,"invalid-address-status")); err == nil { output.(map[string]any)["updatedAt"] = "invalid fixture timestamp" }
    case "search":
        if input.Proxy == "" { os.Exit(3) }
        if input.Query == "error" || input.Query == "jump-error" && input.Page == 3 { os.Exit(4) }
        if input.Query == "slow" { time.Sleep(3*time.Second) }
        items := []map[string]any{}
        total := 3
        totalPages := 2
        if input.Query == "empty" { total = 0; totalPages = 0 } else if input.Query == "cover-slow" {
            total = 1
            totalPages = 1
            items = append(items,map[string]any{"albumId":"1037","title":"慢封面样例","tags":[]string{}})
        } else if input.Query == "cover-duplicate" {
            total = 2
            totalPages = 1
            items = append(items,map[string]any{"albumId":"1001","title":"重复样例甲","tags":[]string{}},map[string]any{"albumId":"1001","title":"重复样例乙","tags":[]string{}})
        } else if input.Query == "advanced" || input.Query == "1010" || input.Query == "1011" {
            total = 2
            totalPages = 1
            items = append(items,map[string]any{"albumId":"1010","title":"高级样例：章节选择与逐页进度","tags":[]string{"高级能力","三章节"}})
            items = append(items,map[string]any{"albumId":"1011","title":"超预算样例：缩小章节后下载","tags":[]string{"只读目录","1502页"}})
        } else if input.Page == 1 {
            items = append(items, map[string]any{"albumId":"1001","title":"本地样例漫画：多章顺序与中文标题","tags":[]string{"隔离样例","无真实站点"}})
            items = append(items, map[string]any{"albumId":"1002","title":"第二部样例漫画","tags":[]string{}})
        } else if input.Page == 2 { items = append(items,map[string]any{"albumId":"1003","title":"后续页样例漫画","tags":[]string{"分页"}}) }
        // 跳页样例单独提供三页，不改变旧版分页与选章验收数据。
        if input.Query == "jump" || input.Query == "jump-error" || input.Query == "jump-legacy" {
            total = 4
            totalPages = 3
            if input.Page == 3 { items = append(items,map[string]any{"albumId":"1004","title":"第三页样例漫画","tags":[]string{}}) }
        }
        search := map[string]any{"query":input.Query,"page":input.Page,"total":total,"hasNext":input.Page<totalPages,"items":items,"jmcomicAddressStatus":addressStatus(input)}
        if input.Query != "jump-legacy" { search["totalPages"] = totalPages }
        output = search
    case "cover":
        if input.Proxy == "" || input.Proxy != os.Getenv("HTTPS_PROXY") { os.Exit(3) }
        if input.AlbumID == "1036" { output = map[string][]byte{"jpeg": []byte("<!doctype html>")}; break }
        if input.AlbumID == "1037" {
            if os.WriteFile(filepath.Join(directory,"cover-entered"),[]byte("entered"),0600) != nil { os.Exit(2) }
            time.Sleep(1800*time.Millisecond)
        }
        // 与漫画分页独立编码，确认链路只接受有效封面图片。
        var cover bytes.Buffer
        if jpeg.Encode(&cover, image.NewRGBA(image.Rect(0, 0, 20, 30)), nil) != nil { os.Exit(4) }
        output = map[string][]byte{"jpeg":cover.Bytes()}
    case "album", "download":
        if input.Proxy == "" { os.Exit(3) }
        if input.Action == "album" && input.AlbumID == "1040" {
            // 模拟耗时目录，确保提交连接结束后独立预览仍能完成。
            time.Sleep(2*time.Second)
        }
        if input.AlbumID == "1999" { os.Exit(4) }
        if input.AlbumID == "1035" {
            _ = json.NewEncoder(os.Stdout).Encode(map[string]string{"error":"漫画或章节不存在，请核对编号并重新预览"})
            return
        }
        details := chapters(input.AlbumID)
        if input.AlbumID == "1012" { if _, err := os.Stat(filepath.Join(directory,"metadata-drift")); err == nil { details[0].PageCount = 1; details[1].PageCount = 3 } }
        chapterIDs := []string{}
        pageCount := 0
        for _, chapter := range details { chapterIDs = append(chapterIDs,chapter.ID); pageCount += chapter.PageCount }
        selection := selected(details,input.ChapterIDs)
        selectedPages := 0
        for _, chapter := range details { for _, id := range selection { if id == chapter.ID { selectedPages += chapter.PageCount } } }
        title := "本地样例漫画 " + input.AlbumID
        if input.AlbumID == "1001" { title = "本地样例漫画：多章顺序与中文标题" }
        if input.AlbumID == "1017" { title = "单章样例 / 原名: [中文]？" }
        files := 0
        if input.Action == "download" {
            if input.AlbumID == "1013" {
                // 错误字段和未知字段均不可信，worker 必须拒绝并回退。
                _ = json.NewEncoder(os.Stdout).Encode(map[string]string{"error":"漫画下载失败 https://private.invalid/path token=fixture-secret", "debug":"fixture-secret"})
                return
            }
            // 最后一个合法值不能覆盖前面的不可信值，重复成员与大小写别名必须回退。
            malformedErrors := map[string]string{
                "1014": `{"error":"fixture-secret","error":"漫画下载未完整，请检查来源或重新选择章节后重试"}`,
                "1015": `{"error":"fixture-secret","Error":"漫画下载未完整，请检查来源或重新选择章节后重试"}`,
                "1016": `{"err\u006fr":"fixture-secret","error":"漫画下载未完整，请检查来源或重新选择章节后重试"}`,
            }
            if diagnostic, exists := malformedErrors[input.AlbumID]; exists {
                _, _ = fmt.Fprint(os.Stdout, diagnostic)
                return
            }
            if input.AlbumID == "1008" {
                if _, err := os.Stat(filepath.Join(directory,"fail-download")); err == nil {
                    // 模拟固定桥接器返回经筛选的中文错误响应。
                    _ = json.NewEncoder(os.Stdout).Encode(map[string]string{"error":"漫画下载未完整，请检查来源或重新选择章节后重试"})
                    return
                }
            }
            if input.AlbumID == "1009" { time.Sleep(45*time.Second) }
            if len(input.ChapterIDs) > 0 && len(selection) != len(input.ChapterIDs) { os.Exit(4) }
            var totalBytes int64
            progress(input,0,selectedPages,0)
            for chapterIndex, chapter := range details {
                include := false
                for _, id := range selection { if id == chapter.ID { include = true } }
                if !include { continue }
                directory := filepath.Join(input.OutputDir,fmt.Sprintf("%05d",chapterIndex+1))
                if os.MkdirAll(directory,0700) != nil { os.Exit(5) }
                for index := 0; index < chapter.PageCount; index++ {
                    if (input.AlbumID == "1006" || input.AlbumID == "1031") && files == 3 { break }
                    if input.AlbumID == "1010" { time.Sleep(850*time.Millisecond) }
                    path := filepath.Join(directory,fmt.Sprintf("%05d.jpg",index+1))
                    file, err := os.Create(path)
                    if err != nil { os.Exit(5) }
                    picture := image.NewRGBA(image.Rect(0,0,32,48))
                    for y := 0; y < 48; y++ { for x := 0; x < 32; x++ { picture.SetRGBA(x,y,color.RGBA{R:uint8(40+(chapterIndex*3+index)*20),G:uint8(x*3),B:uint8(y*3),A:255}) } }
                    if jpeg.Encode(file,picture,&jpeg.Options{Quality:90}) != nil || file.Close() != nil { os.Exit(5) }
                    stat, err := os.Stat(path)
                    if err != nil { os.Exit(5) }
                    totalBytes += stat.Size()
                    files++
                    progress(input,files,selectedPages,totalBytes)
                }
            }
            if input.AlbumID == "1007" { if os.WriteFile(filepath.Join(input.OutputDir,"unexpected.txt"),[]byte("not an image"),0600) != nil { os.Exit(5) } }
        }
        output = map[string]any{"albumId":input.AlbumID,"title":title,"pageCount":pageCount,"chapters":chapterIDs,"files":files,"chapterDetails":details,"selectedChapterIds":selection}
        // 来源总计仅用于差异提示，真实目录与输出完整性继续独立校验。
        reported := map[string]int{"1030":7,"1031":7,"1032":-1,"1033":100001,"1034":4}
        if count, exists := reported[input.AlbumID]; exists { output.(map[string]any)["reportedPageCount"] = count }
        if input.Action == "album" { output.(map[string]any)["jmcomicAddressStatus"] = addressStatus(input) }
    default:
        os.Exit(2)
    }
    if json.NewEncoder(os.Stdout).Encode(output) != nil { os.Exit(2) }
}
'''  # 样例只实现固定JSON协议；它不能证明真实Python桥接或真实站点可用。


class JMComicHarness(CollectionHarness):
    """复用已有隔离媒体、worker、下载兼容样例和进程生命周期。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """生成仅本次使用的协议样例工具，并明确开启漫画能力。"""
        self.fixture_dir: Path = root / 'fixture-tool'  # 所有生成源文件和二进制只在隔离目录。
        self.fixture_dir.mkdir()
        source = self.fixture_dir / 'main.go'
        source.write_text(FIXTURE_GO, encoding='utf-8')
        self.fixture_binary: Path = self.fixture_dir / ('jmcomic-fixture.exe' if os.name == 'nt' else 'jmcomic-fixture')  # 固定受信工具配置。
        subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/project_env.py'), '--', 'go', 'build', '-o', str(self.fixture_binary), str(source)], cwd=ROOT, check=True, timeout=180)
        # 编译先于来源线程启动，依赖缺失或构建失败时不会留下后台样例服务。
        super().__init__(args, root)
        self.worker_env.update({
            'NAS_COLLECTION_WORKER_JMCOMIC_ENABLED': 'true',  # 仅本次样例启用固定插件。
            'NAS_COLLECTION_WORKER_JMCOMIC_PYTHON': str(self.fixture_binary),  # 隔离受信解释器协议替身，不修改生产工具。
        })
        self.credentials: dict[str, str] = {'username': 'jmcomic-verify', 'password': generate_password()}  # 本次生成，仅写私有文件供浏览器登录。

    def initialize(self) -> dict[str, Any]:
        """启动真实服务并建立本次专用账号和漫画来源。"""
        self.start_worker()
        self.start()
        self.client.json('/api/setup', 'POST', self.credentials)
        private = self.root / 'app-credentials.json'
        private.write_text(json.dumps(self.credentials), encoding='utf-8')
        if os.name != 'nt':
            private.chmod(0o600)
        return self.source('jmcomic', 'JMComic 隔离漫画样例')

    def worker_request(self, path: str, method: str = 'GET', data: dict[str, Any] | None = None, authenticated: bool = True) -> tuple[int, dict[str, Any]]:
        """直接验证worker认证与固定协议，不回显令牌或原始工具响应。"""
        headers: dict[str, str] = {'Content-Type': 'application/json'}  # worker接收标准JSON。
        if authenticated:
            headers['Authorization'] = 'Bearer ' + self.token_file.read_text(encoding='utf-8').strip()
        body = None if data is None else json.dumps(data).encode()
        request = urllib.request.Request(self.worker_base + path, data=body, headers=headers, method=method)
        try:
            response = urllib.request.urlopen(request, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read(1024 * 1024))

    def set_source_enabled(self, source: dict[str, Any], enabled: bool) -> dict[str, Any]:
        """使用完整正式提交体切换来源，保留实际修订号。"""
        body: dict[str, Any] = {key: source[key] for key in ('kind', 'name', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}
        body['enabled'] = enabled
        return self.client.json('/api/collection/sources/' + source['id'], 'PATCH', body)['source']

    def preview(self, source: dict[str, Any], album_id: str, chapter_ids: list[str] | None = None) -> dict[str, Any]:
        """通过应用固定编号参数读取元数据，不直接运行获取。"""
        body: dict[str, Any] = {'sourceId': source['id'], 'albumId': album_id}  # 默认保持旧版省略选章字段的协议。
        if chapter_ids is not None:
            body['chapterIds'] = chapter_ids
        return self.client.json('/api/collection/previews', 'POST', body)['preview']

    def create(self, source: dict[str, Any], album_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """先预览后创建实际漫画任务，返回稳定请求体以复核重试。"""
        preview = self.preview(source, album_id)
        body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}
        return self.client.json('/api/collection/tasks', 'POST', body)['task'], body

    def download_count(self, album_id: str) -> int:
        """只读取本次样例的脱敏调用计数，用于验证重复提交不会重复获取。"""
        path = self.fixture_dir / 'calls.jsonl'
        if not path.exists():
            return 0
        calls = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line]
        return sum(item['action'] == 'download' and item['albumId'] == album_id for item in calls)

    def verify_reader(self, task: dict[str, Any], expected_pages: int = 4) -> None:
        """确认实际漫画聚合项及其原始图片可经过鉴权阅读。"""
        client = self.client
        client.check(task['importState'] == 'imported' and bool(task['itemIds']), '图片下载、发布校验和真实扫描完成后才标记入库')
        pages = 0
        for item_id in task['itemIds']:
            item = client.json(f'/api/items/{item_id}')['item']
            client.check(item['type'] == 'comic', '入库项目保持漫画分类')
            client.check(item['title'] == task['title'], '入库漫画名称与获取标题完全一致，不使用数字目录或拼接章节名')
            manifest = client.json(f'/api/items/{item_id}/comic')['pages']
            client.check([page['index'] for page in manifest] == list(range(len(manifest))), '漫画页码连续并从零开始')
            for page in manifest:
                status, headers, body = client.request(page['url'])
                client.check(status == 200 and body.startswith(b'\xff\xd8\xff') and headers['Content-Type'].startswith('image/'), '现有漫画阅读API返回实际样例图片')
                client.check(Client(self.base).request(page['url'])[0] == 401, '漫画原图继续要求会话鉴权')
            pages += len(manifest)
        client.check(pages == expected_pages, f'所选{expected_pages}张图片均有实际漫画索引覆盖')

    def legacy_titles(self, task: dict[str, Any]) -> None:
        """仅在本次隔离数据库模拟旧版本遗留的数字目录标题。"""
        with sqlite3.connect(self.root / 'data/library.db') as database:
            for item_id in task['itemIds']:
                database.execute("UPDATE items SET title='00001' WHERE id=? AND library_id=?", (item_id, task['libraryId']))

    def verify_title_rescan(self, task: dict[str, Any]) -> dict[str, Any]:
        """通过真实重扫修复旧标题，并核对条目身份、路径和个人状态。"""
        item_id: int = task['itemIds'][0]  # 固定验证一个已实际覆盖的章节条目。
        endpoint: str = f'/api/items/{item_id}'  # 现有已鉴权媒体接口。
        self.client.json(endpoint + '/favorite', 'POST', {'favorite': True})
        self.client.json(endpoint + '/tags', 'PUT', {'tags': ['名称回归']})
        self.client.json(endpoint + '/progress', 'PUT', {'position': 1, 'total': 2, 'locator': 'title-regression'})
        before: dict[str, Any] = self.client.json(endpoint)['item']  # 记录原ID、路径及媒体版本事实。
        self.legacy_titles(task)
        job = self.client.json(f'/api/libraries/{task["libraryId"]}/scan', 'POST', {})['job']
        deadline: float = time.monotonic() + 30  # 只等待本轮扫描，不等待无关衍生任务。
        current: dict[str, Any] = {}  # 最后读到的本轮持久任务。
        while time.monotonic() < deadline:
            jobs = self.client.json('/api/jobs')['jobs']
            current = next((entry for entry in jobs if entry['id'] == job['id']), {})
            if current.get('status') in ('completed', 'failed', 'cancelled'):
                break
            time.sleep(.1)
        self.client.check(current.get('status') == 'completed', '旧数字标题的修复通过真实扫描完成')
        items: list[dict[str, Any]] = [self.client.json(f'/api/items/{current_id}')['item'] for current_id in task['itemIds']]  # 按原ID读取，拒绝用新建条目代替。
        self.client.check(all(item['title'] == task['title'] for item in items), '重复扫描将全部章节名称恢复为获取的漫画主标题')
        after: dict[str, Any] = self.client.json(endpoint)['item']  # 重新读取用户状态及原文件元数据。
        fields: tuple[str, ...] = ('id', 'libraryId', 'relativePath', 'size', 'addedAt', 'favorite', 'tags', 'progress')  # 改名不改变这些持久事实。
        self.client.check(all(after[field] == before[field] for field in fields), '名称修复保留条目ID、路径、大小、收藏、标签和阅读进度')
        self.client.check(self.download_count('1001') == 1, '重扫修复名称无需再次下载漫画')
        # 模拟旧任务已发布但入库失败的持久事实，再通过正式动作重试已覆盖的目录。
        self.legacy_titles(task)
        with sqlite3.connect(self.root / 'data/library.db') as database:
            database.execute("UPDATE collection_tasks SET state='importing',import_state='failed',revision=revision+1 WHERE id=?", (task['id'],))
        failed = self.client.json('/api/collection/tasks/' + task['id'])['task']
        self.client.json('/api/collection/tasks/' + task['id'] + '/actions', 'POST', {'action': 'retry_import', 'revision': failed['revision']})
        retried = self.wait_collection(task['id'], lambda entry: entry['importState'] in ('imported', 'failed'))
        self.client.check(retried['importState'] == 'imported' and set(retried['itemIds']) == set(task['itemIds']), '独立重试入库复用已覆盖的原漫画条目')
        retried_items = [self.client.json(f'/api/items/{current_id}')['item'] for current_id in retried['itemIds']]
        self.client.check(all(item['title'] == task['title'] for item in retried_items) and self.download_count('1001') == 1, '已覆盖目录的入库重试同步旧名称且不重新获取漫画')
        return after

    def verify_covers(self, source: dict[str, Any], preview: dict[str, Any]) -> dict[str, Any]:
        """通过真实控制面和工作端验证按需封面、权限、来源与图片边界。"""
        client: Client = self.client
        path: str = f'/api/collection/previews/{preview["id"]}/jmcomic/cover'
        calls: Path = self.fixture_dir / 'calls.jsonl'
        prior: list[dict[str, Any]] = [json.loads(line) for line in calls.read_text(encoding='utf-8').splitlines()]
        client.check(not any(call['action'] in ('cover', 'download') for call in prior), '普通预览和搜索不读取封面或图片')
        client.check(Client(self.base).request(path)[0] == 401, '漫画封面未登录时拒绝访问')
        viewer_credentials: dict[str, str] = {'username': 'jmcomic-viewer', 'password': generate_password()}
        client.json('/api/users', 'POST', {**viewer_credentials, 'role': 'viewer', 'libraryIds': []}, status=201)
        viewer: Client = Client(self.base)
        viewer.json('/api/login', 'POST', viewer_credentials)
        client.check(viewer.request(path)[0] == 403, '普通成员不能读取管理员下载预览封面')
        client.check(client.request(path, headers={'Origin': 'https://foreign.invalid'})[0] == 403, '封面拒绝跨站访问')
        client.check(client.request(path + '?albumId=1002')[0] == 400, '封面接口不能替换预览绑定的漫画编号')
        client.check(client.request(path.replace(preview['id'], str(uuid.uuid4())))[0] == 404, '已授权用户也只能读取现有预览的封面')
        client.check(self.worker_request('/v1/jmcomic/cover', 'POST', {'albumId': '1001'}, authenticated=False)[0] == 401, '封面使用私有工作端认证')
        for payload in ({'albumId': 'https://invalid.example/a'}, {'albumId': '1001', 'url': 'https://invalid.example/a'}):
            client.check(self.worker_request('/v1/jmcomic/cover', 'POST', payload)[0] == 400, '工作端拒绝非编号参数或额外上游地址')
        status, headers, body = client.request(path)
        response: dict[str, str] = business_json(json.loads(body), headers)
        image: bytes = base64.b64decode(response['jpeg'], validate=True)
        client.check(status == 200 and headers['Cache-Control'] == 'no-store' and set(response) == {'jpeg'} and image[:2] == b'\xff\xd8', '按需封面仅返回有效 JPEG，不缓存且无上游链接')
        sampled: list[dict[str, Any]] = [json.loads(line) for line in calls.read_text(encoding='utf-8').splitlines() if json.loads(line)['action'] == 'cover']
        client.check(len(sampled) == 1 and sampled[0]['albumId'] == '1001' and sampled[0]['proxyMatchesEnvironment'], '仅显式访问才按预览编号通过原代理策略读取封面')
        unsupported: dict[str, Any] = self.preview(source, '1036')
        unsupported_path: str = f'/api/collection/previews/{unsupported["id"]}/jmcomic/cover'
        client.check(client.request(unsupported_path)[0] == 502, '非图片响应被拒绝且普通预览仍有效')
        with closing(sqlite3.connect(self.root / 'data/library.db')) as database:
            database.execute('UPDATE collection_previews SET expires_at=? WHERE id=?', ('2000-01-01T00:00:00Z', unsupported['id']))
            database.commit()
        client.check(client.request(unsupported_path)[0] == 409, '过期预览不再发起封面读取')
        slow: dict[str, Any] = self.preview(source, '1037')
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(client.request, f'/api/collection/previews/{slow["id"]}/jmcomic/cover')
            deadline: float = time.monotonic() + 10
            while not (self.fixture_dir / 'cover-entered').exists() and time.monotonic() < deadline:
                time.sleep(.03)
            client.check((self.fixture_dir / 'cover-entered').exists(), '确认封面正在执行时才改变来源')
            source = self.set_source_enabled(source, False)
            client.check(pending.result()[0] == 409, '来源读取期间停用时拒绝迟到封面')
        client.check(client.request(path)[0] == 409, '来源停用后旧预览无法读取封面')
        return self.set_source_enabled(source, True)

    def run_jmcomic(self) -> None:
        """验证搜索、预览、幂等、失败隔离、取消、重启和原收集兼容。"""
        source = self.initialize()
        client = self.client
        endpoint = '/api/collection/sources/' + source['id'] + '/jmcomic/search'
        client.check(Client(self.base).request(endpoint, 'POST', {'query': 'fixture', 'page': 1})[0] == 401, '漫画搜索复用现有管理员认证')
        client.check(client.request(endpoint, 'POST', {'query': 'fixture', 'page': 1}, {'Origin': 'https://foreign.invalid'})[0] == 403, '漫画搜索拒绝跨站请求')
        client.check(self.worker_request('/v1/jmcomic/search', 'POST', authenticated=False)[0] == 401, '执行端漫画搜索必须持有专用令牌')
        caps = client.json('/api/collection/capabilities')
        capability = next(item for item in caps['capabilities'] if item['kind'] == 'jmcomic')
        client.check(caps['workerReady'] and capability['available'] and capability['version'] == '2.7.12', '真实worker探测固定版本样例工具并核验共享根')
        client.check(client.json('/api/collection/sources/' + source['id'] + '/test', 'POST', {})['ok'], '漫画来源测试确认真实插件能力及授权')
        first = client.json(endpoint, 'POST', {'query': 'fixture', 'page': 1})
        client.check(first['page'] == 1 and first['total'] == 3 and first['totalPages'] == 2 and first['hasNext'] and len(first['items']) == 2, '漫画关键词搜索只返回当前页与明确下一页状态')
        second = client.json(endpoint, 'POST', {'query': 'fixture', 'page': 2})
        client.check(second['page'] == 2 and not second['hasNext'] and len(second['items']) == 1, '漫画搜索第二页保留字符串编号')
        client.check(isinstance(second['items'][0]['albumId'], str) and second['items'][0]['albumId'] == '1003', '漫画编号不会经浮点数或网址传递')
        empty = client.json(endpoint, 'POST', {'query': 'empty', 'page': 1})
        client.check(empty['items'] == [] and empty['total'] == 0, '成功空搜索返回空数组而不是错误或null')
        client.check(client.request(endpoint, 'POST', {'query': 'error', 'page': 1})[0] == 502 and client.request('/api/libraries')[0] == 200, '工具失败返回模块错误并保留应用会话')
        for body in ({'query': '', 'page': 1}, {'query': 'x\ny', 'page': 1}, {'query': 'fixture', 'page': -1}, {'query': 'fixture', 'page': 1001}, {'query': 'fixture', 'page': 1, 'command': 'arbitrary'}):
            client.check(client.request(endpoint, 'POST', body)[0] == 400, '搜索拒绝无效关键词、页码或任意附加参数')
        for album_id in ('0', '01', '-1', '../escape', 'https://invalid.example/1', '1' * 13, '１２'):
            client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': album_id})[0] == 400, '漫画预览仅接受一至十二位无前导零的正整数编号')
        preview = self.preview(source, '1001')
        client.check(preview['kind'] == 'jmcomic' and preview['profile'] == 'comic' and preview['files'] == [], '漫画预览只读取元数据，固定漫画分类且不宣称已有图片')
        client.check(preview['title'] == first['items'][0]['title'], '搜索与漫画详情预览保留相同的漫画名称')
        client.check('reportedPageCount' not in preview['jmcomic'], '来源统计匹配时省略新增观察字段，保持历史响应兼容')
        source = self.verify_covers(source, preview)
        preview = self.preview(source, '1001')
        body = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'video', 'createLibrary': True, 'libraryId': 0}
        client.check(client.request('/api/collection/tasks', 'POST', body)[0] == 400, '漫画预览不能改用视频分类绕过入库约束')
        source = self.set_source_enabled(source, False)
        client.check(client.request(endpoint, 'POST', {'query': 'fixture', 'page': 1})[0] == 409, '停用漫画来源后禁止新搜索')
        client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': '1001'})[0] == 409, '停用漫画来源后禁止新预览')
        body['contentType'] = 'comic'
        client.check(client.request('/api/collection/tasks', 'POST', body)[0] == 409, '过期来源修订的旧预览不能创建任务')
        source = self.set_source_enabled(source, True)
        task, accepted = self.create(source, '1001')
        comic_detail = client.json('/api/collection/tasks/' + task['id'])['task']
        client.check(comic_detail.get('albumId') == '1001', 'JMComic任务详情仅公开从冻结私密请求校验出的漫画编号')
        repeated = client.json('/api/collection/tasks', 'POST', accepted)['task']
        client.check(repeated['id'] == task['id'], '未知提交结果使用原请求编号定位同一持久任务')
        changed = dict(accepted, contentType='music')
        client.check(client.request('/api/collection/tasks', 'POST', changed)[0] in (400, 409), '已绑定请求不能修改内容分类')
        duplicate_request = dict(accepted, requestId=str(uuid.uuid4()))
        duplicate_status, _, duplicate_body = client.request('/api/collection/tasks', 'POST', duplicate_request)
        duplicate_payload = json.loads(duplicate_body)
        client.check(duplicate_status == 409 and duplicate_payload.get('existingTaskId') == task['id'], '同一资源的新请求冲突时返回原任务编号，不接受新请求别名')
        original = client.json('/api/collection/tasks/' + duplicate_payload['existingTaskId'])['task']
        client.check(original['id'] == task['id'] and original['requestId'] == accepted['requestId'], '重复资源可按返回编号读取原任务并保留原幂等请求')
        changed_intent = dict(duplicate_request, createLibrary=False, libraryId=1)
        changed_status, _, changed_body = client.request('/api/collection/tasks', 'POST', changed_intent)
        changed_payload = json.loads(changed_body)
        client.check(changed_status == 409 and 'existingTaskId' not in changed_payload, '同一请求编号的冲突意图不暴露原任务导航字段')
        imported = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_reader(imported)
        preserved = self.verify_title_rescan(imported)
        single, _ = self.create(source, '1017')
        single = self.wait_collection(single['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_reader(single, 2)
        client.check(single['title'] == '单章样例 / 原名: [中文]？' and len(single['itemIds']) == 1, '单章漫画原样保留中文、空格及路径特殊字符的展示名称')
        single_item = client.json(f'/api/items/{single["itemIds"][0]}')['item']
        client.check(single_item['relativePath'] == single['id'] + '/00001', '名称中的分隔符和冒号不进入实际发布路径')
        client.check(self.download_count('1001') == 1, '幂等重试只触发一次实际协议获取')
        client.check(bool(client.json('/api/collection/tasks/' + task['id'] + '/events')['events']), '漫画任务使用原有持久中文事件流')
        for album_id in ('1006', '1007'):
            failed, _ = self.create(source, album_id)
            failed = self.wait_collection(failed['id'], lambda item: item['state'] == 'failed')
            client.check(not failed['itemIds'] and failed['importState'] != 'imported' and not (self.worker_root / 'complete' / failed['id']).exists(), '不完整下载或非图片产物被隔离且不能发布入库')
        flag = self.fixture_dir / 'fail-download'
        flag.write_text('controlled failure', encoding='utf-8')
        client.check(not source['allowPrivate'], 'JMComic来源默认不授权NAS私网')
        source = self.set_source_enabled(dict(source, allowPrivate=True), True)
        saved_source = next(entry for entry in client.json('/api/collection/sources')['sources'] if entry['id'] == source['id'])
        client.check(saved_source['allowPrivate'], 'JMComic私网授权可保存并重新读取')
        client.check(client.request(endpoint, 'POST', {'query': 'fixture', 'page': 1, 'allowPrivate': True})[0] == 400, 'JMComic公开搜索不能直接注入私网权限')
        client.json(endpoint, 'POST', {'query': 'fixture', 'page': 1})
        retry, _ = self.create(source, '1008')
        retry = self.wait_collection(retry['id'], lambda item: item['state'] == 'failed')
        worker_record = json.loads((self.worker_root / 'private-state' / (retry['id'] + '.json')).read_text(encoding='utf-8'))
        client.check(worker_record['request']['allowPrivate'], 'JMComic预览授权冻结进执行端持久任务')
        source = self.set_source_enabled(dict(source, allowPrivate=False), True)
        diagnostic = '漫画下载未完整，请检查来源或重新选择章节后重试'
        failure_events = client.json('/api/collection/tasks/' + retry['id'] + '/events')['events']
        operation = self.worker_request('/v1/operations/' + retry['id'])[1]
        client.check(operation['message'] == diagnostic and retry['message'] == diagnostic and any(event['message'] == diagnostic for event in failure_events), '安全桥接诊断贯穿执行端状态、持久任务消息和事件')
        flag.unlink()
        client.json('/api/collection/tasks/' + retry['id'] + '/actions', 'POST', {'action': 'retry', 'revision': retry['revision']})
        retried = self.wait_collection(retry['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        client.check(retried['importState'] == 'imported' and self.download_count('1008') == 2, '明确失败任务沿用原操作号重试并成功入库')
        worker_record = json.loads((self.worker_root / 'private-state' / (retry['id'] + '.json')).read_text(encoding='utf-8'))
        observations = [json.loads(line) for line in (self.fixture_dir / 'calls.jsonl').read_text(encoding='utf-8').splitlines()]
        client.check(worker_record['request']['allowPrivate'] and all(entry['proxyMatchesEnvironment'] for entry in observations if entry.get('albumId') == '1008'), 'JMComic来源关闭私网后重试保持原授权且桥接与环境代理一致')
        unsafe, _ = self.create(source, '1013')
        unsafe = self.wait_collection(unsafe['id'], lambda item: item['state'] == 'failed')
        fallback = '漫画插件未能完成请求，请检查来源网络、依赖和预算后重试'
        client.check(unsafe['message'] == fallback and 'fixture-secret' not in unsafe['message'] and 'private.invalid' not in unsafe['message'], '格式错误或不安全的桥接诊断回退到固定提示')
        client.check(not unsafe['itemIds'] and not (self.worker_root / 'complete' / unsafe['id']).exists(), '桥接诊断失败不改变下载隔离与发布门槛')
        for album_id, label in (('1014', '重复错误字段'), ('1015', '错误字段大小写别名'), ('1016', '转义后的重复错误字段')):
            malformed, _ = self.create(source, album_id)
            malformed = self.wait_collection(malformed['id'], lambda item: item['state'] == 'failed')
            malformed_events = client.json('/api/collection/tasks/' + malformed['id'] + '/events')['events']
            malformed_operation = self.worker_request('/v1/operations/' + malformed['id'])[1]
            client.check(malformed_operation['message'] == fallback and malformed['message'] == fallback and any(event['message'] == fallback for event in malformed_events) and not malformed['itemIds'] and not (self.worker_root / 'complete' / malformed['id']).exists(), label + '在执行端与任务事件中统一安全回退并隔离产物')
        logs = '\n'.join(path.read_text(encoding='utf-8', errors='replace') for path in (self.root / 'worker.log', self.root / 'application.log'))
        client.check(diagnostic in logs and '漫画获取未完成' in logs and '资源收集任务获取失败' in logs and 'fixture-secret' not in logs and 'private.invalid' not in logs, '执行端与应用中文失败日志保留同一安全原因且不泄露原始输出')
        canceled, _ = self.create(source, '1009')
        canceled = self.wait_collection(canceled['id'], lambda item: item['state'] == 'acquiring')
        deadline = time.monotonic() + 10
        while self.download_count('1009') == 0 and time.monotonic() < deadline:
            time.sleep(.1)
        client.check(self.download_count('1009') == 1, '慢速下载实际启动后再验证进程取消')
        canceled = client.json('/api/collection/tasks/' + canceled['id'])['task']
        client.json('/api/collection/tasks/' + canceled['id'] + '/actions', 'POST', {'action': 'cancel', 'revision': canceled['revision']})
        canceled = self.wait_collection(canceled['id'], lambda item: item['state'] == 'canceled', timeout=25)
        client.check(not canceled['itemIds'] and not (self.worker_root / 'complete' / canceled['id']).exists(), '取消慢速获取不会发布暂存图片或产生可读入库项')
        canceled_detail = client.json('/api/collection/tasks/' + canceled['id'])['task']
        retry_status, _, retry_body = client.request('/api/collection/tasks/' + canceled['id'] + '/actions', 'POST', {'action': 'retry', 'revision': canceled_detail['revision']})
        retry_payload = json.loads(retry_body)
        client.check(retry_status == 202 and retry_payload['task']['state'] == 'retrying' and retry_payload['task'].get('albumId') == '1009', '已取消漫画任务可沿用原编号显式恢复')
        deadline = time.monotonic() + 12
        while self.download_count('1009') < 2 and time.monotonic() < deadline:
            time.sleep(.1)
        retried_operation = self.worker_request('/v1/operations/' + canceled['id'])[1]
        client.check(self.download_count('1009') == 2 and retried_operation['state'] in ('queued', 'running'), '已取消任务恢复后执行端重新启动同一操作')
        retrying_detail = self.wait_collection(canceled['id'], lambda item: item['state'] in ('acquiring', 'retrying'), timeout=10)
        client.json('/api/collection/tasks/' + canceled['id'] + '/actions', 'POST', {'action': 'cancel', 'revision': retrying_detail['revision']})
        canceled_again = self.wait_collection(canceled['id'], lambda item: item['state'] == 'canceled', timeout=25)
        client.check(not canceled_again['itemIds'] and not (self.worker_root / 'complete' / canceled_again['id']).exists(), '恢复后再次取消仍不会发布暂存图片')
        # 原无AlbumID的本地任务仍走既有哈希与发布链路，避免新字段破坏历史协议。
        caps = client.json('/api/collection/capabilities')
        local_root = next(item['id'] for item in caps['roots'] if Path(item['path']).resolve() == (self.root / 'media').resolve())
        local = self.source('local', '原本地登记兼容样例', rootId=local_root, path='music')
        local_preview: dict[str, Any] = client.json('/api/collection/previews', 'POST', {'sourceId': local['id'], 'mode': 'register'})['preview']
        client.check(client.request(f'/api/collection/previews/{local_preview["id"]}/jmcomic/cover')[0] == 404, '非漫画收集预览不能读取 JMComic 封面')
        original = self.collect(local)
        with sqlite3.connect(self.root / 'data/library.db') as database:
            client.check(database.execute('PRAGMA user_version').fetchone()[0] == CURRENT_SCHEMA_VERSION and database.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', '新增插件保持schema 12并通过数据库完整性检查')
        self.stop()
        self.legacy_titles(imported)
        self.stop_worker()
        self.start_worker()
        self.start()
        client.json('/api/login', 'POST', self.credentials)
        restored = client.json('/api/collection/tasks/' + task['id'])['task']
        client.check(set(restored['itemIds']) == set(imported['itemIds']) and restored['importState'] == 'imported', '主服务与worker重启后漫画发布和入库关联保留')
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            repaired = [client.json(f'/api/items/{item_id}')['item'] for item_id in restored['itemIds']]
            if all(item['title'] == restored['title'] for item in repaired):
                break
            time.sleep(.1)
        client.check(all(item['title'] == restored['title'] for item in repaired), '已完成任务在重启后的发布复核中自动修复旧漫画名，无需重下载或手动重扫')
        repaired_first = client.json(f'/api/items/{preserved["id"]}')['item']
        client.check(all(repaired_first[field] == preserved[field] for field in ('id', 'relativePath', 'size', 'favorite', 'tags', 'progress')), '历史名称自动修复继续保留个人收藏、标签和阅读进度')
        client.check(client.json('/api/collection/tasks', 'POST', accepted)['task']['id'] == task['id'] and self.download_count('1001') == 1, '重启后重试已受理请求不会再次下载漫画')
        client.check(client.json('/api/collection/tasks/' + original['id'])['task']['importState'] == 'imported', '旧本地来源入库任务在插件加入及重启后仍有效')
        self.stop_worker()
        self.worker_env['NAS_COLLECTION_WORKER_JMCOMIC_ENABLED'] = 'false'
        self.start_worker()
        disabled = client.json('/api/collection/capabilities')
        client.check(disabled['workerReady'] and not next(item for item in disabled['capabilities'] if item['kind'] == 'jmcomic')['available'], '关闭可选插件只禁用漫画能力，不影响执行端')
        client.check(client.request(endpoint, 'POST', {'query': 'fixture', 'page': 1})[0] == 503, '插件禁用时搜索明确提示不可用')
        client.check(client.request(f'/api/items/{restored["itemIds"][0]}/comic')[0] == 200, '插件禁用后已发布漫画仍可阅读')
        self.stop_worker()
        self.worker_env['NAS_COLLECTION_WORKER_JMCOMIC_ENABLED'] = 'true'
        self.worker_env['NAS_COLLECTION_WORKER_JMCOMIC_PYTHON'] = str(self.fixture_dir / 'missing-python.exe')
        self.start_worker()
        missing = client.json('/api/collection/capabilities')
        client.check(missing['workerReady'] and not next(item for item in missing['capabilities'] if item['kind'] == 'jmcomic')['available'], '缺少可选Python依赖不阻止基础服务启动')
        self.stop_worker()
        unavailable = client.json('/api/collection/capabilities')
        client.check(not unavailable['workerReady'] and bool(unavailable['workerReason']), '执行端离线返回清晰不可用状态')
        client.check(client.request(f'/api/items/{restored["itemIds"][0]}/comic')[0] == 200, '执行端离线也保留已发布漫画的阅读能力')
        print(f'漫画协议集成验证通过：{client.passed}项；真实应用与worker，固定上游协议样例，未执行真实站点下载。', flush=True)

    def verify_catalogue_count_difference(self, source: dict[str, Any]) -> None:
        """核对统计差异显式展示、选章总计和当前冻结目录实际缺页隔离。"""
        differing: dict[str, Any] = self.preview(source, '1030')
        metadata: dict[str, Any] = differing['jmcomic']
        self.client.check(metadata['pageCount'] == 4 and metadata['reportedPageCount'] == 7, '统计不一致时按四页当前目录预览并保留来源七页标注')
        warning: str = '来源标注全本 7 页，当前章节目录共 4 页；本次仅采集冻结目录列出的页面，未列出页面的完整性无法确认'
        self.client.check(warning in differing['warnings'], '差异预览明确提示当前目录范围及未列出页面的完整性未知')
        selected: dict[str, Any] = self.preview(source, '1030', ['12'])
        self.client.check(selected['jmcomic']['pageCount'] == 2 and selected['jmcomic']['reportedPageCount'] == 7 and warning in selected['warnings'], '选章页数不误作全本统计，差异提示仍比较全部章节四页')
        for album_id in ('1032', '1033', '1034'):
            self.client.check(self.client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': album_id})[0] == 422, '负数、超过目录预算或冗余相同统计拒绝生成预览')
        status, _, body = self.client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': '1035'})
        self.client.check(status == 422 and json.loads(body)['error'] == '漫画或章节不存在，请核对编号并重新预览', '漫画预览422保留固定安全具体原因，避免被通用文案遮蔽')
        task, _ = self.create(source, '1030')
        imported: dict[str, Any] = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.verify_reader(imported, 4)
        self.client.check(imported['importState'] == 'imported' and self.download_count('1030') == 1, '统计差异不阻断完整当前四页目录的真实获取和独立发布入库')
        incomplete, _ = self.create(source, '1031')
        failed: dict[str, Any] = self.wait_collection(incomplete['id'], lambda item: item['state'] == 'failed')
        self.client.check(not failed['itemIds'] and failed['importState'] != 'imported' and not (self.worker_root / 'complete' / failed['id']).exists(), '来源标注差异不能放行少于冻结四页目录的三页产物')
        logs: str = '\n'.join(path.read_text(encoding='utf-8', errors='replace') for path in (self.root / 'worker.log', self.root / 'application.log'))
        self.client.check('漫画来源标注页数与当前章节目录不一致' in logs and '漫画预览保留来源标注与章节目录的页数差异' in logs and '漫画预览被执行端拒绝' in logs, '两端用中文业务日志记录差异及安全预览错误')

    def serve_jmcomic(self) -> None:
        """保留隔离服务供浏览器检查；账号存私有文件，不打印凭据。"""
        source = self.initialize()
        info: dict[str, str] = {'base': self.base, 'root': str(self.root), 'sourceId': source['id'], 'credentialFile': str(self.root / 'app-credentials.json'), 'stopFile': str(self.root / 'stop')}
        (self.root / 'browser.json').write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')
        print(json.dumps(info, ensure_ascii=False), flush=True)
        while not (self.root / 'stop').exists():
            time.sleep(.5)


class AdvancedJMComicHarness(JMComicHarness):
    """复用原隔离生命周期和阅读断言，补充跨层高级能力验证。"""

    def fixture_calls(self, action: str, album_id: str = '') -> list[dict[str, Any]]:
        """读取本次受控工具的脱敏业务字段，不记录代理、查询词或路径。"""
        path: Path = self.fixture_dir / 'calls.jsonl'  # 当前验证独占的协议调用记录。
        calls: list[dict[str, Any]] = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line] if path.exists() else []  # 只含固定安全字段。
        return [call for call in calls if call['action'] == action and (not album_id or call['albumId'] == album_id)]

    def task_body(self, preview: dict[str, Any]) -> dict[str, Any]:
        """生成不可变任务提交体，选章只从服务端预览继承。"""
        return {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}

    def verify_search_filters(self, source: dict[str, Any]) -> None:
        """验证每个排序与时间枚举真正传到受控桥接，并拒绝越界输入。"""
        endpoint: str = '/api/collection/sources/' + source['id'] + '/jmcomic/search'  # 当前来源的固定入口。
        for order_by in ('mr', 'mv', 'mp', 'tf'):
            for period in ('a', 't', 'w', 'm'):
                response = self.client.json(endpoint, 'POST', {'query': 'advanced', 'page': 1, 'orderBy': order_by, 'time': period})
                last = self.fixture_calls('search')[-1]
                self.client.check(response['page'] == 1 and len(response['items']) == 2, f'高级搜索接受排序{order_by}与时间{period}')
                self.client.check(last['orderBy'] == order_by and last['time'] == period, f'排序{order_by}与时间{period}实际传递到固定桥接协议')
        legacy = self.client.json(endpoint, 'POST', {'query': 'fixture', 'page': 2})
        self.client.check(legacy['query'] == 'fixture' and legacy['page'] == 2 and legacy['items'][0]['albumId'] == '1003', '省略新增筛选时保留旧关键词、分页和结果协议')
        last = self.fixture_calls('search')[-1]
        self.client.check(last['orderBy'] in ('', 'mr') and last['time'] in ('', 'a'), '旧请求仍采用默认mr/a筛选语义')
        default_page = self.client.json(endpoint, 'POST', {'query': '  中文关键词  ', 'page': 0})
        self.client.check(default_page['query'] == '中文关键词' and default_page['page'] == 1, '旧请求仍规范化中文关键词与默认页码')
        for field, values in (('orderBy', ('MR', 'latest', '../x', 'x' * 20)), ('time', ('year', '1w', '../x', 'A'))):
            for value in values:
                status = self.client.request(endpoint, 'POST', {'query': 'fixture', 'page': 1, field: value})[0]
                self.client.check(status == 400, f'高级搜索拒绝非法{field}值')
        for extra in ({'category': '1'}, {'subCategory': '1'}, {'query': 'x' * 121}, {'chapterIds': ['11']}):
            self.client.check(self.client.request(endpoint, 'POST', dict({'query': 'fixture', 'page': 1}, **extra))[0] == 400, '搜索继续拒绝无效分类、超长查询和无关参数')
        self.client.check(self.worker_request('/v1/jmcomic/search', 'POST', {'query': 'fixture', 'page': 1, 'orderBy': 'invalid'})[0] == 400, 'worker独立拒绝非法排序而不依赖应用校验')

    def verify_chapter_previews(self, source: dict[str, Any]) -> None:
        """验证目录、全本兼容、规范化顺序及无效选择不会创建操作。"""
        whole = self.preview(source, '1001')
        empty = self.preview(source, '1001', [])
        metadata: dict[str, Any] = whole['jmcomic']  # 公开目录只含固定字段。
        self.client.check(metadata['albumId'] == '1001' and metadata['pageCount'] == 4 and metadata['selectedChapterIds'] == ['11', '12'], '省略章节选择默认全本并展示所选总页数')
        self.client.check([chapter['id'] for chapter in metadata['chapters']] == ['11', '12'] and [chapter['pageCount'] for chapter in metadata['chapters']] == [2, 2] and all(chapter['title'] for chapter in metadata['chapters']), '预览保留完整有序章节标题与各章真实页数')
        self.client.check(empty['jmcomic'] == metadata and not metadata.get('overBudget', False), '显式空章节选择与省略字段具有相同全本含义')
        _, operations_before = self.worker_request('/v1/operations')
        for selection in (['11', '11'], ['999'], ['11', '999'], ['../11'], ['01']):
            status = self.client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': '1001', 'chapterIds': selection})[0]
            self.client.check(status in (400, 422), '重复、未知或非法章节选择被明确拒绝')
        _, operations_after = self.worker_request('/v1/operations')
        self.client.check(operations_before == operations_after, '无效章节预览不会产生worker持久操作')
        worker_input: dict[str, Any] = {'kind': 'jmcomic', 'profile': 'comic', 'albumId': '1001', 'maxBytes': 20971520, 'maxFiles': 100}  # 与默认应用预算一致。
        status, legacy = self.worker_request('/v1/previews', 'POST', worker_input)
        _, empty_worker = self.worker_request('/v1/previews', 'POST', dict(worker_input, chapterIds=[]))
        old_identity: str = hashlib.sha256(json.dumps({'albumId': '1001', 'title': '', 'pageCount': 4, 'chapters': ['11', '12'], 'files': 0}, separators=(',', ':')).encode()).hexdigest()  # 旧结构的固定字段顺序。
        self.client.check(status == 200 and legacy['identity'] == old_identity and empty_worker['identity'] == old_identity, '默认全本及空选择保持旧版元数据身份摘要兼容')
        _, subset = self.worker_request('/v1/previews', 'POST', dict(worker_input, chapterIds=['12']))
        self.client.check(subset['jmcomic']['pageCount'] == 2 and subset['identity'] != legacy['identity'], '明确选章生成独立身份并只计算所选章节总页数')
        operation_id: str = str(uuid.uuid4())  # 只用于被拒绝的伪造操作。
        forged = dict(worker_input, id=operation_id, previewId=subset['id'], chapterIds=['11'])
        self.client.check(self.worker_request('/v1/operations', 'POST', forged)[0] == 409, 'worker拒绝用已冻结预览替换为其他章节')
        self.client.check(self.worker_request('/v1/operations/' + operation_id)[0] == 404, '伪造章节操作不会占用幂等编号或留下历史记录')

    def watch_selected_task(self, task_id: str, expected_pages: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """观察真实应用页面快照并校验单次获取内的单调进度与修订稳定。"""
        deadline: float = time.monotonic() + 90  # 有界等待发布和实际扫描。
        snapshots: list[dict[str, Any]] = []  # 仅保存安全字段，用于独立复核。
        durable_snapshots: list[dict[str, int | bool]] = []  # 独立持久快照区分首次预算采纳和页面进度。
        task: dict[str, Any] = {}  # 最后一次真实应用事实。
        while time.monotonic() < deadline:
            task = self.client.json('/api/collection/tasks/' + task_id)['task']
            progress = task.get('jmcomicProgress')
            if progress is not None:
                if set(progress) != {'completedPages', 'totalPages', 'bytes', 'reusedPages'}:
                    raise AssertionError('页面进度出现未约定或可能敏感的字段')
                if any(type(progress[key]) is not int for key in progress):
                    raise AssertionError('页面进度必须为有界整数')
                if not (0 <= progress['completedPages'] <= expected_pages == progress['totalPages'] and 0 <= progress['reusedPages'] <= progress['completedPages'] and 0 <= progress['bytes'] <= 20971520):
                    raise AssertionError('页面进度超出冻结的选择或预算')
                if snapshots and any(progress[key] < snapshots[-1][key] for key in ('completedPages', 'bytes', 'reusedPages')):
                    raise AssertionError('同一次获取的页面进度发生回退')
                snapshots.append(dict(progress, state=task['state'], revision=task['revision']))
                # 详情与worker进度跨请求读取；持久修订必须与同一SQLite行的预算事实一同判断。
                with closing(sqlite3.connect(self.root / 'data/library.db')) as database:
                    row: tuple[str, int, str] | None = database.execute('SELECT state,revision,plan FROM collection_tasks WHERE id=?', (task_id,)).fetchone()
                if row is not None and row[0] == 'acquiring':
                    plan: dict[str, Any] = json.loads(row[2])
                    durable_snapshots.append({'revision': row[1], 'budgetFrozen': isinstance(plan.get('executionBudget'), dict), 'completedPages': progress['completedPages']})
            if task['state'] == 'failed' or task['importState'] == 'imported':
                break
            time.sleep(.1)
        self.client.check(task.get('importState') == 'imported', '所选章节经过真实获取、完整性校验、发布和扫描后完成入库')
        self.client.check(len({snapshot['completedPages'] for snapshot in snapshots}) >= 3 and any(0 < snapshot['completedPages'] < expected_pages for snapshot in snapshots), '运行期间实际观察到多个不同且未完成的页面进度')
        self.client.check(bool(snapshots) and all(snapshot['totalPages'] == expected_pages and snapshot['reusedPages'] == 0 for snapshot in snapshots), '协议样例快照保持冻结总页数，未冒充真实Python缓存复用')
        (self.root / ('progress-revisions-' + task_id + '.json')).write_text(json.dumps(durable_snapshots, ensure_ascii=False, indent=2), encoding='utf-8')
        by_budget: dict[bool, set[int]] = {}  # 固定预算阶段内页面进度不得增加业务修订。
        for snapshot in durable_snapshots:
            by_budget.setdefault(bool(snapshot['budgetFrozen']), set()).add(int(snapshot['revision']))
        stable: bool = bool(by_budget) and all(len(revisions) == 1 for revisions in by_budget.values())
        if len(by_budget) == 2:
            stable = stable and min(by_budget[True]) == min(by_budget[False]) + 1
            frozen_seen: bool = False
            for snapshot in durable_snapshots:
                if snapshot['budgetFrozen']:
                    frozen_seen = True
                elif frozen_seen:
                    stable = False
        self.client.check(stable, '固定执行预算阶段的逐页进度不改修订，仅允许首次采纳预算增加一次修订')
        return task, snapshots

    def verify_selected_publication(self, task: dict[str, Any], expected_paths: set[str], album_id: str = '1010') -> dict[str, Any]:
        """核对最终清单、真实文件、字节总数和媒体目录外的私密进度。"""
        status, operation = self.worker_request('/v1/operations/' + task['id'])
        self.client.check(status == 200 and operation['state'] == 'published', '真实worker只在完整所选页面核验后标记发布')
        self.client.check({file['path'] for file in operation['files']} == expected_paths, '最终发布清单只包含所选章节的完整固定路径')
        directory: Path = self.worker_root / operation['relativeDir']  # 真实worker已验证的发布相对根。
        actual: set[str] = {path.relative_to(directory).as_posix() for path in directory.rglob('*') if path.is_file()}  # 不忽略任何额外控制文件。
        total_bytes: int = sum((directory / path).stat().st_size for path in expected_paths)  # 来自实际图片文件的最终字节总数。
        self.client.check(actual == expected_paths and operation['bytes'] == total_bytes and task['bytes'] == total_bytes, '无未选中或控制文件进入发布，最终字节数不重复累计实时进度')
        self.client.check(sum(file['size'] for file in operation['files']) == total_bytes, '发布清单逐文件长度与操作及任务的最终字节事实一致')
        checkpoint: Path = self.worker_root / 'private-state' / 'jmcomic' / task['id'] / 'progress.json'  # 进度只允许出现在私密子目录。
        progress: dict[str, Any] = json.loads(checkpoint.read_text(encoding='utf-8'))
        self.client.check(set(progress) == {'completedPages', 'totalPages', 'bytes', 'reusedPages'} and progress['completedPages'] == len(expected_paths) and progress['bytes'] == total_bytes, '四字段进度留在任务专属私密子目录并与最终真实页面一致')
        calls = self.fixture_calls('download', album_id)
        self.client.check(bool(calls) and all(call['hasCheckpoint'] and call['hasBinding'] for call in calls), '真实worker为下载传递任务专属checkpoint与预览绑定摘要')
        self.verify_reader(task, len(expected_paths))
        return operation

    def verify_over_budget(self, source: dict[str, Any]) -> None:
        """证明超预算目录只能展示，减少选章后才可创建真实获取任务。"""
        preview = self.preview(source, '1011')
        metadata = preview['jmcomic']
        self.client.check(metadata['overBudget'] and metadata['pageCount'] == 1502 and len(metadata['chapters']) == 2, '超预算全本仍返回有界完整目录以便减少选择')
        blocked_body = self.task_body(preview)
        self.client.check(self.client.request('/api/collection/tasks', 'POST', blocked_body)[0] == 422 and self.download_count('1011') == 0, '应用禁止从超预算全本预览创建下载任务')
        worker_input = {'kind': 'jmcomic', 'profile': 'comic', 'albumId': '1001', 'maxBytes': 20971520, 'maxFiles': 3}
        status, worker_preview = self.worker_request('/v1/previews', 'POST', worker_input)
        self.client.check(status == 200 and worker_preview['jmcomic']['overBudget'] and worker_preview['jmcomic']['pageCount'] == 4, 'worker保留低预算全本预览的只读章节目录')
        operation_id: str = str(uuid.uuid4())  # 超预算拒绝不保存该编号。
        self.client.check(self.worker_request('/v1/operations', 'POST', dict(worker_input, id=operation_id, previewId=worker_preview['id']))[0] == 422, 'worker独立拒绝超预算预览创建获取操作')
        self.client.check(self.worker_request('/v1/operations/' + operation_id)[0] == 404, '超预算拒绝不会留下可执行的worker操作')
        subset = self.preview(source, '1011', ['11'])
        self.client.check(subset['jmcomic']['pageCount'] == 2 and not subset['jmcomic'].get('overBudget', False), '减少为小章节后重新预览解除超预算状态')
        task = self.client.json('/api/collection/tasks', 'POST', self.task_body(subset))['task']
        task = self.wait_collection(task['id'], lambda item: item['state'] == 'failed' or item['importState'] == 'imported')
        self.verify_selected_publication(task, {'00001/00001.jpg', '00001/00002.jpg'}, '1011')

    def verify_full_chapter_drift(self) -> None:
        """保持旧全本身份兼容时，逐章页数漂移仍必须独立拒绝获取成功。"""
        worker_input: dict[str, Any] = {'kind': 'jmcomic', 'profile': 'comic', 'albumId': '1012', 'maxBytes': 20971520, 'maxFiles': 100}  # 故意省略选章以覆盖旧全本身份。
        status, original = self.worker_request('/v1/previews', 'POST', worker_input)
        self.client.check(status == 200 and [chapter['pageCount'] for chapter in original['jmcomic']['chapters']] == [2, 2], '目录漂移样例先冻结默认全本两章各两页的预览')
        flag: Path = self.fixture_dir / 'metadata-drift'  # 仅控制本次1012样例，不访问外部元数据。
        flag.write_text('controlled chapter page-count drift', encoding='utf-8')
        try:
            status, changed = self.worker_request('/v1/previews', 'POST', worker_input)
            self.client.check(status == 200 and changed['jmcomic']['pageCount'] == original['jmcomic']['pageCount'] == 4 and changed['identity'] == original['identity'] and [chapter['pageCount'] for chapter in changed['jmcomic']['chapters']] == [1, 3], '全本总页数与旧身份不变时，实际章节目录已从2+2漂为1+3')
            operation_id: str = str(uuid.uuid4())  # 原始预览仍必须通过执行时的独立目录核对。
            status, operation = self.worker_request('/v1/operations', 'POST', dict(worker_input, id=operation_id, previewId=original['id']))
            self.client.check(status == 202, '使用原冻结预览提交真实worker操作以验证获取边界')
            deadline: float = time.monotonic() + 20  # 只等待本次真实操作到稳定终态。
            while operation.get('state') not in ('failed', 'acquired', 'published', 'canceled') and time.monotonic() < deadline:
                time.sleep(.1)
                _, operation = self.worker_request('/v1/operations/' + operation_id)
            self.client.check(operation.get('state') == 'failed' and operation.get('files') == [] and operation.get('bytes') == 0, '即使总页数和旧摘要相同，逐章页数漂移仍使真实获取失败')
            self.client.check(not (self.worker_root / 'complete' / operation_id).exists(), '同总页数的分章漂移不能产生任何已发布漫画目录')
        finally:
            flag.unlink(missing_ok=True)

    def run_jmcomic(self) -> None:
        """执行高级协议端到端验证，保留可复核且明确标注边界的证据。"""
        source = self.initialize()
        self.verify_search_filters(source)
        self.verify_chapter_previews(source)
        preview = self.preview(source, '1010', ['13', '11'])
        self.client.check(preview['jmcomic']['selectedChapterIds'] == ['11', '13'] and preview['jmcomic']['pageCount'] == 5 and len(preview['jmcomic']['chapters']) == 3, '逆序明确选章规范为上游顺序，同时仍保留完整三章目录')
        body = self.task_body(preview)
        self.client.check(self.client.request('/api/collection/tasks', 'POST', dict(body, chapterIds=['12']))[0] == 400, '公开任务接口拒绝脱离服务端冻结预览另传章节')
        task = self.client.json('/api/collection/tasks', 'POST', body)['task']
        self.client.check(self.client.json('/api/collection/tasks', 'POST', body)['task']['id'] == task['id'], '相同章节预览和UUID重试始终返回同一持久任务')
        different = self.preview(source, '1010', ['12'])
        self.client.check(self.client.request('/api/collection/tasks', 'POST', dict(body, previewId=different['id']))[0] == 409, '相同请求UUID不能改绑另一个章节选择')
        self.client.check(self.client.request('/api/collection/tasks', 'POST', dict(body, requestId=str(uuid.uuid4())))[0] == 409, '同一章节选择的新UUID仍识别为重复资源')
        imported, snapshots = self.watch_selected_task(task['id'], 5)
        paths: set[str] = {'00001/00001.jpg', '00001/00002.jpg', '00003/00001.jpg', '00003/00002.jpg', '00003/00003.jpg'}  # 故意跳过第二章。
        self.verify_selected_publication(imported, paths)
        self.client.check(self.download_count('1010') == 1, '章节选择的未知响应重试不会触发第二次真实协议获取')
        other_body = self.task_body(different)
        other = self.client.json('/api/collection/tasks', 'POST', other_body)['task']
        other, second_snapshots = self.watch_selected_task(other['id'], 3)
        self.verify_selected_publication(other, {'00002/00001.jpg', '00002/00002.jpg', '00002/00003.jpg'})
        self.client.check(other['id'] != task['id'] and self.download_count('1010') == 2, '同一本的不同章节选择拥有独立身份和完整发布目录')
        with sqlite3.connect(self.root / 'data/library.db') as database:
            database.execute('UPDATE collection_previews SET expires_at=? WHERE id=?', ('2000-01-01T00:00:00Z', preview['id']))
        self.client.check(self.client.json('/api/collection/tasks', 'POST', body)['task']['id'] == task['id'], '已受理提交在预览过期后仍用完全相同body确认原任务')
        self.verify_over_budget(source)
        self.verify_full_chapter_drift()
        public = json.dumps({'task': self.client.json('/api/collection/tasks/' + task['id']), 'preview': preview}, ensure_ascii=False)
        token: str = self.token_file.read_text(encoding='utf-8').strip()  # 仅内存比较，不写入共享证据。
        self.client.check(token not in public and self.credentials['password'] not in public and all(field not in public for field in ('checkpointDir', 'outputDir', 'binding', 'proxy')), '高级公开元数据与页面进度不泄露令牌、路径或私密绑定')
        self.stop()
        self.stop_worker()
        self.start_worker()
        self.start()
        self.client.json('/api/login', 'POST', self.credentials)
        restored = self.client.json('/api/collection/tasks/' + task['id'])['task']
        self.client.check(restored['importState'] == 'imported' and restored['itemIds'] == imported['itemIds'], '包含私密进度子目录的worker与应用重启后仍恢复原发布关联')
        self.client.check(self.client.json('/api/collection/tasks', 'POST', body)['task']['id'] == task['id'] and self.download_count('1010') == 2, '重启并过期后相同不可变提交不会重复获取任意章节')
        logs: str = '\n'.join(path.read_text(encoding='utf-8', errors='replace') for path in (self.root / 'worker.log', self.root / 'application.log') if path.exists())  # 只在本地检查，不回显内容。
        self.client.check(token not in logs and self.credentials['password'] not in logs, '高级下载和重启日志不包含测试凭据或worker令牌')
        evidence: dict[str, Any] = {'realApplication': True, 'realWorker': True, 'pythonBridgeExecuted': False, 'upstreamProtocolFixture': True, 'realSiteSearch': False, 'realSiteDownload': False, 'dockerExecuted': False, 'firstSelection': ['11', '13'], 'secondSelection': ['12'], 'progressSnapshots': snapshots, 'secondProgressSnapshots': second_snapshots, 'assertions': self.client.passed}  # 明确区分协议样例与真实依赖/站点证据。
        (self.root / 'advanced-evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'高级漫画协议验证通过：{self.client.passed}项；真实应用与worker，Go协议样例；Python缓存与真实站点由独立边界另验。', flush=True)


class JMComicSpaceHarness(JMComicHarness):
    """复用固定图片协议样例，在隔离数据卷上验证真实空间边界。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """把漫画硬上限设置为高于卷空闲量，避免创建任何占位大文件。"""
        super().__init__(args, root)
        self.byte_limit: int = shutil.disk_usage(root).free + (1 << 30)  # 大于真实可用量的硬上限。
        if self.byte_limit >= (1 << 40):
            raise Blocked('当前卷余量接近或超过执行端1TiB预算上限，无法构造空间准入回归')
        self.env['NAS_COLLECTION_MAX_BYTES'] = str(self.byte_limit)
        self.worker_env['NAS_COLLECTION_WORKER_MAX_BYTES'] = str(self.byte_limit)
        self.worker_env['NAS_COLLECTION_WORKER_MIN_FREE_MB'] = '512'

    def saved_operation(self, operation_id: str) -> dict[str, Any]:
        """只读取本次隔离执行端的持久请求，用于比较重试前后身份。"""
        return json.loads((self.worker_root / 'private-state' / (operation_id + '.json')).read_text(encoding='utf-8'))

    def run_jmcomic(self) -> None:
        """验证大上限小漫画可入库、真实低余量拒绝及正常API恢复原任务。"""
        source = self.initialize()
        client = self.client
        client.check(self.byte_limit > shutil.disk_usage(self.worker_root).free, '回归预算大于暂存卷可用空间，不依赖稀疏或占位文件')
        task, _ = self.create(source, '1001')
        complete = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        client.check(complete['importState'] == 'imported', '未知总字节的漫画不会因为硬上限大于可用空间而被误拒绝')
        self.verify_reader(complete)
        saved = self.saved_operation(task['id'])
        client.check(saved['request']['maxBytes'] == self.byte_limit, '空间修复保持原硬字节上限，没有扩大或重写请求')

        # 只修改隔离执行端阈值，不填满磁盘，也不降低生产保护。
        self.stop_worker()
        reserve_mb: int = shutil.disk_usage(self.worker_root).free // (1 << 20) + 512  # 必定高于当前可用余量。
        self.worker_env['NAS_COLLECTION_WORKER_MIN_FREE_MB'] = str(reserve_mb)
        self.start_worker()
        failed, _ = self.create(source, '1003')
        failed = self.wait_collection(failed['id'], lambda item: item['state'] == 'failed')
        client.check(failed['message'] == '暂存卷空间不足或低于保留限制' and self.download_count('1003') == 0, '真实低于保留阈值时下载启动前仍明确拒绝')
        client.check(not failed['itemIds'] and not (self.worker_root / 'complete' / failed['id']).exists(), '低余量失败没有发布文件或伪造入库')
        original = self.saved_operation(failed['id'])

        self.stop_worker()
        self.worker_env['NAS_COLLECTION_WORKER_MIN_FREE_MB'] = '512'
        self.start_worker()
        failed = client.json('/api/collection/tasks/' + failed['id'])['task']
        client.json('/api/collection/tasks/' + failed['id'] + '/actions', 'POST', {'action': 'retry', 'revision': failed['revision']})
        retried = self.wait_collection(failed['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        current = self.saved_operation(failed['id'])
        client.check(retried['importState'] == 'imported' and self.download_count('1003') == 1, '余量恢复后正常应用API重试原任务并完成真实图片入库')
        client.check(original['request'] == current['request'] and original['operation']['requestHash'] == current['operation']['requestHash'] and current['attempts'] == 2, '重试保留原UUID、冻结请求、请求摘要和明确执行次数')
        self.verify_reader(retried)
        print(f'漫画空间集成验证通过：{client.passed}项；真实应用与worker、固定图片样例，未访问真实站点。', flush=True)


class PageBudgetHarness(JMComicHarness):
    """覆盖配置保存、页面边界、冻结重试和1500张真实图片发布入库。"""

    def save_budget(self, source: dict[str, Any], pages: int) -> dict[str, Any]:
        """按正式完整编辑协议更新单一来源，保留其修订归属。"""
        body: dict[str, Any] = {key: source[key] for key in ('kind', 'name', 'enabled', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}
        body['jmcomicMaxPages'] = pages
        return self.client.json('/api/collection/sources/' + source['id'], 'PATCH', body)['source']

    def task_input(self, preview: dict[str, Any]) -> dict[str, Any]:
        """冻结与页面预算绑定的预览，公开任务请求不重复携带可变预算。"""
        return {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}

    def run_jmcomic(self) -> None:
        """只记录实际执行的配置和媒体证据，始终由基类清理自有服务。"""
        source: dict[str, Any] = self.initialize()  # 缺省字段创建来源，覆盖旧客户端兼容。
        self.client.check(source['jmcomicMaxPages'] == 1500, '省略页数预算的新来源默认1500页')
        _, caps = self.worker_request('/v1/capabilities')
        self.client.check(caps['jmcomicMaxPages'] == 10000 and caps['maxFiles'] == 100, '执行端漫画页面上限独立于原通用100文件样例预算')
        sources = self.client.json('/api/collection/sources')['sources']
        self.client.check(next(item for item in sources if item['id'] == source['id'])['jmcomicMaxPages'] == 1500, '来源列表返回实际1500页默认配置')
        legacy = self.source('jmcomic', '历史缺省页面预算来源')
        with sqlite3.connect(self.root / 'data/library.db') as database:
            legacy.pop('jmcomicMaxPages')
            database.execute('UPDATE collection_sources SET body=? WHERE id=?', (json.dumps(legacy), legacy['id']))
        restored_legacy = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == legacy['id'])
        self.client.check(restored_legacy['jmcomicMaxPages'] == 1500 and self.preview(restored_legacy, '1001')['jmcomic']['maxPages'] == 1500, '历史数据库来源缺少字段时读取及预览均默认1500页')
        for extra in ({'maxFiles': 10000}, {'jmcomicMaxPages': 10000}):
            self.client.check(self.client.request('/api/collection/previews', 'POST', dict({'sourceId': source['id'], 'albumId': '1001'}, **extra))[0] == 400, '公开预览不能绕过来源配置直接提升页面预算')
        self.client.check(self.worker_request('/v1/previews', 'POST', {'kind': 'web', 'url': 'https://example.invalid/video', 'maxFiles': 101})[0] == 400, '漫画独立预算不扩大普通网页执行端文件上限')
        exact: dict[str, Any] = self.preview(source, '1020')  # 1500页，仅元数据阶段。
        over: dict[str, Any] = self.preview(source, '1021')  # 1501页，必须拒绝实际任务。
        self.client.check(exact['jmcomic']['maxPages'] == 1500 and exact['jmcomic']['pageCount'] == 1500 and not exact['jmcomic'].get('overBudget', False), '默认预算允许恰好1500页并公开实际预算')
        self.client.check(over['jmcomic']['maxPages'] == 1500 and over['jmcomic']['overBudget'], '默认预算把1501页目录标记为只读超预算')
        self.client.check(self.client.request('/api/collection/tasks', 'POST', self.task_input(over))[0] == 422 and self.download_count('1021') == 0, '超预算不能创建任务且不会启动图片获取')
        original_body: dict[str, Any] = self.task_input(exact)  # 提交后来源编辑也不能改写预算。
        original: dict[str, Any] = self.client.json('/api/collection/tasks', 'POST', original_body)['task']
        source = self.save_budget(source, 1)
        original = self.wait_collection(original['id'], lambda task: task['state'] == 'failed' or task['importState'] == 'imported', timeout=180)
        self.client.check(original['importState'] == 'imported', '来源改为1页后已受理的1500页任务仍按原预算发布入库')
        _, operation = self.worker_request('/v1/operations/' + original['id'])
        self.client.check(operation['state'] == 'published' and len(operation['files']) == 1500, '真实执行端独立校验并发布全部1500张图片')
        media = self.client.json('/api/items/' + str(original['itemIds'][0]) + '/comic')
        self.client.check(len(media['pages']) == 1500, '目录漫画扫描实际聚合1500页而非仅通过协议计数')
        status, _, payload = self.client.request(media['pages'][-1]['url'])
        self.client.check(status == 200 and len(payload) > 0, '1500页漫画最后一页通过原鉴权图片接口可读')
        self.client.check(self.preview(source, '1001')['jmcomic']['overBudget'], '自定义小预算对后续新预览立即生效')
        self.client.check(self.client.request('/api/collection/tasks', 'POST', self.task_input(exact))[0] == 409, '来源编辑后旧未受理预览不能用于新任务')
        source = self.save_budget(source, 1600)
        self.client.check(not self.preview(source, '1022')['jmcomic'].get('overBudget', False), '前端配置可升至1600页而不被通用文件预算拦截')
        source = self.set_source_enabled(source, False)
        self.client.check(source['jmcomicMaxPages'] == 1600, '旧客户端停用来源时省略字段仍保留自定义1600页')
        source = self.set_source_enabled(source, True)
        self.client.check(source['jmcomicMaxPages'] == 1600, '重新启用来源保留原自定义预算')
        for invalid in (0, -1, 10001, 1.5, '1500', None, True):
            body = {key: source[key] for key in ('kind', 'name', 'enabled', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}
            body['jmcomicMaxPages'] = invalid
            self.client.check(self.client.request('/api/collection/sources/' + source['id'], 'PATCH', body)[0] == 400, '来源拒绝零负数越界小数字符串null和布尔预算')
        bad_kind: dict[str, Any] = {'kind': 'web', 'name': '无效普通来源预算', 'enabled': True, 'rootId': '', 'path': '', 'allowPrivate': False, 'refreshMinutes': 30, 'outputProfile': 'video', 'externalUrl': '', 'jmcomicMaxPages': 1500}
        self.client.check(self.client.request('/api/collection/sources', 'POST', bad_kind)[0] == 400, '普通网页来源不能接收漫画页面配置')
        for maximum in (1, 10000):
            source = self.save_budget(source, maximum)
            self.client.check(source['jmcomicMaxPages'] == maximum and self.preview(source, '1001')['jmcomic']['maxPages'] == maximum, '配置整数边界1和10000能保存并传至执行端')
        # 失败重试复用旧页数预算，不能随来源后来缩小而降为2页。
        source = self.save_budget(source, 500)
        flag: Path = self.fixture_dir / 'fail-download'  # 仅本次受控1008样例故意失败。
        flag.write_text('controlled first-attempt failure', encoding='utf-8')
        failed, frozen = self.create(source, '1008')
        failed = self.wait_collection(failed['id'], lambda task: task['state'] == 'failed')
        _, before = self.worker_request('/v1/operations/' + failed['id'])
        source = self.save_budget(source, 2)
        flag.unlink()
        self.client.json('/api/collection/tasks/' + failed['id'] + '/actions', 'POST', {'action': 'retry', 'revision': failed['revision']})
        retried = self.wait_collection(failed['id'], lambda task: task['importState'] == 'imported')
        _, after = self.worker_request('/v1/operations/' + failed['id'])
        calls = [json.loads(line) for line in (self.fixture_dir / 'calls.jsonl').read_text(encoding='utf-8').splitlines()]
        downloads = [call for call in calls if call['action'] == 'download' and call['albumId'] == '1008']
        self.client.check(retried['importState'] == 'imported' and before['requestHash'] == after['requestHash'] and all(call['maxFiles'] == 500 for call in downloads), '来源变为2页后失败重试仍保留原500页预算和请求摘要')
        self.client.check(self.client.json('/api/collection/tasks', 'POST', frozen)['task']['id'] == failed['id'], '已接受的原任务请求在来源编辑后仍按同一UUID幂等确认')
        self.stop()
        self.stop_worker()
        self.start_worker()
        self.start()
        self.client.json('/api/login', 'POST', self.credentials)
        restored = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])
        self.client.check(restored['jmcomicMaxPages'] == 2, '应用和worker重启后保留来源自定义预算')
        restored_task = self.client.json('/api/collection/tasks/' + original['id'])['task']
        self.client.check(restored_task['importState'] == 'imported' and restored_task['itemIds'] == original['itemIds'], '重启历史产物复核沿用原1500页预算并保留媒体编号')
        status, _, payload = self.client.request(media['pages'][-1]['url'])
        self.client.check(status == 200 and len(payload) > 0, '来源缩小及双服务重启后1500页成品仍可阅读')
        print(f'漫画页面预算验证通过：{self.client.passed}项；1500张真实样例图片完成发布入库与阅读。', flush=True)


class JMComicAddressSettingsHarness(JMComicHarness):
    """验证来源地址动态保存、服务端注入和已接受任务的冻结配置。"""

    def source_input(self, source: dict[str, Any]) -> dict[str, Any]:
        """生成旧客户端兼容的完整来源提交体，地址可显式增加或保持省略。"""
        return {key: source[key] for key in ('kind', 'name', 'enabled', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}

    def address_hash(self, addresses: dict[str, Any]) -> str:
        """以与Go样例相同的规范JSON计算摘要，不把地址写入日志。"""
        return hashlib.sha256(json.dumps(addresses, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def calls(self) -> list[dict[str, Any]]:
        """读取本次隔离样例调用记录，仅包含安全摘要和固定计数。"""
        record: Path = self.fixture_dir / 'calls.jsonl'  # 尚未调用桥接时没有记录文件。
        return [json.loads(line) for line in record.read_text(encoding='utf-8').splitlines()] if record.exists() else []

    def save_addresses(self, source: dict[str, Any], addresses: dict[str, Any]) -> dict[str, Any]:
        """通过正式来源修订接口替换完整地址配置。"""
        return self.client.json('/api/collection/sources/' + source['id'], 'PATCH', dict(self.source_input(source), jmcomicAddresses=addresses))['source']

    def run_jmcomic(self) -> None:
        """覆盖新旧来源、严格校验、即时生效、失败重试及双服务重启。"""
        source: dict[str, Any] = self.initialize()
        endpoint: str = '/api/collection/sources/' + source['id'] + '/jmcomic/search'  # 管理员来源级搜索。
        refresh_endpoint: str = '/api/collection/sources/' + source['id'] + '/jmcomic/addresses/refresh'  # 刷新只接收已保存来源的空请求。
        caps: dict[str, Any] = self.client.json('/api/collection/capabilities')
        defaults: dict[str, Any] = caps.get('jmcomicAddressDefaults', {})
        self.client.check(set(defaults) == {'apiDomains', 'imageDomains', 'htmlDomains', 'domainServerUrls', 'redirectUrl', 'publicationUrl', 'autoUpdateApi', 'autoUpdateImages'}, '能力提供完整可编辑地址默认值')
        self.client.check(bool(defaults['apiDomains']) and bool(defaults['imageDomains']) and defaults['autoUpdateApi'] and defaults['autoUpdateImages'], '默认域名池与原自动更新行为保持一致')
        self.client.check('jmcomicAddresses' not in source, '旧客户端新建来源省略地址保持旧协议JSON')
        self.client.check(not any(call['action'] == 'addresses' for call in self.calls()), '读取能力或打开来源不隐式执行地址刷新')
        self.client.check(Client(self.base).request(refresh_endpoint, 'POST', {})[0] == 401, '地址刷新要求管理员认证')
        self.client.check(self.client.request(refresh_endpoint, 'POST', {}, {'Origin': 'https://foreign.invalid'})[0] == 403, '地址刷新保留同源保护')
        self.client.check(self.client.request(refresh_endpoint, 'POST', {'jmcomicAddresses': defaults})[0] == 400, '地址刷新拒绝浏览器临时配置')
        refreshed: dict[str, Any] = self.client.json(refresh_endpoint, 'POST', {})
        source = refreshed['source']
        self.client.check(refreshed['jmcomicAddressStatus']['addresses']['apiDomains'] == ['discovered-api.example.com'] and source['revision'] == 1, '手动刷新回显自动发现地址但不增加来源配置修订')
        self.client.json(endpoint, 'POST', {'query': 'fixture', 'page': 1})
        self.client.check(self.calls()[-1]['addressesHash'] == '', '缺省来源搜索不增加地址字段或改变旧请求')
        custom: dict[str, Any] = {'apiDomains': ['api-one.example.com', 'api-two.example.com:443'], 'imageDomains': ['images.example.com'], 'htmlDomains': ['html.example.com'], 'domainServerUrls': ['https://discovery.example.com/nodes'], 'redirectUrl': 'https://entry.example.com/go', 'publicationUrl': 'https://publication.example.com/', 'autoUpdateApi': False, 'autoUpdateImages': False}
        created: dict[str, Any] = self.source('jmcomic', '新建地址配置来源', jmcomicAddresses=custom)
        self.client.check(created['jmcomicAddresses'] == custom and created['revision'] == 1, '新建来源可直接提交完整地址配置并保存')
        source = self.save_addresses(source, custom)
        self.client.check('jmcomicAddressStatus' not in source, '修改来源地址后清除旧发现快照')
        self.client.check(source['jmcomicAddresses'] == custom, '来源保存后完整回显各组地址与独立开关')
        self.client.check(next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])['jmcomicAddresses'] == custom, '来源列表读取已持久地址配置')
        stale_revision: int = source['revision'] - 1  # 旧修订不能覆盖后来保存的地址。
        self.client.check(self.client.request('/api/collection/sources/' + source['id'], 'PATCH', dict(self.source_input(source), revision=stale_revision, jmcomicAddresses=defaults))[0] == 409, '地址编辑仍服从来源修订冲突检查')
        searched: dict[str, Any] = self.client.json(endpoint, 'POST', {'query': 'fixture', 'page': 1})
        self.client.check(self.calls()[-1]['addressesHash'] == self.address_hash(custom), '保存地址后新搜索无需重启即透传新配置')
        self.client.check(searched['jmcomicAddressStatus']['addresses'] == custom, '关闭自动更新的搜索回显实际手动地址')
        source = self.set_source_enabled(source, False)
        self.client.check(source['jmcomicAddresses'] == custom, '旧客户端省略地址停用来源时保留已保存配置')
        self.client.check(self.client.request(refresh_endpoint, 'POST', {})[0] == 409, '已停用来源不能触发地址刷新')
        source = self.set_source_enabled(source, True)
        self.client.check(source['jmcomicAddresses'] == custom, '重新启用来源保留地址配置')
        for invalid in (None, {}, [], 'invalid', dict(custom, apiDomains=[]), dict(custom, apiDomains=['https://bad.example.com/path']), dict(custom, apiDomains=['same.example.com', 'same.example.com']), dict(custom, domainServerUrls=[], autoUpdateApi=True), dict(custom, redirectUrl='http://entry.example.com/'), dict(custom, publicationUrl='https://user:pass@example.com/'), dict(custom, autoUpdateImages=None), dict(custom, unknown='field')):
            self.client.check(self.client.request('/api/collection/sources/' + source['id'], 'PATCH', dict(self.source_input(source), jmcomicAddresses=invalid))[0] == 400, '非法地址对象被原子拒绝且不保存')
        other: dict[str, Any] = dict(self.source_input(source), kind='web', name='不可接收漫画地址的网页来源', jmcomicAddresses=custom)
        other.pop('revision', None)
        self.client.check(self.client.request('/api/collection/sources', 'POST', other)[0] == 400, '其他来源类型不能接收漫画地址配置')
        self.client.check(self.client.request(endpoint, 'POST', {'query': 'fixture', 'page': 1, 'jmcomicAddresses': custom})[0] == 400, '公开搜索不能绕过来源临时注入地址')
        self.client.check(self.client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': '1001', 'jmcomicAddresses': custom})[0] == 400, '公开预览不能临时注入地址')
        stale_preview: dict[str, Any] = self.preview(source, '1001')
        self.client.check(self.calls()[-1]['addressesHash'] == self.address_hash(custom), '元数据预览沿用服务端注入地址配置')
        observed: dict[str, Any] = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])
        self.client.check(observed['jmcomicAddressStatus']['addresses'] == custom and observed['revision'] == source['revision'], '预览成功后来源回显实际地址且不使原预览失效')
        flag: Path = self.fixture_dir / 'fail-download'  # 仅使本次1008协议样例首次下载失败。
        flag.write_text('controlled first-attempt failure', encoding='utf-8')
        failed, frozen_body = self.create(source, '1008')
        failed = self.wait_collection(failed['id'], lambda task: task['state'] == 'failed')
        _, before = self.worker_request('/v1/operations/' + failed['id'])
        changed: dict[str, Any] = dict(custom, apiDomains=['new-api.example.com'], imageDomains=['new-images.example.com'], autoUpdateApi=True, autoUpdateImages=True)
        source = self.save_addresses(source, changed)
        self.client.check('jmcomicAddressStatus' not in source, '地址和自动更新开关变化后立即清除旧回显')
        self.client.json(endpoint, 'POST', {'query': 'fixture', 'page': 1})
        self.client.check(self.calls()[-1]['addressesHash'] == self.address_hash(changed), '地址和发现开关修改后新搜索立即使用新配置')
        refreshed = self.client.json(refresh_endpoint, 'POST', {})
        self.client.check(refreshed['jmcomicAddressStatus']['addresses']['apiDomains'] == ['discovered-api.example.com'] and refreshed['source']['jmcomicAddresses'] == changed, '自动更新地址与管理员配置分别回显且刷新不覆盖配置')
        invalid_status: Path = self.fixture_dir / 'invalid-address-status'  # 非法worker回显不能覆盖最近一次有效观察。
        invalid_status.write_text('controlled invalid address status', encoding='utf-8')
        try:
            self.client.check(self.client.request(refresh_endpoint, 'POST', {})[0] == 502, '无效地址观察返回明确失败而不是伪造成功')
            unchanged: dict[str, Any] = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])
            self.client.check(unchanged['jmcomicAddressStatus'] == refreshed['jmcomicAddressStatus'], '地址刷新失败保留上次有效快照和观察时间')
        finally:
            invalid_status.unlink(missing_ok=True)
        stale_body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': stale_preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}
        self.client.check(self.client.request('/api/collection/tasks', 'POST', stale_body)[0] == 409, '来源地址变更使旧未接受预览失效')
        flag.unlink()
        self.client.json('/api/collection/tasks/' + failed['id'] + '/actions', 'POST', {'action': 'retry', 'revision': failed['revision']})
        retried = self.wait_collection(failed['id'], lambda task: task['state'] == 'failed' or task['importState'] == 'imported')
        _, after = self.worker_request('/v1/operations/' + failed['id'])
        downloads: list[dict[str, Any]] = [call for call in self.calls() if call['action'] == 'download' and call['albumId'] == '1008']
        self.client.check(retried['importState'] == 'imported' and len(downloads) == 2 and all(call['addressesHash'] == self.address_hash(custom) for call in downloads) and before['requestHash'] == after['requestHash'], '失败任务重试保留原地址及请求摘要并完成发布入库')
        self.verify_reader(retried)
        self.client.check(self.client.json('/api/collection/tasks', 'POST', frozen_body)['task']['id'] == failed['id'], '地址编辑后已接受的原UUID仍幂等返回原任务')
        self.stop()
        self.stop_worker()
        self.start_worker()
        self.start()
        self.client.json('/api/login', 'POST', self.credentials)
        restored: dict[str, Any] = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])
        self.client.check(restored['jmcomicAddresses'] == changed, '应用与执行端重启后保留完整地址配置')
        self.client.check(restored['jmcomicAddressStatus']['addresses']['apiDomains'] == ['discovered-api.example.com'], '实际发现地址快照经过双服务重启后仍可回显')
        self.client.json(endpoint, 'POST', {'query': 'fixture', 'page': 1})
        self.client.check(self.calls()[-1]['addressesHash'] == self.address_hash(changed), '重启后新的搜索使用持久地址设置')
        restored_task: dict[str, Any] = self.client.json('/api/collection/tasks/' + failed['id'])['task']
        self.client.check(restored_task['importState'] == 'imported' and restored_task['itemIds'] == retried['itemIds'], '重启后原冻结地址任务和入库媒体关联保持有效')
        slow: Path = self.fixture_dir / 'slow-addresses'  # 本机确定性并发刷新，确保修改发生在网络工作期间。
        entered: Path = self.fixture_dir / 'addresses-entered'
        slow.write_text('controlled delayed address refresh', encoding='utf-8')
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(self.client.request, refresh_endpoint, 'POST', {})
                deadline: float = time.monotonic() + 10
                while not entered.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.client.check(entered.exists(), '并发刷新样例已进入真实worker桥接调用')
                restored = self.save_addresses(restored, custom)
                self.client.check(pending.result(timeout=20)[0] == 409, '刷新期间修改来源时旧地址快照CAS拒绝写回')
            latest: dict[str, Any] = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])
            self.client.check(latest['jmcomicAddresses'] == custom and 'jmcomicAddressStatus' not in latest, '过期刷新不能恢复已清除的旧快照或覆盖新配置')
        finally:
            slow.unlink(missing_ok=True)
        override: Path = self.fixture_dir / 'address-status-override.json'  # 固定同秒时间，确定性验证迟到响应的存储顺序。
        original_status: dict[str, Any] = {'addresses': custom, 'updatedAt': '2026-12-13T00:00:00.500000Z'}
        try:
            override.write_text(json.dumps(original_status), encoding='utf-8')
            self.client.check(self.client.json(refresh_endpoint, 'POST', {})['jmcomicAddressStatus'] == original_status, '清空观察后可保存首个带微秒时间的有效快照')
            replacement: dict[str, Any] = {**custom, 'apiDomains': ['late-response.example.com']}
            for stamp in ('2026-12-13T00:00:00.500000Z', '2026-12-13T00:00:00.499999Z'):
                override.write_text(json.dumps({'addresses': replacement, 'updatedAt': stamp}), encoding='utf-8')
                self.client.check(self.client.json(refresh_endpoint, 'POST', {})['jmcomicAddressStatus'] == original_status, '同秒相等或更早的迟到快照不能覆盖已保存的实际地址')
            newer_status: dict[str, Any] = {'addresses': replacement, 'updatedAt': '2026-12-13T00:00:00.500001Z'}
            override.write_text(json.dumps(newer_status), encoding='utf-8')
            self.client.check(self.client.json(refresh_endpoint, 'POST', {})['jmcomicAddressStatus'] == newer_status, '同秒内较新的微秒快照可以更新前端回显')
        finally:
            override.unlink(missing_ok=True)
        public: str = json.dumps({'preview': stale_preview, 'task': restored_task}, ensure_ascii=False)
        logs: str = '\n'.join(path.read_text(encoding='utf-8', errors='replace') for path in (self.root / 'worker.log', self.root / 'application.log'))
        self.client.check(all(host not in public and host not in logs for host in custom['apiDomains'] + changed['apiDomains'] + custom['imageDomains']), '任务预览响应和业务日志不泄露地址配置')
        evidence: dict[str, Any] = {'realApplication': True, 'realWorker': True, 'pythonBridgeExecuted': False, 'upstreamProtocolFixture': True, 'addressHashesOnly': True, 'realSiteSearch': False, 'realSiteDownload': False, 'assertions': self.client.passed}
        (self.root / 'address-settings-evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'漫画地址设置集成验证通过：{self.client.passed}项；真实应用与worker、固定图片协议样例，未访问真实站点。', flush=True)


class JMComicCatalogueCountHarness(JMComicHarness):
    """独立验证目录统计差异，避免额外入库样例干扰基础场景固定目标编号。"""

    def run_jmcomic(self) -> None:
        """仅运行本次页数差异专项，复用真实应用、执行端和固定协议样例。"""
        source: dict[str, Any] = self.initialize()
        normal: dict[str, Any] = self.preview(source, '1001')
        self.client.check('reportedPageCount' not in normal['jmcomic'], '相同页数旧响应省略新增可选字段')
        self.verify_catalogue_count_difference(source)
        print(f'漫画目录页数差异专项通过：{self.client.passed}项；真实应用与worker，固定上游协议样例。', flush=True)


class JMComicAsyncPreviewHarness(JMComicHarness):
    """覆盖真实主服务与执行端之间的异步漫画预览、会话归属及取消。"""

    def run_jmcomic(self) -> None:
        """在慢桥接仍运行时读状态，等待同一持久化预览或取消。"""
        source: dict[str, Any] = self.initialize()
        path: str = '/api/collection/previews'
        pending: dict[str, str] = {'Prefer': 'respond-async'}
        payload: dict[str, str] = {'sourceId': source['id'], 'albumId': '1040'}
        started: float = time.monotonic()
        status, headers, raw = self.client.request(path, 'POST', payload, pending)
        self.client.check(status == 202 and headers.get('Preference-Applied') == 'respond-async' and time.monotonic() - started < 1.5, '慢漫画提交立即返回而不阻塞原连接')
        request_id: str = json.loads(raw)['requestId']
        probe: str = f'{path}/pending/{request_id}'
        self.client.check(self.client.request(probe)[0] == 202, '原提交连接结束后，仍能查询运行中的预览')
        other: Client = Client(self.base)
        self.client.check(other.request(probe)[0] == 401, '匿名不能读取预览状态')
        other.json('/api/login', 'POST', self.credentials)
        self.client.check(other.request(probe)[0] == 404, '同一账号的另一个登录会话不能读取本次预览')
        self.client.check(other.request(probe, 'DELETE')[0] == 204 and self.client.request(probe)[0] != 404, '其他会话无法取消本次预览')
        until: float = time.monotonic() + 12
        while status == 202 and time.monotonic() < until:
            time.sleep(0.15)
            status, _, raw = self.client.request(probe)
        preview: dict[str, Any] = json.loads(raw).get('preview', {})
        self.client.check(status == 200 and preview['jmcomic']['albumId'] == '1040' and preview['id'] != request_id, '慢目录完成后返回真实任务可用的预览编号')
        self.client.check(self.client.json(probe)['preview']['id'] == preview['id'], '完成结果可重复读取且不创建第二份预览')
        status, _, raw = self.client.request(path, 'POST', payload, pending)
        cancel_path: str = f"{path}/pending/{json.loads(raw)['requestId']}"
        self.client.check(status == 202 and self.client.request(cancel_path, 'DELETE')[0] == 204 and self.client.request(cancel_path)[0] == 404, '关闭预览后不再交付结果')
        self.client.check(self.preview(source, '1001')['jmcomic']['albumId'] == '1001', '无异步偏好的旧客户端继续使用同步预览')


CASES: dict[str, type[JMComicHarness]] = {
    'core': JMComicHarness,  # 基础漫画搜索、任务、发布、阅读与恢复回归。
    'advanced': AdvancedJMComicHarness,  # 高级筛选、选章、进度与冻结身份回归。
    'space': JMComicSpaceHarness,  # 暂存卷实际可用空间、保留余量与原任务重试。
    'page-budget': PageBudgetHarness,  # 来源页数预算及一千五百张实际图片发布回归。
    'address-settings': JMComicAddressSettingsHarness,  # 来源全部地址动态配置、冻结和重启回归。
    'catalogue-count': JMComicCatalogueCountHarness,  # 来源标注差异、可见警告与当前目录缺页隔离。
    'async-preview': JMComicAsyncPreviewHarness,  # 慢目录短轮询及同会话生命周期。
}  # 每次只选择一个独立隔离场景，不隐式连跑基础或其他专项。


def main(harness_type: type[JMComicHarness] = JMComicHarness, root_prefix: str = 'jmcomic') -> None:
    """按显式场景复用隔离CLI，只创建仓库verify下的全新安全目录。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=tuple(CASES), default='core', help='只运行所选场景；默认core，专项不会重复运行基础验证')
    parser.add_argument('--binary', type=Path, required=True, help='提前构建的真实主服务')
    parser.add_argument('--worker-binary', type=Path, required=True, help='提前构建的真实资源获取执行端')
    parser.add_argument('--root', type=Path, help='必须为仓库.runtime/verify下不存在且无链接的隔离根目录')
    parser.add_argument('--serve', action='store_true', help='保留隔离浏览器服务，创建根目录stop文件后关闭')
    parser.set_defaults(rclone=None, ytdlp=None, ffmpeg=None, web_url='')
    args = parser.parse_args()
    for binary in (args.binary, args.worker_binary):
        if not binary.is_file():
            parser.error('应用或执行端不存在，请先构建')
    try:
        root = new_run_root(str(args.root) if args.root is not None else None, root_prefix if args.case == 'core' else 'jmcomic-' + args.case)
    except Blocked as error:
        parser.error(str(error))
    # 继承构建缓存约束，但不让用户实例配置、代理或外部连接进入本次样例。
    environment = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    # 保留可导入的基础入口；CLI专项只初始化所选类，避免重复启动服务与验证。
    selected_harness: type[JMComicHarness] = harness_type if args.case == 'core' else CASES[args.case]
    print('开始漫画隔离验证，场景：' + args.case, flush=True)
    harness = selected_harness(args, root)
    passed = False
    try:
        if args.serve:
            harness.serve_jmcomic()
        else:
            harness.run_jmcomic()
            passed = True
    finally:
        try:
            harness.close()
        except BaseException:
            passed = False
            raise
        finally:
            if not args.serve:
                result = {'passed': passed, 'case': args.case, 'assertions': harness.client.passed, 'realApplication': True, 'realWorker': True, 'pythonBridgeExecuted': False, 'upstreamProtocolFixture': True, 'realSiteSearch': False, 'realSiteDownload': False, 'dockerExecuted': False}
                (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
