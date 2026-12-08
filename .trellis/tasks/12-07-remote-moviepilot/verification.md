# 验证记录（2026-12-07）

## 本地质量检查

- `go vet ./...`、`go test ./...`、主应用构建、修改Go文件gofmt、Python AST和`git diff --check`通过。删除临时测试源码后的全包测试仅证明编译，不能代替行为验收。
- 隔离真实应用的四协议及MoviePilot六阶段加慢网络版本回归88项通过，证据 `.runtime/verify/external-20261207-154740/result.json`；13秒候选、13秒成功空数组和45秒总超时均真实等待验证。
- 加入精确无资源回应映射后重新构建、完整六阶段回归88项通过，证据 `.runtime/verify/external-20261207-155508/result.json`。两份88项有重叠，不累加。额外断言已知无资源、含私密信息的未知消息、其他读取路由和下载写路由不混淆。
- 4项临时真实HTTP取消/超时行为测试通过，源码已删除。临时生产只读探针交叉编译为Linux后运行，完成后删除临时Go源码；不把交叉编译自身当作运行证据。
- 独立Trellis检查完成；核心五媒体/鉴权/扫描/备份回归44项通过，证据 `.runtime/verify/moviepilot-review-core-20261207/run-manifest.json`。本次无前端修改。

## 目标部署与生产读取

- `moviepilot-verification.json`：主应用搜索修复升级前的部署50项真实核验通过；固定组件摘要、四挂载、命名卷归属、回环端口、网络/安全、原六容器、数据库schema8及quick_check通过。匿名部署检查中的`authenticatedIntegration:pending`不冒充API认证证据。
- 原持久部署任务 `a655aaf9f56c2aeb2dcb9dcd9a3293ad` completed/revision34/attempt1，用户自行创建MoviePilot管理员并在栖库保存来源revision4。生产日志此前记录来源认证检测成功；本次使用相同正常保存的私密连接再次Probe通过v3.2.8。
- `moviepilot-search-deployment.json`：远端三个源码部署前哈希与既有清单逐一相符；保存旧镜像`nas-content-manager:instabox-before-moviepilot-search-20261207`，真实Docker构建并只替换主应用。公网健康为ok，其余6容器身份/镜像不变；users1、downloads5、collection_sources3、collection_tasks0、collection_external_actions0保持。
- `moviepilot-search-probe.json`：临时探针在实际主应用容器内，以生产`collectionExternalOpen`网络工厂和最终生产`externalapi`执行Probe、影片资料搜索及资源搜索。所选为用户此前实际搜索的《超凡蜘蛛侠2》（2014，TMDB102382）。API版本/认证通过，资源读取11039毫秒，保留失败并返回固定中文“MoviePilot 未找到可下载资源，请检查用户认证、启用站点及筛选条件”。直连上游对照16053毫秒，HTTP200、success:false、data:null。探针未提交下载或其他业务写入，前后业务数量一致，运行后从生产容器删除。
- 生产日志独立显示“用户未认证，无法使用站点功能”“未开启有效站点”。这与管理员网页登录和APIKey认证不同；未尝试绕过或自动创建站点配置。

## 限制和失败记录

- 初始部署验收器把Docker默认User的null和空字符串视为不同，误报；仅规范化这两个User表示，入口/命令仍严格比较，生产容器未改。随后50项通过。
- 最初只读脚本把collection_sources当列式表，出现OperationalError；改为按现有body JSON读取，未写DB。最早探针执行未形成有效生产读取证据，不计入通过。
- 浏览器验证因Windows自动化无法可靠识别Chrome当前URL而停止，未做真实登录浏览器点击验收；没有伪造session或绕过鉴权。隔离HTTP与生产适配器结果分别记录。
- 真实站点、下载器/目录配置、BT载荷/Peer传输、整理和栖库入库仍需独立完成，未将API或容器健康称为完整下载可用。

## 来源

`internal/app/collection_external_store.go`、`internal/externalapi/client.go`、`internal/externalapi/moviepilot.go`、`scripts/verify_external.py`、`research/search-failure.md`、`research/integration.md`、`research/deployment-verifier.md`、`docs/instabox-deployment.md`、`.trellis/spec/backend/external-collection-contract.md`。

远端原件和运维脚本位于`/data/home/software/nas/.runtime/deploy/`，脱敏JSON复制到当前任务目录；源码/凭据/卷私有nonce未写入公开证据。
