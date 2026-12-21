# 上传集成验证工具

工具为 `scripts/verify_uploads.py`，通过自有回环 HTTP 服务、独立 SQLite、专属上传卷和真实生成的媒体文件验证上传流程。需要预先构建当前 Go 主服务，并在 PATH 提供已有 FFmpeg。不会连接远端或真实下载器。

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_uploads.py --binary .runtime/bin/nas.exe --evidence-dir .trellis/tasks/archive/2026-12/12-10-local-media-upload/verification
```

每轮创建全新 `.runtime/verify/uploads-*` 根，保留绑定产物及验证脚本 SHA256 的 `result.json`、固定中文 `assertions.json` 和脱敏应用日志。指定 `--evidence-dir` 时只额外保存精简结果与断言。无论成功失败均停止自有进程，默认清理本轮媒体、源文件与 SQLite；排错需保留时显式传 `--keep-payload`。`payloadRetained` 按实际目录是否仍在记录，清理失败不能冒充已移除。

覆盖范围：四类真实媒体和原读取接口、默认片长与冻结、多片乱序/重复/竞争、正文长度与摘要/类型、清单分页/摘要/危险路径、真实进程重启、确认片缺失、所有者/角色/同源/当前账号绑定、取消/到期、损坏正文、目标删库、容量拒绝、上传停用后历史读取。

完整场景还验证10000文件的157页清单及逐页幂等重试、最长512字节路径/128字节客户端编号的响应预算、101张真实图片的入库条目分页、合法图片头缺失正文和坏OPF/缺书脊EPUB拒绝、真实扫描失败后的仅重试入库、未知暂存条目及普通会话目录被替换后的取消保护。目录替换夹具保留原目录，并将本轮服务生成的小型标记复制到新目录，要求实际身份变化仍被识别。数据库兼容包含非空上传账本实际快照和离线改密、冻结schema10升级保留全部旧行、旧Cookie/成员授权/个人状态保持、迁移冲突完整回滚和未来schema12拒绝。

可用 `--case manifest|boundaries|protocol|media|lifecycle|schema` 单独定位，结果会明确记录 `selectedCase`，证据文件加对应场景后缀；只有默认 `--case all` 的成功结果能表示整个集成套件通过。所有普通控制请求和响应受工具的64KiB上限约束；不能因缩小读取样本而掩盖服务端返回过大。

大偏移用例只对声明超过四 GiB 的会话发送第 512 片短尾，不能作为整部多 GiB 传输、真实大视频可播放或 NAS 性能证据。浏览器队列、真实代理、掉电窗口、只读卷、真实磁盘写满与 Linux 挂载别名需单独验收。生成样本和隔离故障注入也不能替代目标环境证据。

执行状态以实际生成的 `uploads-result.json` 与 `uploads-assertions.json` 为准；本说明本身不代表功能通过。

2026-12-10 14:03:38–14:04:55（Asia/Shanghai），统一最终产物 `.runtime/bin/nas.exe` 的默认完整套件实际通过72项。正式精简证据为 [uploads-result.json](uploads-result.json) 和 [uploads-assertions.json](uploads-assertions.json)，完整运行根为 `.runtime/verify/uploads-20261210T060338178163Z-7c6096`。

| 绑定对象 | SHA256 |
| --- | --- |
| 统一主服务，23162368字节 | `1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442` |
| 验证脚本，66819字节 | `f6ea2601cf37d19ecad0bfc1a2dc49b06e195f91ed6ca4f4014e2c79b2377d9e` |

本轮自有服务已停止，源文件、媒体、SQLite和上传卷均已自动清理，仅保留精简JSON和脱敏日志；结果中 `cleanupFailed=false`、`payloadRetained=false`。脚本38个方法的语法、中文说明、参数与返回类型、行尾空白和末尾换行检查通过。带场景后缀的旧证据保留调试阶段记录，各自产物和范围见JSON；最终完整套件以上述统一产物结果为准。浏览器、全量超过4GiB传输及目标NAS分别使用独立验证，不能用本套件结果替代。
