# Instabox 最新播放器版本部署总结

2026-12-10 08:47（北京时间）已完成用户授权部署，任务保留review，无自动Git提交或归档。连接统一使用`ssh instabox`，真实连接仅存在被忽略的本地记录。

## 实际交付

- 最新源码`2ca7f2204d0280573d30b049b89beb7a2c6db417`，378个受控构建输入冻结；唯一部署配置改动为主应用镜像标签。
- 仅主应用切换至`nas-content-manager:instabox-20261210-2ca7f22`，镜像ID`sha256:b111dd15838d4cf8902ae9b7cd24aad0e2aef64f4d32ca71ac74ac8945edfced`。包含MP4续播/重连及播放控制、FLV/TS/M2TS流式解封装与FLV探测白名单。
- 助手保留`instabox-20261209-b7864e8`，采集执行端保留已上线黄果修复`instabox-20261209-huangguo-r1`。其他六个容器身份保持，包括下载器、Jackett、MoviePilot及原代理。
- 原schema10、两个账号、五个会话、60条媒体、主要业务数量及个人状态摘要一致；原任务状态、60份私有配置、主应用挂载及端口均保持。

## 构建与可复用决策

系统盘仅约1.8GiB，因此在本地项目缓存环境`python -B scripts/project_env.py -- ...`内安装冻结锁文件并执行严格前端构建，再用Go1.27.4交叉编译Linux/amd64带webembed主程序。远端核对59个运行时/未切换服务输入，禁网组装增量镜像，复用原系统工具层；这不是干净基础层全量重建。前端依赖锁变化由本次全新`npm ci`与构建覆盖，不能声称旧运行时提供新前端依赖。

源码摘要`843760e40ec35a7283694624fd0040ec8a838a7b13e4bca3dff5cc615d5d5fff`；主程序SHA256`681059f5ec3c618a12c1b25b8f45e2a4b92cd3b8d3c9aae1ff32a97646bb983c`。完整输入、产物和归档摘要见`source-manifest.json`。先对真实生产SQLite backup副本进行无网络、无端口候选验收，再停止唯一待切换服务备份，使用`--no-deps`只更新主应用。长期规则回写`.trellis/spec/backend/runtime-contract.md`。

## 验证证据

- `local-build-checks.json`：Vue严格类型及生产构建、Go vet、Go test、Linux编译通过；空Go单测套件仅计编译。未创建临时单测源。
- 本次30个HTML/JS/CSS与`.runtime/verify/video-player-browser-final5-20261210/result.json`的最终40项Windows播放器浏览器产物摘要完全一致，另一个构建文件为favicon。原行为覆盖及52项核心回归见`.trellis/tasks/archive/2026-12/12-10-video-stream-player/verification.md`，不重复计作本轮目标播放验收。
- `build-verification.json`：镜像身份、原系统工具层及59个未改输入核对通过；前端按新依赖完整重建。
- `preflight.json`：真实生产数据库隔离副本健康启动，schema10、quick_check、外键、账号/会话/个人状态及主要业务数量一致；候选容器已移除。
- `verification.json`：生产主应用healthy、重启0；主程序摘要正确；31个新构建文件公网/容器/本地产物字节一致，当前入口可达30个文本资源，包含ReaderDialog和mpegts模块。其他六容器及60份私有配置保留，qB原凭据认证及v5.2.4、Jackett认证发现通过。系统盘约1.68GiB、数据盘约11.68GiB可用；未删除镜像或执行prune。
- `public-origin.json`：真实HTTPS入口32项来源边界检查通过，无账号/会话创建。
- `public-browser.json`：真实独立Edge无头浏览器1440×1000、390×844登录页可见，无横向溢出、pageerror或失败请求；原生同源空setup POST400且初始化状态不变，未使用账号凭据。
- `private-connection-audit.json`：受跟踪、未忽略新增文件及暂存索引均未发现真实连接值，私有记录被忽略且未跟踪。

## 踩坑与验证边界

初次前端证据集合比较因本次额外包含`favicon.svg`而失败；复核后精确证明原30个文件全部一致，并单独记录额外图标。初次浏览器验证错误假定提交按钮名为“登录”；实际无障碍树是“进入内容空间”，修正定位后两种尺寸及原生请求全部通过。两者都是验收器假设问题，没有改产品代码或重复切换。

未执行生产账号视频播放、真实长片吞吐/内存、Safari/移动设备兼容性、生产下载或旧任务重试。TS/M2TS及无索引FLV继续只承诺顺播，不覆盖原进度；实际编码兼容性依赖浏览器。源码冻结后的部署文档与runtime spec更新属于记录同步，不属于二进制构建输入。

## 回退与下一步

远端发布根：`/data/home/software/nas/.runtime/deploy/latest-20261210-2ca7f22/`，保留冻结源码/归档、产物、有效Dockerfile、日志、发布脚本和验收JSON。`before/source/`保存原源码与Compose，`before/library.db`是停主应用后的SQLite一致性快照，`before/data/`保存原数据目录。原主应用镜像保留。

必要时人工执行：

```sh
python3 -B /data/home/software/nas/.runtime/deploy/latest-20261210-2ca7f22/release.py rollback
```

入口先要求无活动采集任务及当前schema10，只恢复原源码和主应用镜像，不回写数据库，避免丢弃上线后业务记录；本次未执行或完整演练回退。授权部署无剩余阻塞项。用户刷新原公网入口使用；生产播放与容量测试按需要单独验收。代码和记录留给用户审阅提交。
