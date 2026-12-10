# 部署最新视频播放器版本到 Instabox

## 目标与授权

按用户要求将本地最新提交 `2ca7f22` 部署到既有 Instabox Docker，沿用 `/data/home/software/nas` 与原 HTTPS 8090 入口。通过 `ssh instabox` 操作，真实连接值仅保存在被忽略的本地记录中。

## 已知事实与方案

- 本地初始工作区干净；最新修改为 MP4 续播/重连、FLV/TS/M2TS 流式解封装、播放控制与 FLV 探测格式白名单。
- 线上主应用及助手为 `instabox-20261209-b7864e8`，执行端已为 `instabox-20261209-huangguo-r1`。
- 新增前端 `mpegts.js@1.8.2` 由本次冻结锁文件安装、构建；沿用已审查的构建期生命周期补丁。
- 仅主应用代码及前端需要重新构建。核对原运行时 Dockerfile、Go 依赖及其他服务源码后，复用原主应用系统工具层，完整编译新的主程序及前端。不会宣称全量基础镜像重建。
- 系统盘约1.8GiB可用，数据盘约12GiB可用。在本地项目环境完成构建，远端禁网组装增量镜像。

## 要求与验收

- [x] 冻结受控构建输入、Git revision、逐文件摘要及产物摘要，不上传私有连接记录或本地数据库。
- [x] Vue 严格类型检查/生产构建、Go vet/test/build 通过；原播放器40项本地浏览器证据按原范围引用。
- [x] 真实生产 SQLite backup 副本在无网络、无公网端口候选容器健康启动；schema10、账号/会话及主要个人状态保留。
- [x] 停主应用后保存一致性数据库、原源码与 Compose；只切换主应用并保留立即回退镜像。
- [x] 公网 health/status、当前入口及实际引用播放器/解封装资源字节与新构建一致，来源边界验证通过。
- [x] 原挂载、账号、会话、媒体及私有连接配置核对保留，其他容器身份保持一致。
- [x] 给出真实验证证据、限制、回退命令和任务总结，任务保留 review，不自动提交或归档。

## 边界

不重置管理员或修改站点凭据，不创建生产下载或自动重试任务。无生产浏览器登录凭据时不宣称完成生产视频解码/完整浏览器验收。TS/M2TS与无索引FLV继续只承诺顺播，不覆盖原进度。

## 来源

- `.trellis/tasks/archive/2026-12/12-10-video-stream-player/verification.md`
- `.trellis/tasks/archive/2026-12/12-09-huangguo-response-fix/production.json`
- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/frontend/video-playback-contract.md`
- `.trellis/spec/guides/private-connection-records-guide.md`
- `docs/instabox-deployment.md`
