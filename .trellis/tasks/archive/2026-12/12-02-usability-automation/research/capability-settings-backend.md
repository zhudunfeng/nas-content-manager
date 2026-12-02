# 统一能力设置后端交付与验证

## 实际接口与实现

- `internal/app/capability.go`：管理员`GET/PUT /api/capabilities`和`POST /api/capabilities/check`；强类型`CapabilityHost`由`RunOptions`注入，无host的CLI/Docker如实只读。
- 响应直接为`{revision,mode,editable,message,restartPending,fields:[],states:[]}`；fields包含`key,label,group,type,description,value,savedValue,configured,source,overridden,options`，states包含`kind,name,state,reason`。
- PUT严格接收`{revision,requestId,values:Record<string,string>,apply}`；固定参数见[可执行规范](../../../../../spec/backend/capability-settings-contract.md)。秘密仅写，空值保留；真正修改地址或账号需重输秘密，保留legacy bt.json场景。
- 普通保存只落盘，不改变当前进程的秘密引用；明确应用先发送并Flush响应，再进入已有controller唯一串行队列停止/启动，避免HTTP handler等自己退出。
- `internal/desktop/capability_config.go`：profile专有、归属核验、私密DACL、固定白名单、schema1状态、随机修订秘密文件、最后原子指针、CAS和最近32次持久请求收据。新保存值在下一次启动加载，保留旧desktop.json/bt.json格式。
- `internal/desktop/environment.go`区分真实process/dotenv来源，保存值低于环境与CLI；显式空值屏蔽下层，legacy布尔开关仍优先。managed worker和两个插件final probe统一读取新lookup。
- 独立check复用已激活的受控qB/Torznab/worker适配器，不应用待重启设置、不安装、不获取媒体。GET只读取配置/内存/来源历史；RSS与外部服务逐来源检测保留现有入口。

## 验证证据

- `python -B scripts/project_env.py -- go test ./internal/app ./internal/desktop`：编译通过；无持久单元测试，不以空suite作为行为证据。
- 临时`internal/desktop/capability_temporary_test.go`：真实私密落盘、进程/.env来源、秘密原文、仅保存快照隔离、CAS/异义幂等、应用命令单次、共享路径校验失败原子性、参数白名单与身份变更等两个测试通过；完成后删除临时源。
- `python -B scripts/project_env.py -- go build -o .runtime/verify/automation-artifacts/nas-desktop.exe ./cmd/nas-desktop`：通过。
- `python -B scripts/project_env.py -- go vet ./internal/app ./internal/desktop`：通过。
- `python -B scripts/project_env.py -- python -B scripts/verify_capabilities.py --binary .runtime/verify/automation-artifacts/nas-desktop.exe`：真实Windows桌面+受控qB/Torznab，最终19项断言通过，报告`.runtime/verify/capabilities 中文-20261202-090117-0df8ea/result.json`。覆盖鉴权、配置来源、只保存快照隔离、秘密不回显、CAS/异义幂等、旧BT身份保留密码、身份修改需重输秘密、无效根原子回滚、明确应用响应后真实重启、重复应用不重复重启、激活后检测及完整桌面重启持久恢复。
- 首轮18项通过报告保留在`.runtime/verify/capabilities 中文-20261202-085504-347023/result.json`；中间复测`.runtime/verify/capabilities 中文-20261202-085945-08d754/result.json`的前17项通过，末尾重启因其他构建同时替换共享`web/dist`而报网页入口未就绪。脚本已为独立实例复制前端资源，隔离并发构建影响，最终19项复测通过；不把中间失败当作通过。
- 保留集成脚本`scripts/verify_capabilities.py`供后续复用，无公共站点请求、无真实Peer传输、无Docker执行。

## 边界与未验证项

本机协议样本不代表真实qB/索引器网络、干净普通用户Windows安装包、Linux/Docker或真实NAS验收。原生开关复用已有固定依赖准备链，本脚本没有重新下载依赖；现有Windows插件和desktop-env专项由主代理执行。整任务Go/front构建与完整集成由主代理汇总。

不提交、不归档；原UAV review及其他工作区改动保持各自所有权。
