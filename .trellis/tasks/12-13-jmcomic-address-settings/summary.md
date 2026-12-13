# 实际交付与复盘

- 已交付：每个JMComic来源六类地址可在前端编辑保存，两个自动更新默认开启；独立显示实际API/图床及更新时间，支持手动刷新与失败保留。保存立即用于新搜索预览，旧任务重试保留原地址。
- 可复用决策：管理配置与运行观察分离；观察保存不增加来源revision、不进入内容或请求身份。来源地址/授权变化清空观察，CAS防迟到更新；同修订观察以UTC微秒排序，仅严格较新的时间可替换，拒绝相等/更早值。只用保存配置，不开放临时搜索注入。
- 踩坑与约束：Windows命令长度取决于固定脚本增长，不能只靠Python直接执行证明Go启动有效。现提取 `fixedBridgeProgram` 供两插件复用，并保留24000字符guard。自动API发现与图床更新必须分开处理，上游共用一个flag不能直接映射两个UI开关。
- 验证证据：详见 `verification.md`；最终72项新功能集成、106项基础回归、97项浏览器、真实锁定依赖离线四组合、Go/Vue检查和实际Windows子进程均通过。
- 来源：`internal/collectioncontract/jmcomic_addresses.go`、`internal/app/collection_jmcomic.go`、`internal/collectionworker/jmcomic_bridge.py`、`internal/collectionworker/bridge_program.go`、`web/src/components/CollectionJMComicAddressFields.vue`。
- 长期规则已回写 `.trellis/spec/backend/jmcomic-contract.md`、`.trellis/spec/frontend/app-contract.md`，接口与用户说明更新 `docs/api.md`、`docs/jmcomic.md`，验证入口索引已同步。
- 未完成事项/下一步：真实站点、Docker及物理NAS部署验收未执行；本次功能无已知范围内遗留。上一任务下载数值运行策略仍是独立设计，不把本次地址功能当作其完成证据。
- Git提交与归档留给用户；本次生成临时Go单元测试执行后移除，可复用隔离验证脚本保留。
