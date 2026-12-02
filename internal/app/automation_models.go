package app

import (
	"sync"
)

// automationManager 只协调既有任务的发现和异常投影，不执行第二套下载流程。
type automationManager struct {
	mu              sync.Mutex    // 串行化映射、偏好和异常投影的短控制操作。
	wake            chan struct{} // 合并显式发现唤醒。
	lastRefreshedAt string        // 最后一次完整异常投影时间。
	stale           bool          // 最近一次投影是否失败。
}

// TargetPreference 保存账号在一个来源、模式和类型上的最后有效目标。
type TargetPreference struct {
	SourceID      string `json:"sourceId"`      // 来源编号，bt表示直接添加下载。
	Mode          string `json:"mode"`          // register、copy、acquire或bt。
	ContentType   string `json:"contentType"`   // 五种既有媒体类型。
	CreateLibrary bool   `json:"createLibrary"` // 仅在尚未绑定库时授权首次建库。
	LibraryID     int64  `json:"libraryId"`     // 保留删除后的原编号，禁止静默转为建库。
	Revision      int64  `json:"revision"`      // 偏好的乐观并发修订。
	Valid         bool   `json:"valid"`         // 当前来源根和目标是否仍兼容。
	Reason        string `json:"reason"`        // 无效原因的安全中文说明。
	UpdatedAt     string `json:"updatedAt"`     // 最后一次新意图接受或显式保存时间。
}

// targetPreferenceInput 限定可公开保存的完整目标意图。
type targetPreferenceInput struct {
	SourceID      string `json:"sourceId"`            // 真实来源或保留bt键。
	Mode          string `json:"mode"`                // 服务端核验的获取模式。
	ContentType   string `json:"contentType"`         // 目标媒体类型。
	CreateLibrary bool   `json:"createLibrary"`       // 明确的首次建库授权。
	LibraryID     int64  `json:"libraryId"`           // 已有库编号，零表示尚未绑定。
	Revision      int64  `json:"revision"`            // 首次保存为零，编辑携带原修订。
	PreviewID     string `json:"previewId,omitempty"` // 可选具体预览，校验实际输出路径。
}

// AttentionAction 指向既有管理流程，不携带通用执行命令。
type AttentionAction struct {
	Kind     string `json:"kind"`     // download、collection、job、source、mapping或capabilities。
	Label    string `json:"label"`    // 中文操作说明。
	EntityID string `json:"entityId"` // 权威实体编号。
	Revision int64  `json:"revision"` // 当前实体修订，实际操作仍需重新读取。
}

// AttentionItem 是去重持久化的异常事实，知悉不代表修复。
type AttentionItem struct {
	ID           string            `json:"id"`           // 稳定实体与原因摘要。
	EntityKind   string            `json:"entityKind"`   // 关联实体种类。
	EntityID     string            `json:"entityId"`     // 关联实体编号。
	CauseCode    string            `json:"causeCode"`    // 固定问题原因代码。
	State        string            `json:"state"`        // open或resolved。
	Acknowledged bool              `json:"acknowledged"` // 管理员共享的已知悉标记。
	Revision     int64             `json:"revision"`     // 事实或知悉状态变更修订。
	Message      string            `json:"message"`      // 不包含来源秘密的中文说明。
	FirstSeenAt  string            `json:"firstSeenAt"`  // 首次观察时间。
	LastSeenAt   string            `json:"lastSeenAt"`   // 最近事实变化或恢复时间。
	ResolvedAt   string            `json:"resolvedAt"`   // 事实消失时的解决时间。
	Actions      []AttentionAction `json:"actions"`      // 可用的原流程入口。
}

// ImportMappingInput 是明确授权的外部成品目录及目标配置。
type ImportMappingInput struct {
	SourceID        string `json:"sourceId"`        // 现有external来源编号。
	RootID          string `json:"rootId"`          // 已授权media-N根编号。
	Path            string `json:"path"`            // 所选根内的完成目录相对路径。
	ContentType     string `json:"contentType"`     // 自动登记的媒体类型。
	CreateLibrary   bool   `json:"createLibrary"`   // 明确允许首次建立目标库。
	LibraryID       int64  `json:"libraryId"`       // 已有目标库编号。
	Enabled         bool   `json:"enabled"`         // 是否持续发现成品。
	StableSeconds   int    `json:"stableSeconds"`   // 两次成功观察间的最小稳定秒数，5至86400。
	IncludeExisting bool   `json:"includeExisting"` // 首次完整扫描是否也导入已有文件。
	Revision        int64  `json:"revision"`        // 创建为零，编辑为当前版本。
}

// ImportMapping 公开发现状态，实际入库结果仍由关联收集任务判定。
type ImportMapping struct {
	ImportMappingInput        // 已保存的显式授权。
	ID                 string `json:"id"`             // 映射编号。
	SourceRevision     int64  `json:"sourceRevision"` // 确认时的来源版本。
	State              string `json:"state"`          // disabled、watching、stabilizing或blocked。
	LastSuccessAt      string `json:"lastSuccessAt"`  // 最近完整成功发现时间。
	LastError          string `json:"lastError"`      // 安全中文阻塞原因。
	NextRunAt          string `json:"nextRunAt"`      // 下次发现时间。
	PendingCount       int    `json:"pendingCount"`   // 等待稳定或接受的单元数。
	AcceptedCount      int    `json:"acceptedCount"`  // 已关联持久任务的单元数。
	UpdatedAt          string `json:"updatedAt"`      // 配置或发现状态更新时间。
}

// importMappingRecord 固定授权时的真实路径，根编号重排后必须重新确认。
type importMappingRecord struct {
	ImportMapping           // 可公开的映射。
	RootSignature    string `json:"-"`               // 授权根和完成目录的规范化签名。
	Directory        string `json:"-"`               // 授权时的规范化完成目录。
	BaselineComplete bool   `json:"-"`               // 首次完整发现是否已建立基线。
	AuthorizationID  string `json:"authorizationId"` // 每次显式保存生成的新授权身份，仅保存在内部快照。
}
