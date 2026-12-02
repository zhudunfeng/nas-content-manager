# UAV 完整整合交付与复盘

归档补记（2026-12-02）：用户已明确要求全部归档；原状态与父子关系见[本批快照](../12-02-all-tasks-archive/research/pre-archive-inventory.json)，更新后的待办见[全项目总结](../../ARCHIVE-SUMMARY.md)。以下为原实施时点记录，其中“未提交/未归档”不表示本次操作结果；归档不扩大历史验收范围。

日期：2026-12-01（Asia/Shanghai）。状态：实现与本地验证完成，保留 `review`，未归档、未提交。目标NAS与真实站点验收仍待执行。

## 实际交付

- 共享契约、来源私密会话、公开选择、不可变预览/任务、URL-only身份：`internal/collectioncontract/uav_options.go`、`internal/app/collection_uav_auth.go` 及既有collection调用链。
- Worker及固定Python：`internal/collectionworker/uav.go`、`uav_bridge.py`，五搜索站、20链接适配器、访问模式、固定镜像/七provider/画质及原下载发布门禁。
- 来源会话与选择界面：`web/src/uav.ts`、`CollectionUAVAuthFields.vue`、`CollectionSourceDialog.vue`、`CollectionUAVDialog.vue`；公开响应不回显秘密，保存/卸载清理临时输入，异步响应与固定UUID受控。
- 使用/API与可复用验证：`docs/uav.md`、`docs/api.md`、`docs/verification.md`、`scripts/verify_uav_full.py`、`scripts/verify_uav_bridge.py`、`scripts/verify_uav_browser.py`。

## 可复用决策与约束

- 保持UAV3.8.4及既有依赖身份，对照3.8.7后确认新增需求接口已存在；避免把不使用的上游下载缓存变化带入独立下载链。证据：[上游矩阵](research/upstream-capabilities.md)。
- 认证是精确域名浏览器会话；匿名不读秘密、auto无会话才匿名、选定会话被拒绝不降级；手动镜像/provider严格执行。不是账号密码或会员接口。
- 来源替换使用新UUID私密文件，数据库事务绑定来源修订号；失败仅清理新文件，已接受任务保留原快照。新字段 `omitempty` 保持旧请求摘要，无数据库迁移。
- legacy URL白名单独立于上游宽松正则，稳定身份使用规范URL的SHA256；适配器登记不能证明线上可用。
- 所有请求/跳转按目标重算会话；来源父域的普通Cookie同样隔离/恢复，拒绝外域响应投毒，实际PreparedRequest验证不可省略。

长期规则已写入 `.trellis/spec/backend/uav-access-contract.md` 并由backend/frontend索引链接；原有限HLS、取消、发布与入库门禁继续由 `.trellis/spec/backend/uav-contract.md` 和 `collection-contract.md` 约束。

## 踩坑与验证证据

Go RE2大于1000次重复在初始化时panic，须分开长度检查并启动真实进程；Windows嵌入Python过长命令行改为仅压缩可信源码的固定引导；Vue model数组用整体赋值避免首行丢失；HLS夹具返回MP4应修夹具，不削弱生产媒体门禁；替换整个Session.request不能发现CookieJar自动装配泄露。

最终新增95、既有UAV109、core44、collection27、浏览器85通过；原JMComic73在最后Python隔离修复前通过。固定包替代传输与真实原生TS/AES128下载/解码通过；静态/构建、Windows真实探针和Linux双架构交叉构建通过。临时测试源码已删除。

精确命令、产物摘要、失败与最终结果路径见 [最终验证](research/final-validation.md)、[独立复核](research/quality-review.md)、[worker验证](research/worker-validation.md)。不得将这些本地证据推断为真实用户认证、站点或目标设备通过。

## 未完成事项与下一步

真实站点匿名/有效会话、各镜像/线路、Docker/Linux运行、干净机器和目标NAS挂载/权限/取消恢复尚未验收。按 `docs/uav.md` 更新主服务/前端/worker并在目标网络逐项验证。当前没有已知未修复代码缺陷；保留环境待验范围后再决定提交与归档。
