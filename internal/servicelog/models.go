// Package servicelog 为固定受控服务提供脱敏、有界日志查询和请求追踪。
package servicelog

import "time"

const (
	TraceHeader     = "X-Trace-ID" // 请求与响应统一使用的追踪头，不作为身份凭据。
	retainedLimit   = 2000         // 单服务内存中最多保留的日志条数。
	messageLimit    = 1024         // 单条安全消息的最大UTF-8字节数。
	fieldLimit      = 12           // 单条日志最多保留的属性数量。
	fieldValueLimit = 160          // 单项安全属性最大UTF-8字节数。
	entryLimit      = 4096         // 单条日志编码后的最大字节数。
	journalLimit    = 4 << 20      // 当前文件及一个轮转文件各自的最大字节数。
	MaxQueryLimit   = 200          // 单次查询最多返回的日志条数。
)

// Entry 仅保存受控服务已经脱敏的结构化日志。
type Entry struct {
	ID      string            `json:"id"`      // 本条日志的随机稳定身份。
	Time    string            `json:"time"`    // 实际记录发生的UTC时间。
	Source  string            `json:"source"`  // 固定服务来源。
	Level   string            `json:"level"`   // debug、info、warn或error。
	Message string            `json:"message"` // 有界且脱敏的中文业务消息。
	TraceID string            `json:"traceId"` // 请求追踪标识，独立后台事件可为空。
	Fields  map[string]string `json:"fields"`  // 有限安全标量属性。
}

// Source 说明固定日志来源的可用性与实际留存窗口。
type Source struct {
	ID       string `json:"id"`       // 固定来源标识。
	Name     string `json:"name"`     // 中文来源名称。
	State    string `json:"state"`    // ready、memory-only、disabled、unavailable或unsupported。
	Message  string `json:"message"`  // 可用性与历史范围的安全中文说明。
	Retained int    `json:"retained"` // 当前保留的记录总数，不是筛选匹配数。
	OldestAt string `json:"oldestAt"` // 当前可查询记录的最早UTC时间，空集合为空。
}

// Result 是固定日志接口的有界快照，数组永不编码为null。
type Result struct {
	Entries     []Entry  `json:"entries"`     // 按时间最新优先排列的匹配日志。
	Sources     []Source `json:"sources"`     // 来源可用性及留存范围。
	Truncated   bool     `json:"truncated"`   // 仍有匹配记录未包含在有界结果中。
	CollectedAt string   `json:"collectedAt"` // 本次查询结束的UTC时间。
}

// Query 定义只读筛选，不接收路径、命令或任意目标地址。
type Query struct {
	Source        string           // all或固定服务来源。
	Level         string           // all或精确日志级别。
	Keyword       string           // 最多200字节的字面大小写不敏感关键词。
	TraceID       string           // 精确规范追踪标识。
	Since         time.Time        // 包含该起始时间，零值表示未设置。
	Until         time.Time        // 包含该结束时间，零值表示未设置。
	Limit         int              // 返回条数，默认100，最大200。
	RequestPolicy RequestLogPolicy // 服务端对历史成功访问日志应用的规则，不接收公开查询参数。
}

// sourceName 返回固定中文服务名称，未知来源不导出调用方原文。
func sourceName(source string) string {
	switch source {
	case "nas":
		return "栖库主服务"
	case "collection-worker":
		return "资源采集执行端"
	case "engine-helper":
		return "引擎部署助手"
	default:
		return "未知来源"
	}
}

// validSource 限制可接入日志的三个受控服务。
func validSource(source string) bool {
	return source == "nas" || source == "collection-worker" || source == "engine-helper"
}

// validLevel 判断日志级别是否属于固定查询协议。
func validLevel(level string) bool {
	return level == "debug" || level == "info" || level == "warn" || level == "error"
}
