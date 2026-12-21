# 浏览器分片下载验证

2026-12-10 完成本机实现与质量审查，任务进入 review。未自动提交、部署或归档。

## 实际结果

| 检查 | 结果与证据 |
| --- | --- |
| 后端集成 | 64项通过；[运行清单](verification/core-manifest.json)、[断言](verification/core-assertions.json) |
| 最终前端真实浏览器 | Edge 38项通过；[结果及产物身份](verification/browser-final-result.json)、[断言](verification/browser-final-assertions.json) |
| 独立传输审查 | 13个受控故障场景通过；[审查报告](research/check-report.md)，临时执行文件已删除 |
| 编译与静态检查 | Go vet/test/build、Vue严格类型与生产构建（233模块）、Python AST、相关diff空白与Trellis上下文检查通过 |
| 清理与私密记录 | [临时文件清理](verification/cleanup.json)、[连接记录审计](verification/private-connection-audit.json) |
| 最终身份复核 | [源码与产物核对](verification/final-source-check.json)：现有二进制/前端与验收身份一致，16个相关源文件已记录摘要，临时路径均不存在 |

Go包当前没有长期测试源，go test只作为编译证据。行为结论来自上述集成与浏览器验证，不累加为一个总通过数。

## 执行命令

所有命令通过项目环境包装器运行：

```text
python -B scripts/project_env.py -- go vet ./...
python -B scripts/project_env.py -- go test ./...
python -B scripts/project_env.py -- go build -o .runtime/bin/nas.exe ./cmd/nas
python -B scripts/project_env.py -- npm --prefix web run build
python -B scripts/project_env.py -- python -B scripts/verify_baseline.py --suite local --artifacts .runtime/bin --cases core --ffmpeg <现有FFmpeg路径> --ffprobe <现有ffprobe路径> --large-file
python -B scripts/project_env.py -- python -B scripts/verify_browser_download.py --binary .runtime/bin/nas.exe
python -B scripts/project_env.py -- python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-10-browser-chunk-download
```

## 范围与限制

- 65MiB+137字节实际源文件经过9次有序写入，最大8MiB、准确偏移及短尾片；逐字节读回匹配。实际服务执行HEAD、版本和Range鉴权；另以5GiB稀疏文件验证大于4GiB的偏移，不代表NAS吞吐或内存实测。
- 浏览器使用真实OPFS文件句柄和可写流；系统保存选择器以OPFS句柄替代，只证明点击手势/HEAD时序及浏览器实际写盘，未操作系统保存对话框。小TXT使用真实原生下载，中文文件名和内容匹配。
- 503重试、200忽略Range、错误范围/版本、409、正文长短异常、写入/关闭失败、取消与迟到401为明确的受控注入。失败未提交旧目标，详情关闭后任务继续，四种宽度和明暗主题、44px控件与键盘通过。详见[浏览器范围](research/browser-verification.md)。
- 初次浏览器运行在25条断言后因验证器wait表达式失败；修正验证器后最终38条完整通过，初次记录保留且不计为完整通过。
- 分片保存依赖安全上下文与showSaveFilePicker。HTTP局域网或不支持该能力时交给浏览器下载管理器，不把整个文件加载为Blob。未验证真实NAS、Linux、Firefox/Safari、系统picker或慢速网络容量。
- 文件版本使用纳秒mtime和size，无法发现同时保留两者的原地改写，不等同内容哈希；不提供跨重启断点续传。

## 产物与清理

后端SHA256为29f0e673bc77fa9060e2aaf22c39841852e939e63d3f062548edc6f5ba81b496；最终前端集合SHA256为2bc5a73ca30d386d966f2c5b437ab319dc36963d6aa6acbc8a970e1290d0e4b8。

本次隔离运行目录（生成媒体、稀疏文件、数据库、临时前端副本、日志和下载样本）及临时传输测试均清理；服务和浏览器已关闭。仅保留复用验证脚本和精简证据。既有.runtime/bin/nas.exe和web/dist为常规本地构建输出，原路径在任务前已存在，保留供本地使用；既有缓存和其他任务文件未清理。历史清单中的运行期路径已失效，使用本任务verification目录下的保留记录。最终删除与缺失复核见cleanup.json。
