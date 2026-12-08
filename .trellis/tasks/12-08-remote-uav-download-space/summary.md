# UAV 空间误判修复摘要

## 实际交付

1. `internal/collectionworker/tools.go` 将 JMComic 已使用的 `reserveSpace(0)` 初始检查策略扩展到 UAV，下载期间继续按实际写入字节、文件数和最低剩余空间检查，结束时保留最终门禁。
2. `internal/collectionworker/uav.go` 修复 SupJav 自动换线路后的重复预留，改为零字节预留并复用同一套实际写入预算。
3. `scripts/verify_uav.py` 增加“硬上限大于卷余量但小视频可正常发布”的回归场景。
4. `deploy/compose.instabox.yaml` 指向 `nas-collection-worker:instabox-20261208-uav-space-fix`；远端只重建 worker。
5. `.trellis/spec/backend/collection-contract.md` 与 `docs/collection.md` 固化未知大小适配器的空间预算规则。

## 可复用决策

- `MaxBytes` 对未知大小适配器是不可突破的安全上限，不是下载前必须一次性预留的预测值。
- 初始检查只验证最低保留空间；实时监控和最终检查负责阻止超大写入、文件数超限以及卷余量跌破阈值。
- SupJav 线路切换必须清理自有暂存文件后再按相同零预留规则检查，不能把每条候选线路都当作完整上限重新预留。

来源：`internal/collectionworker/tools.go`、`internal/collectionworker/uav.go`、`.trellis/spec/backend/collection-contract.md`、`docs/collection.md`。

## 踩坑与约束

- 远端 Docker 根分区只有约 16G，首次构建因空间不足失败；清理未使用镜像后构建通过。旧的未运行回滚镜像也被清理；需要回滚时可用 `.runtime/deploy/uav-space-fix/before/` 保存的远端源码和配置重新构建。业务卷仍保留。
- `/v1/capabilities` 返回的是 `capabilities[]` 列表，而不是按插件名分组的顶层字段；验收脚本按真实响应结构读取。
- 同一空间回归能让旧 worker 失败、当前源码新构建的 worker 通过；分别记录二进制来源与 `result.json`，避免拿旧构建误判修复结果。
- 不能把本机缺少 `curl_cffi` 的 bridge 验证结果误报为远端插件失败；远端能力接口和启动日志是目标镜像证据。

## 验证证据

- 本地命令及结果详见同目录 `verification.md`。
- 远端构建日志：`/data/home/software/nas/.runtime/deploy/uav-space-fix/build.log`。
- 远端部署日志：`/data/home/software/nas/.runtime/deploy/uav-space-fix/deploy.log`。
- 远端 worker 能力：UAV `3.8.4`、JMComic `2.7.12`、协议版本 `1`、实例 ID 保持存在。

## 未完成事项与下一步

- 线上原任务 `d6be1365-19f4-470d-9e92-6a820bd2009e` 仍显示修复前的失败记录。待从已登录的栖库页面重试原任务，确认真实站点下载越过空间预检查并完成发布。
- 本次不自动提交、不归档任务；提交和归档前应保留本摘要、验收记录及未完成的真实站点验收边界。
