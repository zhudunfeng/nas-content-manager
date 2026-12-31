"""以固定真实下载器和生产 Go 中继复现并发末尾分片断流；不访问真实站点。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
from typing import Any

from project_env import ROOT, run_cli
from verify_baseline import clean_environment, file_identity, new_run_root, run_command, source_identity, write_json


GO_TEST: str = r'''package collectionworker

import (
    "bytes"
    "context"
    "crypto/x509"
    "encoding/json"
    "fmt"
    "io"
    "log"
    "log/slog"
    "net/http"
    "net/http/httptest"
    "net/url"
    "os"
    "path/filepath"
    "strconv"
    "strings"
    "sync"
    "testing"
    "time"

    contract "nas-content-manager/internal/collectioncontract"
)

// fragmentRelayFixture 只向真实中继提供本轮生成的有限媒体和可控断流。
type fragmentRelayFixture struct {
    mu sync.Mutex // 保护并发请求观测值。
    media [][]byte // 真实连续时间轴的TS内容。
    mode string // 正确续传、忽略范围或永久失败。
    calls []int // 各片实际请求次数。
    ranges []int // 各片开放范围请求次数。
    successful []int // 各片完整成功响应次数。
    active int // 当前真实重叠请求数。
    peak int // 最大真实重叠请求数。
    interrupted int // 实际发送部分正文后断开的次数。
    resumeRequests int // 下载器真正向中继提交的开放范围请求数。
    waiting chan struct{} // 取消夹具进入响应阶段的通知。
}

// serve 故意中断最后两片的第一次响应，后续按请求起点续传或完整重发。
func (f *fragmentRelayFixture) serve(w http.ResponseWriter, r *http.Request) {
    var index int
    if _, err := fmt.Sscanf(r.URL.Path, "/seg-%02d.ts", &index); err != nil || index < 0 || index >= len(f.media) {
        http.Error(w, "fixture missing", 404)
        return
    }
    f.mu.Lock()
    f.active++
    f.peak = max(f.peak, f.active)
    f.calls[index]++
    count := f.calls[index]
    rawRange := r.Header.Get("Range")
    if strings.HasSuffix(rawRange, "-") { f.ranges[index]++ }
    f.mu.Unlock()
    defer func() { f.mu.Lock(); f.active--; f.mu.Unlock() }()
    body := f.media[index]
    if strings.HasPrefix(f.mode,"stall31") && index == 31 {
        w.Header().Set("Content-Length", strconv.Itoa(len(body)))
        w.WriteHeader(http.StatusOK)
        flusher := w.(http.Flusher)
        for offset := 0; offset < len(body); offset += 1024 {
            end := min(offset+1024,len(body))
            if _, writeErr := w.Write(body[offset:end]); writeErr != nil { return }
            flusher.Flush()
            select { case <-r.Context().Done(): return; case <-time.After(500*time.Millisecond): }
        }
        return
    }
    if f.mode == "cancel" && index >= 10 {
        select { case f.waiting <- struct{}{}: default: }
        <-r.Context().Done()
        return
    }
    // 保持短暂真实重叠，证明测试实际经过多条下载线程。
    select { case <-r.Context().Done(): return; case <-time.After(35*time.Millisecond): }
    if f.mode == "permanent" && index >= 10 {
        http.Error(w, "fixture unavailable", 503)
        return
    }
    if (f.mode == "resume" || f.mode == "ignore") && index >= 10 && count == 1 {
        f.mu.Lock(); f.interrupted++; f.mu.Unlock()
        w.Header().Set("Content-Length", strconv.Itoa(len(body)))
        w.WriteHeader(200)
        _, _ = w.Write(body[:len(body)/2])
        w.(http.Flusher).Flush()
        panic(http.ErrAbortHandler)
    }
    if rawRange != "" && f.mode != "ignore" {
        if !strings.HasPrefix(rawRange, "bytes=") || !strings.HasSuffix(rawRange, "-") {
            http.Error(w, "fixture range rejected", 416)
            return
        }
        start, err := strconv.Atoi(strings.TrimSuffix(strings.TrimPrefix(rawRange, "bytes="), "-"))
        if err != nil || start < 0 || start >= len(body) { http.Error(w, "fixture range rejected", 416); return }
        w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, len(body)-1, len(body)))
        w.Header().Set("Content-Length", strconv.Itoa(len(body)-start))
        w.WriteHeader(206)
        if _, writeErr := w.Write(body[start:]); writeErr == nil { f.mu.Lock(); f.successful[index]++; f.mu.Unlock() }
        return
    }
    w.Header().Set("Content-Length", strconv.Itoa(len(body)))
    w.WriteHeader(200)
    if _, writeErr := w.Write(body); writeErr == nil { f.mu.Lock(); f.successful[index]++; f.mu.Unlock() }
}

// newFragmentRelay 建立仅信任本轮测试证书的生产代理，保留真实私网准入检查。
func newFragmentRelay(t *testing.T, ctx context.Context, handler http.HandlerFunc) (*publicProxy, *httptest.Server) {
    t.Helper()
    server := httptest.NewUnstartedServer(handler)
    server.Config.ErrorLog = log.New(io.Discard, "", 0)
    server.StartTLS()
    t.Cleanup(server.Close)
    proxy, err := newNetworkProxy(ctx, true)
    if err != nil { t.Fatal("隔离代理无法建立") }
    // 只把本轮夹具证书加入新建测试代理，不修改生产TLS或机器证书。
    roots := x509.NewCertPool()
    roots.AddCert(server.Certificate())
    transport := proxy.runtime.Load().transport
    transport.TLSClientConfig = server.Client().Transport.(*http.Transport).TLSClientConfig.Clone()
    transport.TLSClientConfig.RootCAs = roots
    t.Cleanup(proxy.Close)
    return proxy, server
}

// fragmentRelayResult 原子保存固定数值和摘要，绝不输出代理认证或虚拟地址。
func fragmentRelayResult(t *testing.T, name string, values map[string]any) {
    t.Helper()
    data, err := json.MarshalIndent(values, "", "  ")
    if err != nil || os.WriteFile(filepath.Join(os.Getenv("UAV_FRAGMENT_ROOT"), name+".json"), data, 0600) != nil {
        t.Fatal("隔离分片证据无法保存")
    }
}

// TestUAVFragmentRelay 使用真实固定下载器覆盖续传、失败、取消和31/62停滞。
func TestUAVFragmentRelay(t *testing.T) {
    stalledAttempts := map[string]int{}
    for _, mode := range []string{"resume", "ignore", "permanent", "cancel", "complete62", "stall31", "stall31-expanded"} {
        t.Run(mode, func(t *testing.T) {
            root := os.Getenv("UAV_FRAGMENT_ROOT")
            dir := filepath.Join(root, mode)
            if err := os.Mkdir(dir, 0700); err != nil { t.Fatal("独占测试目录无法建立") }
            ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
            defer cancel()
            fragmentCount := 12
            if strings.HasPrefix(mode,"stall31") || mode == "complete62" { fragmentCount = 62 }
            fixture := &fragmentRelayFixture{mode: mode, calls: make([]int, fragmentCount), ranges: make([]int, fragmentCount), successful: make([]int, fragmentCount), waiting: make(chan struct{}, 2)}
            var expected []byte
            for index := 0; index < fragmentCount; index++ {
                body, err := os.ReadFile(filepath.Join(root,"media",fmt.Sprintf("seg-%02d.ts", index)))
                if err != nil || len(body) < 8192 { t.Fatal("真实连续TS夹具不足以模拟部分字节传输") }
                fixture.media = append(fixture.media, body)
                expected = append(expected, body...)
            }
            limits := contract.DefaultDownloadLimits()
            limits["uavFragmentConcurrent"] = 6
            limits["uavSocketSeconds"] = 2
            limits["uavRetries"] = 2
            limits["uavFragmentRetries"] = 2
            ctx = context.WithValue(ctx, downloadContextKey{}, limits)
            proxy, upstream := newFragmentRelay(t, ctx, fixture.serve)
            proxy.server.Handler = http.HandlerFunc(func(w http.ResponseWriter,r *http.Request) {
                if strings.HasSuffix(r.Header.Get("Range"),"-") { fixture.mu.Lock(); fixture.resumeRequests++; fixture.mu.Unlock() }
                proxy.ServeHTTP(w,r)
            })
            manifest := "#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXT-X-MEDIA-SEQUENCE:0\n"
            for index := range fixture.media { manifest += fmt.Sprintf("#EXTINF:1,\n%s/seg-%02d.ts\n",upstream.URL,index) }
            manifest += "#EXT-X-ENDLIST\n"
            media, release, err := proxy.registerUAVMedia(ctx, uavMedia{Site:"huangguo", VideoID:"huangguo-42-ep-1", MediaURL:upstream.URL+"/main.m3u8", Manifest:manifest}, 64<<20)
            if err != nil { t.Fatal("真实媒体中继登记失败") }
            defer release()
            service := &Service{ctx:ctx, proxy:proxy, privateProxy:proxy, ytdlp:os.Getenv("UAV_FRAGMENT_YTDLP"), ffmpeg:os.Getenv("UAV_FRAGMENT_FFMPEG"), config:Config{DataDir:dir}, logger:slog.New(slog.NewTextHandler(io.Discard,nil))}
            if mode == "complete62" {
                hlsRetry, directRetry, disabledRetry := "", "", ""
                hlsArguments := service.uavDownloadArguments(ctx, true)
                for index, value := range hlsArguments {
                    if value == "--retries" && index+1 < len(hlsArguments) { hlsRetry = hlsArguments[index+1] }
                }
                directArguments := service.uavDownloadArguments(ctx, false)
                for index, value := range directArguments {
                    if value == "--retries" && index+1 < len(directArguments) { directRetry = directArguments[index+1] }
                }
                disabledLimits := contract.DefaultDownloadLimits()
                disabledLimits["uavRetries"] = 0
                disabledContext := context.WithValue(ctx, downloadContextKey{}, disabledLimits)
                disabledArguments := service.uavDownloadArguments(disabledContext, true)
                for index, value := range disabledArguments {
                    if value == "--retries" && index+1 < len(disabledArguments) { disabledRetry = disabledArguments[index+1] }
                }
                if hlsRetry != "1" || directRetry != "2" || disabledRetry != "0" { t.Fatal("HTTP重试上限没有保留配置边界") }
            }
            version := service.version(service.ytdlp, "--version")
            if version != uavYTDLPVersion { t.Fatal("下载器版本不匹配固定生产版本") }
            data, err := json.Marshal(map[string]any{"id":media.VideoID,"title":"media","url":media.MediaURL,"ext":"mp4","protocol":"m3u8_native","hls_media_playlist_data":media.Manifest,"extractor_key":"UAV","is_live":false})
            if err != nil { t.Fatal("固定下载意图编码失败") }
            args := service.uavDownloadArguments(ctx, mode != "stall31-expanded")
            args = args[:len(args)-2]
            args = append(args,"--buffer-size","1024","--no-resize-buffer","--retry-sleep","http:0","--retry-sleep","fragment:0","--concurrent-fragments",fmt.Sprint(limits.Value("uavFragmentConcurrent")),"--load-info-json","-","--output","media.download","--fixup","never","--ffmpeg-location",filepath.Join(dir,".no-network-ffmpeg"),"--no-continue","--no-overwrites","--progress","--newline","--progress-delta","1","--progress-template",uavProgressTemplate)
            cancelDone := make(chan struct{})
            if mode == "cancel" {
                go func() { defer close(cancelDone); select { case <-fixture.waiting: cancel(); case <-ctx.Done(): } }()
            } else { close(cancelDone) }
            maxCompleted := 0
            progressOutput := &uavProgressOutput{ordinary:&limitedOutput{limit:64<<10},maxBytes:64<<20,maxFragments:fragmentCount,consume:func(progress contract.UAVProgress) { maxCompleted = max(maxCompleted,progress.CompletedFragments) }}
            started := time.Now()
            runErr := service.runToolOutput(ctx, service.ytdlp, args, dir, bytes.NewReader(data), progressOutput, true)
            if finishErr := progressOutput.finish(); runErr == nil { runErr = finishErr }
            <-cancelDone
            elapsed := time.Since(started)
            actual, readErr := os.ReadFile(filepath.Join(dir,"media.download"))
            fixture.mu.Lock()
            calls, ranges, successful, peak, interruptions, resumeRequests := fixture.calls, fixture.ranges, fixture.successful, fixture.peak, fixture.interrupted, fixture.resumeRequests
            fixture.mu.Unlock()
            equal := runErr == nil && readErr == nil && bytes.Equal(actual,expected)
            requestTimedOut := media.requestTimedOut != nil && media.requestTimedOut.Load()
            result := map[string]any{"mode":mode,"fragmentCount":fragmentCount,"uavFragmentConcurrent":limits.Value("uavFragmentConcurrent"),"uavSocketSeconds":limits.Value("uavSocketSeconds"),"downloadSucceeded":runErr==nil,"completeExactBytes":equal,"requestTimedOut":requestTimedOut,"outputBytes":len(actual),"expectedBytes":len(expected),"calls":calls,"openRanges":ranges,"downstreamOpenRanges":resumeRequests,"peakConcurrent":peak,"interrupted":interruptions,"completedFragments":maxCompleted,"durationMillis":elapsed.Milliseconds(),"canceled":ctx.Err()==context.Canceled,"realPinnedYtdlp":true,"downloaderVersion":version,"downloaderKind":"installed-fixed-library-launcher","realProductionRelay":true,"fullDecode":false}
            defer fragmentRelayResult(t,mode,result)
            if peak < 2 { t.Fatal("未观察到真实并发下载") }
            if mode == "permanent" || mode == "cancel" {
                if runErr == nil || readErr == nil || elapsed > 15*time.Second { t.Fatal("失败或取消没有有界退出并阻止完整产物") }
                if mode == "cancel" && ctx.Err() != context.Canceled { t.Fatal("取消未进入实际下载阶段") }
                return
            }
            if strings.HasPrefix(mode,"stall31") {
                firstThirtyOneSucceeded := true
                for index := 0; index < 31; index++ { firstThirtyOneSucceeded = firstThirtyOneSucceeded && successful[index] == 1 }
                stalledAttempts[mode] = calls[31]
                if runErr == nil || !firstThirtyOneSucceeded || calls[31] < 2 || !requestTimedOut || elapsed > 15*time.Second {
                    t.Fatalf("31/62停滞未由单资源总时限有界结束：前31片完整=%t，目标片请求=%d，时限触发=%t，用时=%s",firstThirtyOneSucceeded,calls[31],requestTimedOut,elapsed)
                }
                return
            }
            if !equal { t.Fatalf("末尾分片未完成，开放范围请求=%v，实际请求=%v",ranges,calls) }
            if (mode == "resume" || mode == "ignore") && (interruptions != 2 || ranges[10] == 0 || ranges[11] == 0) { t.Fatal("末尾两片断流没有经过真实开放式范围恢复") }
            // 完全相同字节仍须经真实离线封装和完整视频解码。
            _, err = service.runTool(ctx, service.ffmpeg, []string{"-nostdin","-hide_banner","-loglevel","error","-xerror","-err_detect","explode","-protocol_whitelist","file,pipe,crypto,data","-i",filepath.Join(dir,"media.download"),"-map","0:v:0","-c","copy","-movflags","+faststart","-f","mp4","-n",filepath.Join(dir,"media.mp4")},dir,nil,4096,false)
            if err != nil { t.Fatal("完整拼接视频离线封装失败") }
            decoded, err := service.runTool(ctx,service.ffmpeg,[]string{"-nostdin","-hide_banner","-loglevel","error","-nostats","-progress","pipe:1","-stats_period","86400","-xerror","-err_detect","explode","-protocol_whitelist","file,pipe,crypto,data","-i",filepath.Join(dir,"media.mp4"),"-map","0:v:0","-f","null","-"},dir,nil,4096,false)
            if err != nil || !uavDecodedFrames(decoded) || !uavDecodedDuration(decoded,float64(fragmentCount)) { t.Fatal("完整视频未通过真实解码和清单时长门禁") }
            result["fullDecode"] = true
        })
    }
    if stalledAttempts["stall31"] >= stalledAttempts["stall31-expanded"] {
        t.Fatalf("HLS HTTP重试上限未缩短31/62停滞：上限=%d，普通配置=%d",stalledAttempts["stall31"],stalledAttempts["stall31-expanded"])
    }
}

// fragmentRangeCase 声明可独立核对的响应状态和字节完整性事实。
type fragmentRangeCase struct {
    name string // 固定测试名称。
    request string // 仅本地夹具的单一范围请求。
    status int // 上游返回的HTTP状态。
    contentRange string // 上游明确返回的完整范围元数据。
    body int // 上游实际写入的正文长度。
    length bool // 是否明确声明正文长度。
    key bool // 是否登记为必须完整读取的AES密钥。
    want bool // 是否允许完整接收该响应。
}

// TestUAVFragmentRangeBoundaries 覆盖开放范围恢复及闭区间完整性边界。
func TestUAVFragmentRangeBoundaries(t *testing.T) {
    checks := 0
    cases := []fragmentRangeCase{
        {"closed-ok","bytes=10-19",206,"bytes 10-19/64",10,true,false,true},
        {"closed-ignore","bytes=10-19",200,"",64,true,false,false},
        {"closed-wrong-start","bytes=10-19",206,"bytes 11-20/64",10,true,false,false},
        {"closed-short","bytes=10-19",206,"bytes 10-19/64",9,false,false,false},
        {"closed-overlong","bytes=10-19",206,"bytes 10-19/64",11,false,false,false},
        {"open-ok","bytes=10-",206,"bytes 10-63/64",54,true,false,true},
        {"open-ignore","bytes=10-",200,"",64,true,false,true},
        {"open-wrong-start","bytes=10-",206,"bytes 11-63/64",53,true,false,false},
        {"open-missing-tail","bytes=10-",206,"bytes 10-62/64",53,true,false,false},
        {"open-over-budget","bytes=10-",206,"bytes 10-64/65",55,true,false,false},
        {"open-short","bytes=10-",206,"bytes 10-63/64",53,false,false,false},
        {"open-overlong","bytes=10-",206,"bytes 10-63/64",55,false,false,false},
        {"open-overflow","bytes=9223372036854775808-",206,"bytes 10-63/64",54,true,false,false},
        {"open-start-budget","bytes=64-",206,"bytes 64-64/65",1,true,false,false},
        {"open-total-overflow","bytes=10-",206,"bytes 10-63/9223372036854775808",54,true,false,false},
        {"open-key","bytes=10-",206,"bytes 10-15/16",6,true,true,false},
        {"suffix","bytes=-10",206,"bytes 54-63/64",10,true,false,false},
        {"multiple","bytes=0-1,4-5",206,"bytes 0-1/64",2,true,false,false},
    }
    for _, test := range cases {
        t.Run(test.name,func(t *testing.T) {
            ctx, cancel := context.WithTimeout(context.Background(),5*time.Second)
            defer cancel()
            proxy, upstream := newFragmentRelay(t,ctx,func(w http.ResponseWriter,r *http.Request) {
                if test.contentRange != "" { w.Header().Set("Content-Range",test.contentRange) }
                if test.length { w.Header().Set("Content-Length",strconv.Itoa(test.body)) }
                w.WriteHeader(test.status)
                if !test.length { w.(http.Flusher).Flush() }
                _, _ = w.Write(bytes.Repeat([]byte{0x47},test.body))
            })
            manifest := "#EXTM3U\n"
            if test.key { manifest += "#EXT-X-KEY:METHOD=AES-128,URI=\""+upstream.URL+"/segment.ts\"\n" }
            manifest += "#EXTINF:1,\n"+upstream.URL+"/segment.ts\n#EXT-X-ENDLIST\n"
            media, release, err := proxy.registerUAVMedia(ctx,uavMedia{Site:"huangguo",MediaURL:upstream.URL+"/main.m3u8",Manifest:manifest},64)
            if err != nil { t.Fatal("边界夹具登记失败") }; defer release()
            resource := ""
            for _, line := range strings.Split(media.Manifest,"\n") { if line!="" && !strings.HasPrefix(line,"#") { resource=line; break } }
            proxyURL, _ := url.Parse(proxy.url)
            transport := &http.Transport{Proxy:http.ProxyURL(proxyURL)}
            defer transport.CloseIdleConnections()
            client := &http.Client{Transport:transport,Timeout:3*time.Second}
            request, _ := http.NewRequestWithContext(ctx,"GET",resource,nil)
            request.Header.Set("Range",test.request)
            response, err := client.Do(request)
            ok := false
            if err == nil {
                body, readErr := io.ReadAll(response.Body); response.Body.Close()
                ok = readErr == nil && response.StatusCode == test.status && len(body) == test.body
            }
            if ok != test.want { t.Fatalf("分片范围边界结果不符：完整接收=%t",ok) }
            checks++
        })
    }
    fragmentRelayResult(t,"boundaries",map[string]any{"checks":checks,"expectedChecks":len(cases)})
}
'''


def main() -> int:
    """在新运行根生成真实媒体并通过临时 Go 覆盖源执行生产中继回归。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ytdlp', type=Path, required=True, help='固定 2026.10.26 下载器可执行文件')
    parser.add_argument('--ffmpeg', type=Path, required=True, help='实际离线封装和解码工具')
    parser.add_argument('--root', help='尚不存在的 .runtime/verify 子目录')
    parser.add_argument('--case', choices=('all', 'concurrent', 'boundaries'), default='all', help='选择真实并发下载或协议边界')
    args: argparse.Namespace = parser.parse_args()
    ytdlp: Path = args.ytdlp.resolve(strict=True)
    ffmpeg: Path = args.ffmpeg.resolve(strict=True)
    root: Path = new_run_root(args.root, 'uav-fragments')
    media: Path = root / 'media'
    media.mkdir()
    environment: dict[str, str] = clean_environment()
    environment.update({'UAV_FRAGMENT_ROOT': str(root), 'UAV_FRAGMENT_YTDLP': str(ytdlp), 'UAV_FRAGMENT_FFMPEG': str(ffmpeg)})
    result: dict[str, Any] = {'passed': False, 'source': source_identity(), 'scope': '固定真实 yt-dlp、生产 Go 代理、真实 FFmpeg；本地 TLS 故障夹具，不代表真实站点或 OCI 验收', 'case': args.case, 'artifacts': {'ytdlp': file_identity(ytdlp), 'ffmpeg': file_identity(ffmpeg)}, 'commands': [], 'cases': {}}
    virtual: Path = ROOT / 'internal/collectionworker/uav_fragments_verify_test.go'
    source: Path = root / 'uav_fragments_verify_test.go'
    overlay: Path = root / 'overlay.json'
    if virtual.exists():
        raise ValueError('验证专用 Go 文件已存在，拒绝覆盖')
    try:
        command: list[str] = [str(ffmpeg), '-nostdin', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=25', '-t', '62', '-c:v', 'libx264', '-threads', '1', '-pix_fmt', 'yuv420p', '-crf', '18', '-g', '25', '-sc_threshold', '0', '-hls_time', '1', '-hls_list_size', '0', '-hls_segment_filename', str(media / 'seg-%02d.ts'), str(media / 'fixture.m3u8')]
        record, _, _ = run_command(command, root, 'generate-media', 40, environment)
        result['commands'].append(record)
        if record.get('exitCode') != 0 or record.get('cleanupError') or len(list(media.glob('seg-*.ts'))) != 62:
            raise RuntimeError('真实媒体夹具生成失败')
        source.write_text(GO_TEST, encoding='utf-8')
        write_json(overlay, {'Replace': {str(virtual): str(source)}})
        selected: str = '^TestUAVFragment' if args.case == 'all' else '^TestUAVFragmentRelay$' if args.case == 'concurrent' else '^TestUAVFragmentRangeBoundaries$'
        go: str | None = shutil.which('go')
        if go is None:
            bundled_go: Path = ROOT / '.tools/go/bin' / ('go.exe' if os.name == 'nt' else 'go')
            if bundled_go.is_file() and not bundled_go.is_symlink():
                go = str(bundled_go)
        if go is None:
            raise RuntimeError('未找到 Go 工具')
        record, _, lines = run_command([go, 'test', '-overlay', str(overlay), '-count=1', '-timeout=170s', '-v', './internal/collectionworker', '-run', selected], root, 'go-relay', 190, environment)
        result['commands'].append(record)
        for name in ('resume', 'ignore', 'permanent', 'cancel', 'complete62', 'stall31', 'stall31-expanded', 'boundaries'):
            candidate: Path = root / (name + '.json')
            if candidate.is_file():
                result['cases'][name] = json.loads(candidate.read_text(encoding='utf-8'))
        required: set[str] = {'resume', 'ignore', 'permanent', 'cancel', 'complete62', 'stall31', 'stall31-expanded', 'boundaries'} if args.case == 'all' else {'boundaries'} if args.case == 'boundaries' else {'resume', 'ignore', 'permanent', 'cancel', 'complete62', 'stall31', 'stall31-expanded'}
        result['passed'] = record.get('exitCode') == 0 and not record.get('cleanupError') and not record.get('timedOut') and required.issubset(result['cases'])
        print(json.dumps({'passed': result['passed'], 'root': root.relative_to(ROOT).as_posix(), 'cases': list(result['cases'])}, ensure_ascii=False))
        if not result['passed']:
            for line in lines[-12:]:
                print(line)
        return 0 if result['passed'] else 1
    finally:
        # 临时测试类只以 overlay 存在；执行后移除源文件，保留结果和安全日志。
        source.unlink(missing_ok=True)
        overlay.unlink(missing_ok=True)
        result['temporaryTestRemoved'] = not source.exists() and not virtual.exists()
        write_json(root / 'result.json', result)


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
