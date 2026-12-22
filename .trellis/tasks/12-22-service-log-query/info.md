# 聚合日志与traceId实现契约

## 范围与方案

- 新共享包 `internal/servicelog`：有界结构化日志存储、脱敏slog tee、可选固定文件日志与HTTP追踪/JSON元数据辅助。
- 三个实际来源 `nas`（栖库主服务）、`collection-worker`（资源采集执行端）、`engine-helper`（引擎部署助手）。外接qB/Jackett原生日志未接入，如实在说明展示。
- 内存最多2000条，每条消息最多1024字节，属性最多12个、单值最多160字节、总编码单条最多4096字节。固定日志目录`<各服务私有数据根>/service-logs`，单文件最多4MiB，当前+一个轮转文件；启动有界恢复最近记录。保留原slog handler输出，存储失败降级内存并在来源提示，不阻止主业务。
- 不接收客户端路径、不读取Docker daemon日志、不扫描任意历史日志文件。固定目录拒绝链接/非普通文件，使用既有独占数据根与私有权限。单次聚合读取固定来源，网络各2秒、正文最多1MiB；来源失败不抹掉其他来源。

## Shared API（实现可增加辅助，但跨代理签名保持）

```go
const TraceHeader = "X-Trace-ID"
type Entry struct { ID string `json:"id"`; Time string `json:"time"`; Source string `json:"source"`; Level string `json:"level"`; Message string `json:"message"`; TraceID string `json:"traceId"`; Fields map[string]string `json:"fields"` }
type Source struct { ID string `json:"id"`; Name string `json:"name"`; State string `json:"state"`; Message string `json:"message"`; Retained int `json:"retained"`; OldestAt string `json:"oldestAt"` }
type Result struct { Entries []Entry `json:"entries"`; Sources []Source `json:"sources"`; Truncated bool `json:"truncated"`; CollectedAt string `json:"collectedAt"` }
type Query struct { Source string; Level string; Keyword string; TraceID string; Since time.Time; Until time.Time; Limit int }
func New(source string, directory string, logger *slog.Logger) (*Store, *slog.Logger)
func (store *Store) Close() error
func (store *Store) Query(query Query) Result
func ParseQuery(values url.Values) (Query, error)
func (query Query) Values() url.Values
func Merge(query Query, results ...Result) Result
func TraceID(ctx context.Context) string
func WithTrace(ctx context.Context, id string) context.Context
func ValidTraceID(id string) bool
func NewTraceID() string
func Propagate(request *http.Request)
func Middleware(logger *slog.Logger, next http.Handler) http.Handler
func WriteJSON(w http.ResponseWriter, status int, value any)
func MarshalJSON(w http.ResponseWriter, value any) ([]byte, error)
func StripTraceJSON(data []byte) ([]byte, error)
func DecodeResultJSON(data []byte, expectedSource string) (Result, error)
func SanitizeResult(result Result, expectedSource string) (Result, error)
```

Source state=`ready|memory-only|disabled|unavailable|unsupported`。来源范围和journal降级原因必须安全中文。New无权创建数据根，只创建已存在根下固定service-logs目录；directory传该完整目录路径，不能来自HTTP参数。

## HTTP查询

- 管理员 `GET /api/logs`，worker专用令牌 `GET /v1/logs`，helper现有私有socket `GET /v1/logs`。主应用聚合本地、已配置worker、已启用helper；指定单来源时只访问该来源，但响应保留三类来源可用性描述。
- 参数：`source=all|nas|collection-worker|engine-helper`（默认all）、`level=all|debug|info|warn|error`（默认all，精确级别）、`q`（UTF-8最多200字节、字面关键词大小写不敏感，搜索脱敏message/fields）、`traceId`（精确32小写hex、非全零）、`since`/`until`（可选RFC3339Nano，包含端点）、`limit`（默认100，1–200）。拒绝未知参数、重复参数、无效值和倒置时间。
- 最新优先，时间相同按来源与ID确定顺序；有更多匹配时truncated=true，用户缩小范围。前端可对返回的有界集合分页20条，必须明确最新条数而非完整历史。
- 对远端响应重新校验source/time/id/level/字段长度并脱敏，超限/错误来源、无效格式降级，不能仅信任同令牌上游。远端200未知协议不能冒充空成功。旧worker/helper没有日志路由时unsupported。

## Trace契约

- 浏览器每个API请求生成32小写hex traceId，放入X-Trace-ID请求头；服务中间件接受唯一合法非零32hex，否则重新生成。traceId只作关联，不作身份/鉴权/幂等键。
- 中间件在入口给请求头、响应头和context设置同一个traceId；所有成功/拒绝HTTP请求都记录完成日志（固定路由模板、方法、状态码、耗时；不存query/body/header原文）。异常有安全500记录；保留流式传输、Flusher和ResponseController，不能缓存媒体正文。
- JSON对象统一添加顶层`traceId`，成功与错误一致。媒体/文件/HTML/无正文响应只提供响应头；如遗留顶层数组则保持形状，在文档明确仅头承载。
- app→worker/helper受信任固定调用`Propagate`同一context traceId；不向任意第三方传播。关键请求业务日志使用InfoContext/WarnContext/ErrorContext；后台无请求的日志traceId可为空，不伪造关联。持久异步任务继续以原operation/task幂等身份关联，不能把新traceId替换业务ID。
- `web/src/api.ts`所有JSON和multipart请求带header，ApiError新增可选traceId，错误中文文案保持现有兼容。新查询界面可显示失败traceId。

## 前端

- 新增管理员“服务日志”导航（桌面+手机更多），ViewName=`logs`，独立按需组件`ServiceLogs.vue`，监控页提供进入日志入口。
- 类型`web/src/serviceLogs.ts`，使用`api<...>('/logs?...')`；来源/级别/时间预设（15分钟、1小时、24小时、保留全部）/自定义起止/关键词/traceId筛选，显式查询、重置、刷新；可选默认关闭的15秒自动刷新。
- 显示来源可用性、有限留存范围、截断、时间排序结果；展开安全字段，点击某行traceId填入筛选。20条本地分页，对最新200条范围说明明确。
- 请求12秒超时，单在途，筛选提交/卸载/会话变化取消并隔离旧响应；隐藏暂停、恢复当前筛选刷新。失败保留明确标记过期的数据。无HTML日志渲染、无localStorage持久化。
- 四宽度双主题、中文文字级别、长日志换行、44px目标。

## Ownership

- shared实现者：只拥有`internal/servicelog/**`，临时单测执行后清理，回报共享签名。
- backend实现者：app/collectionworker/enginehelper接入、路由/返回值/传播与关键请求context日志，其他既有文件最小改动，不修改shared或前端。
- frontend实现者：新日志组件/类型、App导航/ViewName/Icon/监控日志入口、api.ts trace支持，不修改后端。
- root：任务/spec/docs、长期集成/浏览器验证和最终构建记录。
