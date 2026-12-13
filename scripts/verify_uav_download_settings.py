"""以真实应用、worker和FFmpeg验证黄果运行设置切换；解析和下载使用隔离协议样例。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time
from typing import Any, Callable
import uuid

from project_env import run_cli
from verify_baseline import clean_environment, new_run_root
import verify_uav


# 只给本次新建的受信样例加入受控等待、续传账本和数值参数记录。
FIXTURE_INSERT: str = r'''
        if strings.HasPrefix(id,"huangguo-42-ep-") {
            args := os.Args[1:]
            watched := map[string]string{}
            for index,arg := range args { for _,key := range []string{"--socket-timeout","--retries","--fragment-retries","--extractor-retries","--concurrent-fragments","--max-filesize"} { if arg==key && index+1<len(args) { watched[key]=args[index+1] } } }
            noContinue := false
            for _,arg := range args { if arg=="--no-continue" { noContinue=true } }
            _,partErr := os.Stat("media.download.part")
            recordFile,recordErr := os.OpenFile(filepath.Join(directory,"runtime-args.jsonl"),os.O_CREATE|os.O_APPEND|os.O_WRONLY,0600)
            if recordErr!=nil { os.Exit(8) }
            _=json.NewEncoder(recordFile).Encode(map[string]any{"id":id,"args":watched,"noContinue":noContinue,"retainedPart":partErr==nil,"pid":os.Getpid()})
            _=recordFile.Close()
            if _,holdErr:=os.Stat(filepath.Join(directory,"hold-"+id)); holdErr==nil {
                _=os.WriteFile("media.download.part",[]byte("controlled partial"),0600)
                if id!="huangguo-42-ep-4" { _=os.WriteFile("media.download.ytdl",[]byte(`{"downloader":{"current_fragment":{"index":1}}}`),0600) }
                for { if _,holdErr=os.Stat(filepath.Join(directory,"hold-"+id)); os.IsNotExist(holdErr) { break }; time.Sleep(20*time.Millisecond) }
            }
            if id=="huangguo-42-ep-7" {
                calls,_:=os.ReadFile(filepath.Join(directory,"calls.jsonl")); count:=0
                for _,line:=range strings.Split(string(calls),"\n") { var call map[string]string; _=json.Unmarshal([]byte(line),&call); if call["action"]=="download" && call["videoId"]==id { count++ } }
                if count==2 || count==3 { os.Exit(4) }
            }
            _=os.Remove("media.download.part"); _=os.Remove("media.download.ytdl")
        }
'''


class UAVDownloadSettingsHarness(verify_uav.UAVHarness):
    """复用隔离进程与真实视频发布，专门核对黄果安全恢复策略。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """仅修改本次样例源码，不修改生产解析器或其他验证脚本。"""
        original: str = verify_uav.FIXTURE_GO
        verify_uav.FIXTURE_GO = original.replace('        record(directory,"download",id)', '        record(directory,"download",id)\n' + FIXTURE_INSERT)
        try:
            super().__init__(args, root)
        finally:
            verify_uav.FIXTURE_GO = original

    def settings(self, changes: dict[str, int] | None = None) -> dict[str, Any]:
        """以正式管理员接口全量保存，原请求编号始终保持稳定。"""
        current: dict[str, Any] = self.client.json('/api/collection/settings')
        if changes is None:
            return current
        values: dict[str, int] = {**current['values'], **changes}
        return self.client.json('/api/collection/settings', 'PUT', {'revision': current['revision'], 'requestId': str(uuid.uuid4()), 'values': values})

    def arguments(self, video_id: str) -> list[dict[str, Any]]:
        """读取纯数值样例参数，不记录网址或认证信息。"""
        path: Path = self.fixture_dir / 'runtime-args.jsonl'
        return [entry for line in path.read_text(encoding='utf-8').splitlines() if line and (entry := json.loads(line))['id'] == video_id] if path.exists() else []

    def wait_for(self, predicate: Callable[[], bool], message: str) -> None:
        """有界等待真正下载进程启动，避免仅以排队状态推测生效。"""
        deadline: float = time.monotonic() + 30
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.05)
        raise AssertionError(message)

    def hot_case(self, source: dict[str, Any], episode: int, resume: bool, retries: int = 0) -> dict[str, Any]:
        """验证同任务安全退出、账本选择、原请求稳定和实际离线入库。"""
        video_id: str = f'huangguo-42-ep-{episode}'
        hold: Path = self.fixture_dir / ('hold-' + video_id)
        hold.write_text('isolated downloader hold', encoding='utf-8')
        task, _ = self.create(source, video_id, 'huangguo')
        self.wait_for(lambda: len(self.arguments(video_id)) == 1, '首次下载未启动')
        state_path: Path = self.worker_root / 'private-state' / (task['id'] + '.json')
        original: dict[str, Any] = json.loads(state_path.read_text(encoding='utf-8'))
        changed: dict[str, Any] = self.settings({'maxBytes': 64 << 20, 'uavSourcePercent': 60, 'uavFragmentConcurrent': 3, 'uavSocketSeconds': 27, 'uavRetries': 2, 'uavFragmentRetries': 3, 'uavExtractorRetries': 4, 'uavResume': int(resume), 'uavFullRetries': retries, 'monitorMS': 200 + episode})
        self.client.check(changed['applying'] >= 1, '黄果运行中保存返回正在安全切换的真实状态')
        self.wait_for(lambda: len(self.arguments(video_id)) >= 2, '更新设置后下载阶段未实际重新启动')
        actual: dict[str, Any] = self.arguments(video_id)[1]
        self.client.check(actual['args'] == {'--socket-timeout': '27', '--retries': '2', '--fragment-retries': '3', '--extractor-retries': '4', '--concurrent-fragments': '3', '--max-filesize': str((64 << 20) * 60 // 100)}, '重启后的原生下载器实际使用全部新数值参数')
        expected_resume: bool = episode != 4 and resume
        self.client.check(actual['retainedPart'] == expected_resume and actual['noContinue'] != expected_resume, '只有相同清单与有效账本在续传开启时复用；其他情况安全重下')
        hold.unlink()
        completed: dict[str, Any] = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        self.client.check(completed['importState'] == 'imported', '黄果热切换后的原任务通过真实FFmpeg完整解码并发布入库')
        final: dict[str, Any] = json.loads(state_path.read_text(encoding='utf-8'))
        self.client.check(final['request'] == original['request'] and final['operation']['requestHash'] == original['operation']['requestHash'] and final['attempts'] == original['attempts'] and final['runtimeResumes'] >= 1, '黄果恢复保留原内容请求摘要且不消耗手动尝试次数')
        self.client.check(final['operation']['executionBudget']['revision'] == changed['revision'] and final['operation']['executionBudget']['sourceBytes'] == (64 << 20) * 60 // 100, '黄果实际原视频预算与设置修订被持久保存')
        if retries:
            self.client.check(len(self.arguments(video_id)) == 4 and all(entry['noContinue'] for entry in self.arguments(video_id)[2:]), '续传失败后可按配置完整重下两次且每次清理旧产物')
        self.verify_video(completed)
        return completed

    def run(self) -> None:
        """独立覆盖无账本重下、有账本续传、关闭续传及两次完整回退。"""
        source: dict[str, Any] = self.initialize()
        completed: dict[str, Any] = {}
        for episode, resume, retries in ((4, True, 0), (5, True, 0), (6, False, 0), (7, True, 2)):
            completed = self.hot_case(source, episode, resume, retries)
        self.settings({'maxBytes': 1 << 20, 'uavSourcePercent': 1, 'maxFiles': 1, 'uavFragments': 1})
        self.verify_video(completed)
        self.client.check(self.settings()['applying'] == 0, '所有旧阶段退出后设置应用状态归零')


def main() -> None:
    """仅在仓库新建隔离目录，结束时释放全部本次服务。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='真实主服务构建路径')
    parser.add_argument('--worker-binary', type=Path, required=True, help='真实执行端构建路径')
    parser.add_argument('--ffmpeg', type=Path, required=True, help='真实本地封装与解码工具')
    parser.set_defaults(rclone=None, ytdlp=None, web_url='')
    args: argparse.Namespace = parser.parse_args()
    root: Path = new_run_root(None, 'uav-download-settings')
    environment: dict[str, str] = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    harness: UAVDownloadSettingsHarness = UAVDownloadSettingsHarness(args, root)
    passed: bool = False
    try:
        harness.run()
        passed = True
    finally:
        harness.close()
        result: dict[str, Any] = {'passed': passed, 'assertions': harness.client.passed, 'realApplication': True, 'realWorker': True, 'realFFmpeg': True, 'upstreamAndDownloaderFixture': True, 'realSiteDownload': False, 'cases': ['restart without ledger', 'same manifest resume', 'resume disabled', 'two full retries'], 'evidence': str(root)}
        (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
