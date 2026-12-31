# MoviePilot 部署、API接入与资源搜索修复

## 实际交付

已按用户目录授权通过助手原持久任务部署固定摘要MoviePilot3.2.8，用户完成首次管理员初始化并保存栖库来源APIKey。保留回环NET_PORT_0007管理端口、现有引擎网络、下载/资源bind和独立配置/cache命名卷。真实50项部署验收通过。

修复栖库外部API复用RSS短时限导致的“查找下载资源”提前失败：client/header等待改为已有45秒总操作预算，RSS仍保留8/12秒限制。取消、超时、连接失败分别给固定中文错误。精确3.2.8的固定只读资源接口返回已知无资源消息时，提示检查用户认证/启用站点/筛选条件并保留失败；其他读取和全部写操作保持原语义。

已通过真实Docker构建更新远端主应用，保存旧镜像回滚标签，其余6容器、账号、来源、任务保留。生产适配器已用用户正常保存的连接成功Probe并搜索影片/资源，资源请求约11秒后得到准确无资源提示。没有提交下载。

## 可复用决策与约束

- 共用安全网络工厂不等于共用业务等待预算；外部API显式覆盖RSS短时限，总context仍约束Probe和后续读取，不取消DNS/私网/重定向/响应大小/并发限制。
- 上游HTTP200不代表业务成功。仅精确固定版本/方法/路由/数据形态/消息做已知错误翻译；未知消息绝不回传，空成功与无资源失败分开。
- API认证、管理员登录、站点用户认证和下载器配置是独立事实。不能通过写`/site/auth`或读取整份秘密环境充当只读健康检查。
- Docker默认User的null/空字符串规范化只限该字段；卷/挂载/入口/镜像摘要等继续严格核验。
- 数据库`collection_sources`以body JSON保存来源，按真实模式读取；不要以历史列名猜测生产表结构。只读验收不生成session或修改业务DB。

长期合同已更新`.trellis/spec/backend/external-collection-contract.md`；官方固定版本研究见`research/search-failure.md`，挂载维护见`docs/instabox-deployment.md`。

## 验证证据

完整命令、重叠断言说明及失败记录见`verification.md`。本地88项慢网络、最终88项完整工作流、44项core均通过，另有4项临时取消/超时行为检查。目标JSON为`moviepilot-verification.json`、`moviepilot-search-deployment.json`、`moviepilot-search-probe.json`；没有秘密。

## 未完成与下一步

MoviePilot当前日志报告站点用户未认证且无有效站点，因此尚无可下载资源；用户需在MoviePilot配置自己的站点认证和启用站点。下载器/目录实际配置、用户选定具体资源后的下载和独立入库未执行。Windows浏览器自动化因不能可靠识别当前URL停止，不能声称已点击验收。任务保留未提交、未归档；本次故障修复已部署，后续下载演示依赖实际站点配置。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
