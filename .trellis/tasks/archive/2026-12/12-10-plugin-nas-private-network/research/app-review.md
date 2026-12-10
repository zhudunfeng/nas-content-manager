# 应用、共享协议与来源表单独立审查

## 范围与结论

2026-12-10 审查 `internal/app/collection_api.go`、`collection_jmcomic.go`、`collection_uav.go`、`collection_preview.go`，并跟踪 `collection_runtime.go`、`collection_jmcomic.go`、`collection_uav_progress.go` 的请求恢复与摘要比对；审查 `internal/collectioncontract/{models,uav,jmcomic}.go` 与 `web/src/components/CollectionSourceDialog.vue`。

本范围内未发现需要修改生产代码的具体问题。已直接运行临时兼容性和公共入口权限注入测试，全部通过。未重复执行主代理负责的真实应用/worker协议和浏览器集成，未部署、提交或归档任务。

## 实际代码路径

- 来源沿用现有 `CollectionSource.AllowPrivate` 与 JSON 存储，无新数据库字段；新来源缺省为false，完整编辑按提交布尔值保存。来源类型不可修改；新建表单切换类型时归零授权，保存插件保留当前勾选而清除目录与URL。
- 两个公开搜索处理器使用各自独立DTO，严格解码后才查询来源；`AllowPrivate` 来自当前已启用来源，响应前再次核对来源修订。
- 公开预览DTO不接受授权字段。只给两个固定插件的私有 `PreviewRequest` 注入来源授权，并复制到 `OperationRequest`；两插件在保存预览前核对来源修订。
- 创建任务沿用私有预览请求；运行、失败重试和进度对账直接恢复 `private.Request`，不会在重试时重新读取来源授权。请求摘要保留原授权；普通web预览不注入此字段。
- `allowPrivate,omitempty` 追加在历史字段之后；false不改变任何既有字段次序或序列化字节，已接受历史操作仍可使用原摘要对账。

## 实际验证

所有命令通过仓库 `scripts/project_env.py` 运行，缓存与临时目录位于 `.runtime/`。

1. `python -B scripts/project_env.py -- .tools/go/bin/go.exe test -v ./internal/collectioncontract ./internal/app -run TestPluginPrivateReview -count=1`：exit0。
   - `TestPluginPrivateReviewLegacyJSON`：8个固定历史JSON样例（web/JMComic/UAV预览与操作、两插件搜索）逐字节一致；SHA256输入不变；显式false反序列化并重新保存后仍恢复原字节。
   - `TestPluginPrivateReviewAuthorizedRoundtrip`：4种私有请求的true追加序列化与完整反序列化均通过。
   - `TestPluginPrivateReviewSearchNormalization`：两插件关键词/页码规范化在true和false时都保留原授权。
   - `TestPluginPrivateReviewPublicInjection`：JMComic搜索、UAV搜索、预览、任务提交的真实处理器均在来源查询或worker调用前以400拒绝客户端注入。测试使用未初始化App，若越过解码边界就会失败。
   - 两包输出：`ok nas-content-manager/internal/collectioncontract 9.556s`、`ok nas-content-manager/internal/app 1.437s`。
2. `python -B scripts/project_env.py -- .tools/go/bin/go.exe vet ./internal/collectioncontract ./internal/app`：exit0，6.17秒。
3. 主代理已报告全仓库 `go vet ./...`、`go test ./...` 及 `vue-tsc`、Vite构建通过；具体记录由主代理写入同任务 `verification.json`。本审查未将其他代理的验证冒充独立执行。

临时文件 `internal/collectioncontract/plugin_private_review_temp_test.go` 与 `internal/app/plugin_private_review_temp_test.go` 已在验证后删除，遵守项目临时单元测试清理规则。

## 文档与剩余边界

现有 `.trellis/spec/backend/uav-contract.md` 仍记载插件拒绝 `allowPrivate`；必须与collection/JMComic/网络策略及公开API文档一并同步来源授权、公开DTO不可注入、任务冻结和false序列化兼容性。主代理负责这部分同步，本审查不覆盖其文档编辑。

本报告不证明真实上游站点、生产NAS路由或已部署运行版本已验收。worker双代理、DNS/CONNECT/媒体中继和Python桥接由其他负责代理独立验证；本报告不重复主代理的端到端检查。
