"""隔离核验黄果原任务续传；分别记录固定官方下载器和正式服务协议样例证据。"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import traceback
import uuid
from typing import Any

from project_env import ROOT, run_cli
from verify_baseline import clean_environment, file_identity, new_run_root, write_json
import verify_uav
from verify_uav import UAVHarness
from ytdlp_runtime import EXE_SHA256


RESUME_TOOL: str = r'''
        if strings.HasPrefix(id,"huangguo-42-ep-") || id == "3021" {
            continuing := true
            for _, argument := range os.Args[1:] { if argument == "--no-continue" { continuing = false } }
            callsPath := filepath.Join(directory,"resume-calls.jsonl")
            file,err := os.OpenFile(callsPath,os.O_APPEND|os.O_CREATE|os.O_WRONLY,0600)
            if err != nil { os.Exit(8) }
            partial,_ := os.ReadFile("media.download.part")
            ledger,_ := os.ReadFile("media.download.ytdl")
            _ = json.NewEncoder(file).Encode(map[string]any{"videoId":id,"resume":continuing,"partialBytes":len(partial),"ledger":len(ledger)>0})
            _ = file.Close()
            body,err := os.ReadFile(filepath.Join(directory,"fixture.ts"))
            if err != nil { os.Exit(8) }
            flag := filepath.Join(directory,"first-failed-"+id)
            if _,err := os.Stat(flag); os.IsNotExist(err) {
                if os.WriteFile(flag,[]byte("first"),0600) != nil { os.Exit(8) }
                if os.WriteFile("media.download.part",body[:len(body)/2],0600) != nil { os.Exit(8) }
                if os.WriteFile("media.download.ytdl",[]byte(`{"downloader":{"current_fragment":{"index":1}}}`),0600) != nil { os.Exit(8) }
                os.Exit(4)
            }
            if continuing {
                if string(partial) != string(body[:len(body)/2]) || !strings.Contains(string(ledger),`"index":1`) { os.Exit(7) }
                if id == "huangguo-42-ep-12" || id == "huangguo-42-ep-14" { os.Exit(4) }
                if id == "huangguo-42-ep-17" { time.Sleep(90*time.Second); os.Exit(4) }
                if id == "huangguo-42-ep-18" { _,_ = os.Stderr.WriteString("No space left on device"); os.Exit(4) }
                if id == "huangguo-42-ep-24" {
                    requested := false
                    for _, line := range strings.Split(input.Manifest,"\n") {
                        line = strings.TrimSpace(line)
                        if strings.HasPrefix(line,"http://uav-media.invalid/") {
                            requested = true
                            response,requestErr := http.Get(line)
                            if requestErr == nil { _ = response.Body.Close() }
                        }
                    }
                    if !requested { os.Exit(9) }
                    os.Exit(4)
                }
                if id == "huangguo-42-ep-13" { body = []byte("controlled invalid media after resume") }
                if os.Remove("media.download.part") != nil || os.Remove("media.download.ytdl") != nil { os.Exit(8) }
            } else {
                if len(partial)>0 || len(ledger)>0 { os.Exit(8) }
                if id == "huangguo-42-ep-14" { os.Exit(4) }
            }
            if os.WriteFile(outputPath,body,0600) != nil { os.Exit(8) }
            return
        }
'''  # 仅样例工具模拟账本与片段保留；完整封装、解码、发布和入库使用正式代码。


class ResumeHarness(UAVHarness):
    """在既有真实应用、worker、FFmpeg闭环中注入有限故障样例。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """只改变本次编译的协议工具，立即恢复共享脚本常量。"""
        original: str = verify_uav.FIXTURE_GO  # 其他脚本保持原始行为。
        marker: str = '        if id == "1105" { os.Exit(4) }'
        assert original.count(marker) == 1
        fixture: str = original.replace(marker, RESUME_TOOL + "\n" + marker)
        fixture = fixture.replace('    "net/url"\n', '    "net/http"\n    "net/url"\n', 1)
        fixture = fixture.replace('    URL string `json:"url"`', '    Manifest string `json:"hls_media_playlist_data"` // 原生HLS清单仅供受控代理策略用例读取。\n    URL string `json:"url"`', 1)
        fixture = fixture.replace('if input.Site == "huangguo" {\n            output.(map[string]any)["mediaUrl"]', 'if input.Site == "huangguo" || input.VideoID == "3021" {\n            output.(map[string]any)["mediaUrl"]', 1)
        manifest_line: str = '            output.(map[string]any)["manifest"] = "#EXTM3U\\n#EXT-X-TARGETDURATION:2\\n#EXT-X-MEDIA-SEQUENCE:0\\n#EXTINF:2,\\nhttps://example.com/uav/segment.ts\\n#EXT-X-ENDLIST\\n"'
        changed_manifest: str = manifest_line + '\n            if _,err := os.Stat(filepath.Join(directory,"manifest-change-"+input.VideoID)); err == nil { output.(map[string]any)["manifest"] = strings.ReplaceAll(output.(map[string]any)["manifest"].(string),"segment.ts","segment.ts?version=2") }'
        assert fixture.count(manifest_line) >= 1
        fixture = fixture.replace(manifest_line, changed_manifest, 1)
        changed_manifest_gate: str = '            if _,err := os.Stat(filepath.Join(directory,"manifest-change-"+input.VideoID)); err == nil { output.(map[string]any)["manifest"] = strings.ReplaceAll(output.(map[string]any)["manifest"].(string),"segment.ts","segment.ts?version=2") }'
        assert fixture.count(changed_manifest_gate) == 1
        policy_manifest: str = changed_manifest_gate + '\n            if input.VideoID == "huangguo-42-ep-24" { output.(map[string]any)["manifest"] = strings.ReplaceAll(output.(map[string]any)["manifest"].(string),"https://example.com/uav/segment.ts","https://localhost/segment.ts") }'
        fixture = fixture.replace(changed_manifest_gate, policy_manifest, 1)
        verify_uav.FIXTURE_GO = fixture
        try:
            super().__init__(args, root)
        finally:
            verify_uav.FIXTURE_GO = original

    def calls(self, video_id: str) -> list[dict[str, Any]]:
        """读取本次下载器固定选项和分片事实，不保存媒体地址。"""
        path: Path = self.fixture_dir / 'resume-calls.jsonl'  # 本次受控调用账本。
        return [value for line in path.read_text(encoding='utf-8').splitlines() if (value := json.loads(line))['videoId'] == video_id] if path.exists() else []

    def failed(self, source: dict[str, Any], episode: int) -> tuple[dict[str, Any], str]:
        """以正式API创建一次真实失败任务，保存其隔离分片。"""
        video_id: str = f'huangguo-42-ep-{episode}'
        task, _ = self.create(source, video_id, 'huangguo')
        task = self.wait_collection(task['id'], lambda value: value['state'] == 'failed')
        self.client.check(len(self.calls(video_id)) == 1 and not self.calls(video_id)[0]['resume'], f'第{episode}集首次获取禁用旧分片复用')
        self.client.check((self.worker_root / 'staging' / task['id'] / 'media.download.part').exists(), f'第{episode}集失败保留本任务分片')
        return task, video_id

    def retry(self, task: dict[str, Any]) -> None:
        """沿用失败任务当前修订号提交明确重试，不创建新意图。"""
        self.client.json('/api/collection/tasks/' + task['id'] + '/actions', 'POST', {'action': 'retry', 'revision': task['revision']})

    def settled(self, task: dict[str, Any]) -> dict[str, Any]:
        """等候发布入库或确定失败，拒绝把排队视作成功。"""
        return self.wait_collection(task['id'], lambda value: value['state'] == 'failed' or value['importState'] == 'imported')

    def run_resume(self) -> dict[str, Any]:
        """覆盖续传、一次完整重下、状态无效与不可回退边界。"""
        source: dict[str, Any] = self.initialize()
        results: dict[str, Any] = {}
        for episode in (11, 12, 13, 14, 15, 16, 18, 20, 24):
            task, video_id = self.failed(source, episode)
            staging: Path = self.worker_root / 'staging' / task['id']  # 只操作本验证自有失败目录。
            if episode == 15:
                (staging / 'media.download.ytdl').write_text('invalid json', encoding='utf-8')
            if episode == 16:
                (staging / 'media.download.ytdl').unlink()
            if episode == 20:
                (self.fixture_dir / ('manifest-change-' + video_id)).write_text('changed', encoding='utf-8')
            if episode == 11:
                # 账本必须来自正式worker持久状态；不在fixture中伪造续传摘要。
                saved: dict[str, Any] = json.loads((self.worker_root / 'private-state' / (task['id'] + '.json')).read_text(encoding='utf-8'))
                self.client.check(bool(saved.get('uavResumeHash')), '失败前正式worker持久化原清单摘要')
                self.stop_worker()
                self.start_worker()
            self.retry(task)
            settled: dict[str, Any] = self.settled(task)
            calls: list[dict[str, Any]] = self.calls(video_id)
            expected: list[bool] = [False, True, False] if episode in (12, 13, 14) else [False, False] if episode in (15, 16, 20) else [False, True]
            self.client.check([call['resume'] for call in calls] == expected, f'第{episode}集严格执行预期续传/完整重下序列 {expected}')
            if episode in (14, 18, 24):
                self.client.check(settled['state'] == 'failed' and not settled['itemIds'] and not (self.worker_root / 'complete' / task['id']).exists(), f'第{episode}集最终失败不发布、不入库')
            else:
                self.verify_video(settled)
            if episode == 18:
                worker_record: dict[str, Any] = json.loads((self.worker_root / 'private-state' / (task['id'] + '.json')).read_text(encoding='utf-8'))
                worker_message: str = worker_record['operation']['message']
                self.client.check('存储' in worker_message or '写入' in worker_message, '真实工具ENOSPC分类保留在执行端的安全错误信息')
                self.client.check('存储' in settled['message'] or '写入' in settled['message'], '应用任务详情保留ENOSPC错误分类，不显示通用错误')
            if episode == 24:
                worker_record = json.loads((self.worker_root / 'private-state' / (task['id'] + '.json')).read_text(encoding='utf-8'))
                policy_staging: Path = self.worker_root / 'staging' / task['id']  # 策略拒绝后检查原续传材料仍在。
                self.client.check('网络访问策略' in worker_record['operation']['message'] and '网络访问策略' in settled['message'], '媒体代理私网策略拒绝以明确错误到达执行端和任务详情')
                self.client.check((policy_staging / 'media.download.part').is_file() and (policy_staging / 'media.download.ytdl').is_file() and len(calls) == 2 and calls[-1]['resume'], '代理策略拒绝不清理原分片、不启动完整重下')
            results[str(episode)] = {'calls': calls, 'state': settled['state'], 'importState': settled['importState']}

        task, video_id = self.failed(source, 19)
        unexpected: Path = self.worker_root / 'staging' / task['id'] / 'unowned.txt'  # 拒绝删除非预期产物。
        unexpected.write_text('preserve', encoding='utf-8')
        status, _, _ = self.client.request('/api/collection/tasks/' + task['id'] + '/actions', 'POST', {'action': 'retry', 'revision': task['revision']})
        rejected: dict[str, Any] = self.wait_collection(task['id'], lambda value: value['revision'] > task['revision'] and value['state'] == 'failed') if status in (200, 202) else task
        self.client.check(status in (200, 202) and rejected['revision'] > task['revision'] and len(self.calls(video_id)) == 1 and unexpected.read_text(encoding='utf-8') == 'preserve', '执行端拒绝异常暂存重试并保留原文件，不清理或完整重下')
        results['unexpected'] = {'status': status, 'calls': 1, 'preserved': True}

        task, video_id = self.failed(source, 17)
        self.retry(task)
        deadline: float = time.monotonic() + 20
        while len(self.calls(video_id)) < 2 and time.monotonic() < deadline:
            time.sleep(.1)
        self.client.check(len(self.calls(video_id)) == 2 and self.calls(video_id)[1]['resume'], '取消前续传进程已经实际启动')
        current: dict[str, Any] = self.client.json('/api/collection/tasks/' + task['id'])['task']
        self.client.json('/api/collection/tasks/' + task['id'] + '/actions', 'POST', {'action': 'cancel', 'revision': current['revision']})
        canceled: dict[str, Any] = self.wait_collection(task['id'], lambda value: value['state'] == 'canceled', timeout=30)
        time.sleep(.5)
        self.client.check(len(self.calls(video_id)) == 2 and not canceled['itemIds'] and not (self.worker_root / 'complete' / task['id']).exists(), '取消立即结束原续传且没有发起完整重下')
        results['cancel'] = {'calls': self.calls(video_id), 'state': canceled['state']}

        legacy, _ = self.create(source, '3021', 'jable')
        legacy = self.wait_collection(legacy['id'], lambda value: value['state'] == 'failed')
        self.retry(legacy)
        imported: dict[str, Any] = self.settled(legacy)
        self.client.check([call['resume'] for call in self.calls('3021')] == [False, False], '非黄果来源仍清理原暂存并从头获取')
        self.verify_video(imported)
        results['legacy'] = {'calls': self.calls('3021'), 'state': imported['state']}
        return results

    def run_delete_recreate(self) -> dict[str, Any]:
        """删除失败黄果任务并用新请求重新预览、下载同一视频。"""
        source: dict[str, Any] = self.initialize()
        video_id: str = 'huangguo-42-ep-23'  # 此 ID 仅供本次隔离协议样例使用。
        old_task, _ = self.failed(source, 23)
        old_detail: dict[str, Any] = self.client.json('/api/collection/tasks/' + old_task['id'])['task']
        staging: Path = self.worker_root / 'staging' / old_task['id']  # 唯一允许核验的旧任务暂存目录。
        private_state: Path = self.worker_root / 'private-state' / (old_task['id'] + '.json')  # worker 私有操作快照。
        self.client.check(old_detail['state'] == 'failed' and old_detail.get('canDelete') is True, '失败且未发布的黄果任务开放删除资格')
        self.client.check((staging / 'media.download.part').is_file() and (staging / 'media.download.ytdl').is_file() and private_state.is_file(), '旧失败任务保留专属分片账本与执行端记录')

        duplicate_preview: dict[str, Any] = self.preview(source, video_id, 'huangguo')
        duplicate_body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': duplicate_preview['id'], 'contentType': 'video', 'createLibrary': True, 'libraryId': 0}
        duplicate_status, _, duplicate_response = self.client.request('/api/collection/tasks', 'POST', duplicate_body)
        duplicate: dict[str, Any] = json.loads(duplicate_response)
        self.client.check(duplicate_status == 409 and duplicate.get('existingTaskId') == old_task['id'], '删除前失败任务仍以资源指纹拦截新请求')

        delete_status, _, delete_response = self.client.request('/api/collection/tasks/' + old_task['id'], 'DELETE', {'revision': old_detail['revision']})
        self.client.check(delete_status == 200 and json.loads(delete_response) == {'ok': True}, '正式删除API完成worker-backed失败任务清理')
        self.client.check(self.client.request('/api/collection/tasks/' + old_task['id'])[0] == 404, '删除后旧任务记录不可再读取')
        self.client.check(not staging.exists() and not private_state.exists() and not (self.worker_root / 'complete' / old_task['id']).exists(), '删除清除旧隔离暂存和worker私有记录且不产生或触碰成品目录')

        new_preview: dict[str, Any] = self.preview(source, video_id, 'huangguo')  # 删除后重新解析同一规范视频身份。
        new_body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': new_preview['id'], 'contentType': 'video', 'createLibrary': True, 'libraryId': 0}
        new_task: dict[str, Any] = self.client.json('/api/collection/tasks', 'POST', new_body)['task']
        self.client.check(new_task['id'] != old_task['id'] and new_body['requestId'] != duplicate_body['requestId'], '新任务使用新任务编号和新requestId')
        settled: dict[str, Any] = self.settled(new_task)
        calls: list[dict[str, Any]] = self.calls(video_id)
        self.client.check([call['resume'] for call in calls] == [False, False] and calls[1]['partialBytes'] == 0 and not calls[1]['ledger'], '同资源新任务从空暂存重新开始，不复用已删除任务分片')
        self.verify_video(settled)
        self.client.check(self.client.request('/api/collection/tasks/' + old_task['id'])[0] == 404, '新任务完成后旧失败记录仍保持删除')
        return {'oldTaskId': old_task['id'], 'newTaskId': settled['id'], 'newRequestId': new_body['requestId'], 'calls': calls, 'state': settled['state'], 'importState': settled['importState']}


