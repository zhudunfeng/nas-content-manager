package app

import (
	"sync"
	"time"
)

const (
	monitorCacheTTL          = 5 * time.Second  // 同一实例的监控采样最多每五秒执行一次，合并多个管理员的轮询。
	monitorRefreshSeconds    = 15               // 前端完成本轮读取后建议等待的自动刷新秒数。
	monitorWorkerTimeout     = 2 * time.Second  // 纯读取执行端能力的独立网络预算。
	monitorDatabaseTimeout   = time.Second      // 数据库健康与目录查询各自的短预算。
	monitorDownloadFreshness = 60 * time.Second // 下载器最近成功同步超过一分钟时不再标记为当前健康。
	monitorStorageLimit      = 64               // 每轮最多采集六十四处不同目录，避免无界文件系统查询。
	monitorWarningPercent    = 90.0             // 文件系统使用率达到百分之九十时提示容量紧张。
)

// monitorSnapshot 是管理员读取的真实采样快照，不包含连接凭据或任意服务地址。
type monitorSnapshot struct {
	CollectedAt         string           `json:"collectedAt"`         // 本轮采集结束的 UTC 时间，读取短缓存时不改写。
	StartedAt           string           `json:"startedAt"`           // 本应用实例开始运行的 UTC 时间。
	UptimeSeconds       int64            `json:"uptimeSeconds"`       // 采集时的应用实例运行秒数，不是宿主机开机时长。
	RefreshAfterSeconds int              `json:"refreshAfterSeconds"` // 建议下一轮自动读取的等待秒数。
	System              monitorSystem    `json:"system"`              // 当前运行环境观测到的资源。
	Services            []monitorService `json:"services"`            // 固定服务的状态，空列表保持数组。
	Storage             []monitorStorage `json:"storage"`             // 不相加的目录所在文件系统容量。
	Warnings            []string         `json:"warnings"`            // 局部采集失败或范围限制的中文解释。
}

// monitorSystem 区分环境资源、应用进程堆和无法采集的空值。
type monitorSystem struct {
	OS                   string   `json:"os"`                   // 当前进程运行的操作系统。
	Arch                 string   `json:"arch"`                 // 当前二进制架构。
	LogicalCPUs          int      `json:"logicalCpus"`          // Go 运行时可见逻辑核数，不等于容器 CPU 配额。
	CPUPercent           *float64 `json:"cpuPercent"`           // 两次有效 CPU 累计计数间的使用率，首次为 null。
	MemoryTotalBytes     *uint64  `json:"memoryTotalBytes"`     // 系统接口可见的物理内存总字节，未知为 null。
	MemoryUsedBytes      *uint64  `json:"memoryUsedBytes"`      // 系统总内存减当前可用内存，不是进程堆。
	MemoryAvailableBytes *uint64  `json:"memoryAvailableBytes"` // 系统接口报告的当前可用内存。
	ProcessHeapBytes     uint64   `json:"processHeapBytes"`     // Go 进程当前已分配堆字节，不等于进程 RSS。
	Goroutines           int      `json:"goroutines"`           // 采样时 Go 协程数量。
	Scope                string   `json:"scope"`                // 容器、进程与物理主机观测边界说明。
}

// monitorService 只使用固定身份和中文诊断，不透传上游原文。
type monitorService struct {
	ID            string `json:"id"`            // 固定服务标识。
	Name          string `json:"name"`          // 中文展示名称。
	State         string `json:"state"`         // healthy/warning/error/disabled/unknown/configured。
	Message       string `json:"message"`       // 对观测范围和失败原因的安全中文说明。
	ObservedAt    string `json:"observedAt"`    // 本项实际采样或读取后台快照的 UTC 时间。
	LastSuccessAt string `json:"lastSuccessAt"` // 已知最后成功时间，未验证成功则为空。
}

// monitorStorage 描述路径所在文件系统，不能将多条路径容量直接相加。
type monitorStorage struct {
	ID             string   `json:"id"`             // 当前配置目录的稳定身份，不是物理硬盘编号。
	Label          string   `json:"label"`          // 中文目录用途。
	Path           string   `json:"path"`           // 管理员可见的应用侧目录，不接受请求提供路径。
	Kind           string   `json:"kind"`           // data/media-root/library/download/upload。
	State          string   `json:"state"`          // healthy/warning/unknown。
	TotalBytes     *uint64  `json:"totalBytes"`     // 文件系统总字节，未知时为 null。
	UsedBytes      *uint64  `json:"usedBytes"`      // 总容量减真实空闲容量，不包含保留但未占用的块。
	AvailableBytes *uint64  `json:"availableBytes"` // 当前调用者可用字节，零值表示无可用空间。
	UsedPercent    *float64 `json:"usedPercent"`    // 真实已用占总容量的百分比。
	Message        string   `json:"message"`        // 中文状态和容量语义说明。
}

// monitorRuntime 仅为监控自身串行采集，不能在持有应用业务锁时等待网络。
type monitorRuntime struct {
	gateOnce sync.Once         // 只初始化一次采集门闩，使监控状态零值可用。
	gate     chan struct{}     // 串行保护短缓存、CPU计数及日志状态，排队请求可随上下文取消。
	cached   *monitorSnapshot  // 仅在完整结束且请求未取消后发布的只读快照。
	expires  time.Time         // 当前快照在本实例单调时钟上的过期点。
	cpu      monitorCPUCount   // 上次成功读取的系统 CPU 累计计数。
	previous map[string]string // 固定服务及目录的上轮状态，限制重复业务日志。
}

// monitorCPUCount 保存一次 CPU 累计时间，单位仅在同一平台内比较。
type monitorCPUCount struct {
	Total uint64 // 总 CPU 累计时间，不重复计算 guest 时间。
	Idle  uint64 // 空闲及平台定义的等待时间。
	Valid bool   // 当前计数是否来自一次成功采集。
}

// monitorRawSystem 是平台读取结果，失败指标与成功指标独立。
type monitorRawSystem struct {
	CPU             monitorCPUCount // 实际系统累计 CPU 时间。
	MemoryTotal     uint64          // 系统报告的物理内存总字节。
	MemoryAvailable uint64          // 系统报告的可用内存字节。
	MemoryValid     bool            // 总容量与可用容量是否均已成功核对。
}
