# 本地上传开关验收（2026-12-10）

状态：实现与本机验收完成，保持 review，等待人工审阅和提交；未部署、提交或归档。

## 已交付

- 本地上传默认启用，覆盖视频、漫画、小说、图片原有分片流程。原生未指定根时使用规范化数据根旁的 `<DataDir>-uploads`；默认 Docker Compose 增加独立上传持久卷。显式根仍须预先存在，未知非空目录、链接和保护路径重叠继续拒绝。
- 管理员从“能力设置 → 本地上传”选择“启用本地上传”，点击“保存上传设置”即时生效并持久保存。CLI/Docker 的宿主能力表单仍只读，独立上传表单可编辑。关闭上传面板可直接进入设置。
- `GET/PUT /api/uploads/settings` 为独立应用设置接口。保存值优先于 `NAS_UPLOAD_ENABLED` 初始值；浏览器不开放根路径或容量编辑。当前 schema12 不变，无数据库迁移。
- 关闭与控制写入、分片最终确认、发布/入库同步，暂停后台工作并保留确认片及任务状态；再启用可继续。长正文和完整文件摘要不持设置提交锁。已经发布的内容仍通过原授权门禁读取。
- 保存结果未知时锁定原 revision/requestId/enabled，读取不解除未知结果，重试完整原请求。明确冲突要求重新读取；旧幂等回执返回当前快照，不恢复历史开关。回执绑定管理员并限制32条，设置损坏保留现场并关闭写入。

## 最终产物与结果

主服务 `.runtime/upload-settings.exe` SHA256：`60ee1b89b95d0ab44bcc8af102df7a01023425cd79df2b8f82a805b607fb7962`。下表前三项及核心组合都使用此产物，独立审查最后构建摘要也相同。浏览器实际读取前端集合 SHA256：`84402257cdd087f389f0b5eda4d2cbf6650f5b0d6cad56ee4d1251889e4700e8`。

| 验收 | 结果 | 精简证据 |
| --- | --- | --- |
| 原四类上传接口 | 72项通过 | [结果](verification/uploads-result.json)、[断言](verification/uploads-assertions.json) |
| 新上传设置接口，6个独立场景 | 68项通过 | [结果](verification/upload-settings-20261210T094730147295Z-2b334c-result.json)、[断言](verification/upload-settings-20261210T094730147295Z-2b334c-assertions.json) |
| 实际 Edge 四类上传、恢复与设置 | 44项通过 | [结果](verification/browser-result.json)、[断言](verification/browser-assertions.json) |
| 原核心五媒体与快照 | 56项通过 | [组合清单](verification/core-run-manifest.json)、[断言](verification/core-assertions.json) |
| 原桌面宿主能力保存/应用/检测/重启 | 19项通过 | [结果](verification/capabilities-result.json) |

桌面单独构建 `.runtime/upload-settings-desktop.exe` SHA256：`2f01ac34778590fc2dc73f51520daf7043ed021b088f5bf6f5fee4b3c45e5bc0`。桌面验收先验证实际副本摘要与此一致，再清理副本和隔离私密配置。原生配置使用受控 qB/Torznab，不代表真实公共站点或 Peer 传输。

设置接口覆盖真实默认启用、关闭启动不创建根、显式初始关闭、未知非空根/媒体/备份重叠、损坏设置、管理员权限、严格JSON、版本冲突、owner绑定、回执淘汰、重启后的优先级、正在接收的分片关闭后不确认、保留确认片、连续快速切换和真实发布字节。浏览器通过正式响应受理后中断响应的方式验证原请求重试；409为明确受控注入。375/768/1024/1440宽度及明暗主题通过，未处理页面异常0；375px浅色代表截图已人工回读。

原上传接口还覆盖10000文件清单、101图分页、乱序与重复分片、重启缺片、无效格式、原阅读/播放入口、非空上传表快照与离线账号维护，以及冻结旧版本升级、冲突回滚和未来13拒绝。四GiB断言仅验证末片大偏移，本次未重跑历史完整5GiB传输或性能。

## 检查与清理

所有构建、验证及浏览器进程通过 `python -B scripts/project_env.py -- ...` 继承仓库内缓存/临时目录。

```text
go vet ./...
go test ./...
go build -o .runtime/upload-settings.exe ./cmd/nas
go build -o .runtime/upload-settings-desktop.exe ./cmd/nas-desktop
npm --prefix web run build
python -B scripts/verify_upload_settings.py --binary .runtime/upload-settings.exe --evidence-dir .trellis/tasks/archive/2026-12/12-10-upload-settings/verification
python -B scripts/verify_uploads.py --binary .runtime/upload-settings.exe --evidence-dir .trellis/tasks/archive/2026-12/12-10-upload-settings/verification
python -B scripts/verify_uploads_browser.py --binary .runtime/upload-settings.exe --evidence-dir .trellis/tasks/archive/2026-12/12-10-upload-settings/verification
python -B scripts/verify_baseline.py --cases core --artifacts .runtime/upload-settings-bin --ffmpeg <实际本机绝对路径> --ffprobe <实际本机绝对路径>
python -B scripts/verify_capabilities.py --binary .runtime/upload-settings-desktop.exe
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml -f compose.uploads.yaml config --quiet
```

以上均通过。Compose overlay 使用固定本机样例 `UPLOAD_PATH` 做实际插值解析，未启动容器。Go临时确定性交错两项各20轮通过，已删除测试源码；清源后全包 `go test` 为编译证据。Vue严格类型与生产构建通过；三个变更验证脚本AST、差异空白、Trellis上下文及私密连接文件检查通过。

自有应用与浏览器均退出，验证器回收本轮数据库、媒体和上传根；额外按固定路径清理核心和两轮桌面夹具25项，保留精简JSON、日志和布局截图。未触碰其他任务目录。最终源码/工具摘要及清理、私密检查见 [final-checks.json](verification/final-checks.json)。

## 发现与修复

- 两次早期设置验收发现关闭后的分片和complete返回409，现明确返回503；失败记录 `upload-settings-20261210T093808923617Z-7bfe60-*` 和 `upload-settings-20261210T094015911325Z-91d571-*` 保留，最终完整68项覆盖修复。旧轮通过数不累计。
- 初轮浏览器对region要求完全等于标题，状态标签实际参与可访问名称，导致验证器定位失败；改为标题前缀匹配，最终完整44项通过。失败现场仍在 `.runtime/verify/uploads-browser-20261210T093441075581Z-0795c2/`，不计通过。
- 独立复核修复长摘要间接阻塞开关、快速off/on后旧工作写失败、关闭后撤销确认片三处边界；见 [review-findings.md](review-findings.md)。

## 验收边界

本轮是Windows10/AMD64回环HTTP、SQLite、本地文件系统和实际Edge证据。未执行真实NAS/Linux/SMB/NFS、反向代理HTTPS、真实移动设备或其他浏览器、实际ENOSPC、全部掉电窗口或多GiB吞吐验收。CGO关闭环境未运行race detector；确定性交错验证不替代race检测。临时文件Sync、根句柄Rename替换及目录同步不构成跨平台掉电原子性保证。

保存偏好在 `DataDir/upload-settings.json`，数据库快照不包含它，也不包含上传卷；完整备份需另外保存设置和上传卷。部署后须针对目标卷权限与保留策略另验，不以本轮本机结果代替。