class FragmentHandler(http.server.BaseHTTPRequestHandler):
    """为固定官方下载器提供有限三片媒体和可关闭的第二片故障。"""

    def do_GET(self) -> None:
        """记录片号，故障时不给出第二片，其他只发送本次真实TS样例。"""
        number: str = self.path.removeprefix('/segment-').removesuffix('.ts')
        if number not in ('1', '2', '3'):
            self.send_error(404)
            return
        self.server.requests_seen.append(int(number))
        if number == '2' and self.server.fail_second:
            self.send_error(503)
            return
        body: bytes = self.server.segment
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """关闭原始HTTP日志，只记录无网址的片号证据。"""
        return


def official_resume(downloader: Path, root: Path, media_root: Path) -> dict[str, Any]:
    """真实锁定yt-dlp首次中断后只请求未完成片段并验证完整输出字节。"""
    assert file_identity(downloader)['sha256'] == EXE_SHA256, '必须使用项目固定官方yt-dlp材料'
    directory: Path = root / 'official-resume'  # 官方下载器独占失败与续传产物。
    directory.mkdir()
    segment: bytes = (media_root / 'fixture.ts').read_bytes()
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FragmentHandler)
    server.segment = segment
    server.requests_seen = []
    server.fail_second = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base: str = f'http://127.0.0.1:{server.server_port}'
    playlist: str = '#EXTM3U\n#EXT-X-TARGETDURATION:2\n' + ''.join(f'#EXTINF:2,\n{base}/segment-{number}.ts\n' for number in (1, 2, 3)) + '#EXT-X-ENDLIST\n'
    info: dict[str, Any] = {'id': 'fixture', 'title': 'media', 'url': base + '/unused.m3u8', 'ext': 'mp4', 'protocol': 'm3u8_native', 'extractor_key': 'UAV', 'is_live': False, 'hls_media_playlist_data': playlist}
    environment: dict[str, str] = {key: value for key, value in os.environ.items() if 'proxy' not in key.lower()}
    command: list[str] = [str(downloader), '--ignore-config', '--no-plugin-dirs', '--no-js-runtimes', '--no-remote-components', '--no-cache-dir', '--no-warnings', '--no-progress', '--no-playlist', '--retries', '0', '--fragment-retries', '0', '--abort-on-unavailable-fragments', '--downloader', 'native', '--concurrent-fragments', '1', '--load-info-json', '-', '--output', 'media.download', '--fixup', 'never', '--ffmpeg-location', str(directory / '.no-network-ffmpeg'), '--no-overwrites']
    try:
        first = subprocess.run([*command, '--no-continue'], input=json.dumps(info).encode(), capture_output=True, cwd=directory, env=environment, timeout=45)
        assert first.returncode != 0 and server.requests_seen == [1, 2], '第一次必须在第二片失败且没有请求第三片'
        first_requests: list[int] = list(server.requests_seen)
        partial: bytes = (directory / 'media.download.part').read_bytes()
        ledger: dict[str, Any] = json.loads((directory / 'media.download.ytdl').read_text(encoding='utf-8'))
        assert partial == segment and ledger['downloader']['current_fragment']['index'] == 1
        server.fail_second = False
        server.requests_seen.clear()
        second = subprocess.run([*command, '--continue'], input=json.dumps(info).encode(), capture_output=True, cwd=directory, env=environment, timeout=45)
        assert second.returncode == 0 and server.requests_seen == [2, 3], '原账本续传不得重新请求第一片'
        output: bytes = (directory / 'media.download').read_bytes()
        assert output == segment * 3 and not (directory / 'media.download.part').exists() and not (directory / 'media.download.ytdl').exists()
        return {'firstRequests': first_requests, 'retryRequests': server.requests_seen, 'completedFragment': ledger['downloader']['current_fragment']['index'], 'partialBytes': len(partial), 'outputBytes': len(output), 'outputSha256': hashlib.sha256(output).hexdigest(), 'officialPinnedExecutable': True}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def main() -> int:
    """运行两类独立证据并持久化结果，始终停止本次自有服务。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='当前构建的主应用')
    parser.add_argument('--worker-binary', type=Path, required=True, help='当前构建的获取worker')
    parser.add_argument('--ffmpeg', type=Path, required=True, help='实际视频封装解码工具')
    parser.add_argument('--ytdlp-official', type=Path, required=True, help='固定官方Windows下载器EXE')
    parser.add_argument('--official-only', action='store_true', help='仅运行真实下载器本地HLS，不启动应用协议样例')
    parser.add_argument('--delete-recreate-only', action='store_true', help='仅运行worker-backed失败任务删除和同资源重新提交闭环')
    parser.add_argument('--root', help='尚不存在的.runtime/verify子目录')
    parser.set_defaults(rclone=None, ytdlp=None, web_url='')
    args = parser.parse_args()
    for name in ('binary', 'worker_binary', 'ffmpeg', 'ytdlp_official'):
        setattr(args, name, getattr(args, name).resolve(strict=True))
    root: Path = new_run_root(args.root, 'uav-resume')
    environment: dict[str, str] = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    service: Path = root / 'service'
    service.mkdir()
    harness: ResumeHarness | None = None
    result: dict[str, Any] = {'passed': False, 'scope': '官方固定yt-dlp本机HLS + 正式app/worker/FFmpeg受控协议样例；不证明公网或Instabox运行', 'artifacts': {name: file_identity(getattr(args, name)) for name in ('binary', 'worker_binary', 'ytdlp_official')}, 'script': file_identity(Path(__file__))}
    try:
        harness = ResumeHarness(args, service)
        if args.delete_recreate_only:
            result['deleteRecreate'] = harness.run_delete_recreate()
            result['assertions'] = harness.client.passed
        else:
            result['official'] = official_resume(args.ytdlp_official, root, harness.fixture_dir)
            print('固定官方yt-dlp：失败后跳过已完成第1片，只获取第2、3片', flush=True)
        if not args.official_only and not args.delete_recreate_only:
            result['protocol'] = harness.run_resume()
            result['assertions'] = harness.client.passed
        result['passed'] = True
        return 0
    except Exception:
        result['failure'] = traceback.format_exc()
        print(result['failure'], file=sys.stderr)
        return 1
    finally:
        if harness is not None:
            harness.close()
        write_json(root / 'summary.json', result)
        print('验证结果：' + str(root / 'summary.json'), flush=True)


if __name__ == '__main__':
    run_cli(main)
