package app

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"strings"
	"time"
)

// CapabilityHost 由拥有本机配置和生命周期的启动器实现，HTTP层不直接操作宿主进程。
type CapabilityHost interface {
	// CapabilitySettings 返回当前生效与最近保存的脱敏配置。
	CapabilitySettings(context.Context) (CapabilitySettings, error)
	// SaveCapabilitySettings 验证并持久保存设置，不在此方法内重启服务。
	SaveCapabilitySettings(context.Context, CapabilityUpdate) (CapabilitySettings, error)
	// ApplyCapabilitySettings 在响应发出后按原请求排队应用已保存设置。
	ApplyCapabilitySettings(context.Context, string) error
}

// CapabilitySettings 是管理员可见的脱敏配置、实际运行状态和保存修订。
type CapabilitySettings struct {
	Revision       string            `json:"revision"`       // 保存配置的并发修订；过期表单不能覆盖较新设置。
	Mode           string            `json:"mode"`           // native表示桌面原生配置所有者，external表示外部部署所有者。
	Editable       bool              `json:"editable"`       // 当前入口是否拥有配置写入与激活权限。
	Message        string            `json:"message"`        // 当前运行方式及生效边界的中文说明。
	RestartPending bool              `json:"restartPending"` // 已保存设置是否尚未在当前进程载入。
	Fields         []CapabilityField `json:"fields"`         // 固定允许的参数；秘密值始终为空。
	States         []CapabilityState `json:"states"`         // 当前实际配置的独立能力与诊断结果。
}

// CapabilityField 描述一个固定参数以及保存值、实际值和上层覆盖来源。
type CapabilityField struct {
	Key         string   `json:"key"`         // 固定配置标识，不接受任意环境变量名。
	Label       string   `json:"label"`       // 中文参数名称。
	Group       string   `json:"group"`       // collection、bt、search或worker界面分组。
	Type        string   `json:"type"`        // text、secret或select输入类型。
	Description string   `json:"description"` // 每个参数的中文用途、默认值和适用范围。
	Value       string   `json:"value"`       // 当前运行值；秘密始终为空。
	SavedValue  string   `json:"savedValue"`  // 最近保存的期望值；秘密始终为空。
	Configured  bool     `json:"configured"`  // 当前实际配置是否存在该值，秘密仅公开存在性。
	Source      string   `json:"source"`      // process、dotenv、saved、default、cli或deployment。
	Overridden  bool     `json:"overridden"`  // 保存值是否受到更高优先级来源覆盖。
	Options     []string `json:"options"`     // select固定选项；其他类型输出空数组。
}

// CapabilityState 不把配置存在、进程启动或依赖安装当作可用证明。
type CapabilityState struct {
	Kind   string `json:"kind"`   // jmcomic、uav、download、search、rss或external。
	Name   string `json:"name"`   // 中文能力名称。
	State  string `json:"state"`  // disabled、configured、ready、unavailable、preparing等真实阶段。
	Reason string `json:"reason"` // 不含秘密、地址或内部路径的中文诊断。
}

// CapabilityUpdate 以固定字段补丁保存设置，应用必须由用户明确选择。
type CapabilityUpdate struct {
	Revision  string            `json:"revision"`  // 读取页面时的保存修订。
	RequestID string            `json:"requestId"` // 客户端UUID幂等键，重试必须保留原值和完整意图。
	Values    map[string]string `json:"values"`    // 固定键的补丁；秘密空值表示保留原值。
	Apply     bool              `json:"apply"`     // true明确授权串行重启，false仅保存。
}

// CapabilityError 让启动器传递有限中文业务错误和明确HTTP状态。
type CapabilityError struct {
	Status  int    // 受限业务失败对应的HTTP状态。
	Message string // 可直接显示的脱敏中文诊断。
}

// Error 返回已脱敏的配置业务诊断。
func (e *CapabilityError) Error() string { return e.Message }

// CapabilityFields 返回前后端共用的固定参数说明，不携带实际值或秘密。
func CapabilityFields() []CapabilityField {
	fields := []CapabilityField{
		{Key: "collectionMode", Label: "资源获取方式", Group: "collection", Type: "select", Description: "「未启用」停用桌面管理的获取执行端。「由栖库管理」由原生桌面准备并运行漫画和视频插件。「连接已有服务」使用下方的外接地址、令牌与只读映射。", Options: []string{"disabled", "managed", "external"}},
		{Key: "comicEnabled", Label: "漫画插件", Group: "collection", Type: "select", Description: "仅在「由栖库管理」时生效。自动检测按随包依赖判断。明确启用允许准备 JMComic 的固定依赖。关闭后，托管执行端不提供 JMComic 搜索和获取。", Options: []string{"auto", "true", "false"}},
		{Key: "videoEnabled", Label: "视频插件", Group: "collection", Type: "select", Description: "仅在「由栖库管理」时生效。自动检测按随包依赖判断。明确启用允许准备 UAV 的固定依赖。关闭后，托管执行端不提供 UAV 搜索和获取。", Options: []string{"auto", "true", "false"}},
		{Key: "downloadMode", Label: "BT下载方式", Group: "bt", Type: "select", Description: "「未启用」关闭栖库的 BT 任务协调。「连接已有服务」让栖库向已有 qBittorrent 提交任务并读取进度。原生入口不会安装或接管该服务。", Options: []string{"disabled", "external"}},
		{Key: "downloadRoot", Label: "专用下载根", Group: "bt", Type: "text", Description: "栖库用于 BT 暂存和发布的实际磁盘目录。使用已存在且与应用数据、普通媒体目录分离的绝对路径，只有 complete 内已发布的文件可按此入口入库。"},
		{Key: "downloadEngineRoot", Label: "下载器看到的目录", Group: "bt", Type: "text", Description: "填 qBittorrent 看到的同一下载根路径。两端路径名称可不同，但须映射到同一目录，否则可能找不到已下载文件。留空沿用「专用下载根」。"},
		{Key: "qbURL", Label: "qBittorrent地址", Group: "bt", Type: "text", Description: "决定 BT 任务提交和状态读取连接哪个 qBittorrent。填 WebUI 的 HTTP(S) 基地址，省略凭据、查询和片段。更换地址时需重新输入密码。"},
		{Key: "qbUsername", Label: "qBittorrent用户名", Group: "bt", Type: "text", Description: "栖库用这个账号登录 qBittorrent WebUI。账号不匹配会导致 BT 连接失败。更换账号时需同时重新输入密码。"},
		{Key: "qbPassword", Label: "qBittorrent密码", Group: "bt", Type: "secret", Description: "用于 qBittorrent WebUI 登录。地址和账号未变时，留空保留原密码。输入时保留实际空格，保存后仅显示配置状态。"},
		{Key: "searchMode", Label: "BT搜索方式", Group: "search", Type: "select", Description: "「未启用」停用 BT 索引搜索。「连接已有服务」通过 Jackett 或 Prowlarr 的 Torznab 来源找种子。提交下载另由「BT下载方式」控制。", Options: []string{"disabled", "external"}},
		{Key: "sourceName", Label: "索引来源名称", Group: "search", Type: "text", Description: "修改后会改变普通单源在 BT 搜索中的来源显示名，最多 80 个字符。搜索请求的目标由「Torznab接口地址」决定。"},
		{Key: "sourceURL", Label: "Torznab接口地址", Group: "search", Type: "text", Description: "决定普通单源向哪个索引查询。填完整 HTTP(S) Torznab API 端点，省略查询、API 密钥和内嵌凭据。更换地址时需重输密钥。"},
		{Key: "sourceAPIKey", Label: "Torznab API密钥", Group: "search", Type: "secret", Description: "用于鉴权普通单源的 Torznab 查询。密钥不匹配时查询可能失败。地址未变时可留空保留原密钥，保存后仅显示配置状态。"},
		{Key: "searchSourcesFile", Label: "高级来源文件", Group: "search", Type: "text", Description: "填主服务可读取的私密 JSON 文件绝对路径，支持 1–8 个索引。文件生效后，BT 搜索按该文件选取来源，优先于普通单源。"},
		{Key: "workerURL", Label: "外接执行端地址", Group: "worker", Type: "text", Description: "「连接已有服务」时用于发送搜索、预览和获取请求。填外接执行端的 HTTP(S) 基地址。更换地址时需重输令牌。"},
		{Key: "workerToken", Label: "外接执行端令牌", Group: "worker", Type: "secret", Description: "用于外接执行端鉴权，至少 24 字节。地址未变时可留空保留原令牌。令牌不匹配时，主服务无法使用该执行端。"},
		{Key: "workerReadRoot", Label: "外接产物只读映射", Group: "worker", Type: "text", Description: "填执行端数据根在主服务一侧的绝对只读映射。连接通过后，目录映射仍需通过检测，栖库才可从对应位置读取产物并入库。"},
		{Key: "workerAllowHTTP", Label: "允许内网HTTP", Group: "worker", Type: "select", Description: "默认关闭，外接执行端使用 HTTPS。打开后仅允许受限内网地址使用 HTTP，公网仍须使用 HTTPS。HTTP 连接不会加密传输内容。", Options: []string{"false", "true"}},
	}
	for index := range fields {
		if fields[index].Options == nil {
			fields[index].Options = []string{}
		}
		fields[index].Source = "default"
	}
	return fields
}

// capabilityRoutes 注册已有管理员鉴权边界下的统一能力接口。
func (a *App) capabilityRoutes(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/capabilities", a.auth(a.getCapabilities))
	mux.HandleFunc("PUT /api/capabilities", a.auth(a.putCapabilities))
	mux.HandleFunc("POST /api/capabilities/check", a.auth(a.checkCapabilities))
}

// capabilitySnapshot 只读取已载入配置和内存状态，GET不会探测、安装或重启。
func (a *App) capabilitySnapshot(ctx context.Context) (CapabilitySettings, error) {
	settings := CapabilitySettings{Revision: "deployment", Mode: "external", Editable: false, Message: "下方宿主配置由 CLI 或容器部署管理。修改部署配置后重启服务，便可在这里查看生效值和检测结果。", Fields: CapabilityFields(), States: []CapabilityState{}}
	if a.capabilityHost != nil {
		var err error
		settings, err = a.capabilityHost.CapabilitySettings(ctx)
		if err != nil {
			return settings, err
		}
	} else {
		values := map[string]string{"downloadMode": a.config.Downloads.Mode, "downloadRoot": a.config.Downloads.Root, "downloadEngineRoot": a.config.Downloads.EngineRoot, "qbURL": a.config.Downloads.URL, "qbUsername": a.config.Downloads.Username, "searchMode": a.config.TorrentSearch.Mode, "searchSourcesFile": a.config.TorrentSearch.SourcesFile, "workerURL": a.config.Collection.WorkerURL, "workerReadRoot": a.config.Collection.ReadRoot}
		for index := range settings.Fields {
			field := &settings.Fields[index]
			field.Source = "deployment"
			field.Value = values[field.Key]
			field.SavedValue = field.Value
			field.Configured = field.Value != ""
			if field.Key == "qbPassword" {
				field.Configured = a.config.Downloads.PasswordFile != ""
			}
			if field.Key == "workerToken" {
				field.Configured = a.config.Collection.TokenFile != ""
			}
		}
	}
	if settings.States == nil {
		settings.States = []CapabilityState{}
	}
	// 当前值以共享核心的不可变配置为准，磁盘上的后续手动修改不能冒充已经生效。
	actual := map[string]string{"downloadMode": a.config.Downloads.Mode, "downloadRoot": a.config.Downloads.Root, "downloadEngineRoot": a.config.Downloads.EngineRoot, "qbURL": a.config.Downloads.URL, "qbUsername": a.config.Downloads.Username, "searchMode": a.config.TorrentSearch.Mode}
	for index := range settings.Fields {
		field := &settings.Fields[index]
		if value, present := actual[field.Key]; present {
			field.Value = value
		}
		if field.Key == "qbPassword" {
			field.Configured = a.config.Downloads.PasswordFile != ""
		}
		if field.Key == "searchSourcesFile" && field.Source != "saved" {
			field.Value = a.config.TorrentSearch.SourcesFile
		}
	}
	if a.downloads != nil {
		s := a.downloads.connectionStatus()
		settings.States = append(settings.States, CapabilityState{Kind: "download", Name: "BT下载", State: s.State, Reason: s.Error})
	}
	search, _ := a.torrentSearch.snapshotConfig()
	state, reason := "disabled", "未启用BT搜索"
	if search.Enabled {
		state, reason = "configured", "已载入索引来源；连接需单独检测"
	}
	settings.States = append(settings.States, CapabilityState{Kind: "search", Name: "BT搜索", State: state, Reason: reason})
	settings.States = append(settings.States, a.capabilitySourceStates(ctx)...)
	if a.capabilityHost == nil {
		for _, plugin := range []CapabilityState{{Kind: "jmcomic", Name: "漫画"}, {Kind: "uav", Name: "视频"}} {
			plugin.State = "disabled"
			plugin.Reason = "未配置获取执行端"
			if a.config.Collection.WorkerURL != "" {
				plugin.State = "configured"
				plugin.Reason = "已配置执行端；本地依赖与目录映射需单独检测"
			}
			settings.States = append(settings.States, plugin)
		}
	}
	return settings, nil
}

// capabilitySourceStates 聚合持久来源的最后诊断，不在读取页面时连接站点。
func (a *App) capabilitySourceStates(ctx context.Context) []CapabilityState {
	states := []CapabilityState{{Kind: "rss", Name: "RSS订阅", State: "disabled", Reason: "尚未启用RSS来源；内置订阅协调器已提供"}, {Kind: "external", Name: "外部服务", State: "disabled", Reason: "尚未启用外部服务来源，可在资源获取页面配置"}}
	sources, err := a.collectionSources(ctx)
	if err != nil {
		for index := range states {
			states[index].State = "unavailable"
			states[index].Reason = "来源状态读取失败，请刷新后重试"
		}
		return states
	}
	for _, source := range sources {
		if !source.Enabled {
			continue
		}
		index := -1
		if source.Kind == "rss" {
			index = 0
		} else if source.Kind == "external" {
			index = 1
		}
		if index < 0 {
			continue
		}
		state := &states[index]
		if source.LastError != "" {
			state.State = "unavailable"
			state.Reason = "至少一个已启用来源最近检测或执行失败，请在来源页面处理"
		} else if state.State != "unavailable" {
			state.State = "configured"
			state.Reason = "已启用来源；连接状态和授权在来源页面分别管理"
			if source.LastSuccessAt != "" {
				state.Reason = "来源已有成功记录；当前网络可达性仍需按来源检测"
			}
		}
	}
	return states
}

// capabilityFailure 将宿主业务失败映射为脱敏且稳定的HTTP错误。
func capabilityFailure(w http.ResponseWriter, err error) {
	var problem *CapabilityError
	if errors.As(err, &problem) {
		fail(w, problem.Status, problem.Message)
		return
	}
	fail(w, 500, "能力配置读取或保存失败，请检查本机配置权限与日志")
}

// getCapabilities 返回当前配置与能力快照。
func (a *App) getCapabilities(w http.ResponseWriter, r *http.Request) {
	settings, err := a.capabilitySnapshot(r.Context())
	if err != nil {
		capabilityFailure(w, err)
		return
	}
	respond(w, 200, settings)
}

// putCapabilities 严格读取固定补丁，保存成功后按明确授权排队激活。
func (a *App) putCapabilities(w http.ResponseWriter, r *http.Request) {
	if a.capabilityHost == nil {
		fail(w, 409, "当前部署入口不拥有宿主配置，请通过部署文件修改后重启")
		return
	}
	var raw struct {
		Revision  string          `json:"revision"`  // 编辑依据的保存修订。
		RequestID string          `json:"requestId"` // 本次配置操作的幂等UUID。
		Values    json.RawMessage `json:"values"`    // 待严格解析的固定键补丁。
		Apply     bool            `json:"apply"`     // 是否明确授权应用并重启。
	}
	if !decodeFamilyJSON(w, r, &raw, "revision", "requestId", "values", "apply") {
		return
	}
	input := CapabilityUpdate{Revision: raw.Revision, RequestID: raw.RequestID, Apply: raw.Apply, Values: map[string]string{}}
	decoder := json.NewDecoder(strings.NewReader(string(raw.Values)))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		fail(w, 400, "能力参数必须为固定键的文本对象")
		return
	}
	for decoder.More() {
		token, err = decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok {
			fail(w, 400, "能力参数字段无效")
			return
		}
		if _, seen := input.Values[key]; seen {
			fail(w, 400, "能力参数不能重复")
			return
		}
		var rawValue json.RawMessage
		var value string
		if decoder.Decode(&rawValue) != nil || strings.TrimSpace(string(rawValue)) == "null" || json.Unmarshal(rawValue, &value) != nil {
			fail(w, 400, "能力参数必须为文本且不能为null")
			return
		}
		input.Values[key] = value
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		fail(w, 400, "能力参数格式无效")
		return
	}
	if _, err = decoder.Token(); err != io.EOF {
		fail(w, 400, "能力参数格式无效")
		return
	}
	if !validDownloadRequestID(input.RequestID) || input.Revision == "" || len(input.Values) > len(CapabilityFields()) {
		fail(w, 400, "能力配置修订、请求编号或参数数量无效")
		return
	}
	if _, err = a.capabilityHost.SaveCapabilitySettings(r.Context(), input); err != nil {
		capabilityFailure(w, err)
		return
	}
	settings, err := a.capabilitySnapshot(r.Context())
	if err != nil {
		capabilityFailure(w, err)
		return
	}
	respond(w, 200, settings)
	if input.Apply {
		if err = http.NewResponseController(w).Flush(); err != nil {
			return
		}
		if err = a.capabilityHost.ApplyCapabilitySettings(context.WithoutCancel(r.Context()), input.RequestID); err != nil {
			a.logger.WarnContext(r.Context(), "能力设置已保存但尚未应用，请刷新后重试")
		}
	}
}

// checkCapabilities 仅检测当前已生效连接，不安装依赖或应用已保存的待重启设置。
func (a *App) checkCapabilities(w http.ResponseWriter, r *http.Request) {
	var input struct{}
	if !decodeJSON(w, r, &input) {
		return
	}
	settings, err := a.capabilitySnapshot(r.Context())
	if err != nil {
		capabilityFailure(w, err)
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 35*time.Second)
	defer cancel()
	if a.config.Collection.WorkerURL != "" {
		caps, checkErr := a.collectionWorkerReady(ctx)
		for _, kind := range []string{"jmcomic", "uav"} {
			state, reason := "unavailable", "执行端连接或目录映射检测失败"
			if checkErr == nil {
				reason = "执行端未提供此插件"
				for _, capability := range caps.Capabilities {
					if capability.Kind == kind {
						reason = collectionWorkerMessageDiagnostic(capability.Reason, "本地依赖未就绪")
						if capability.Available {
							state = "ready"
							reason = "执行端、目录映射和本地依赖通过检测；站点可达性在实际请求时验证"
						}
					}
				}
			}
			replaceCapabilityState(&settings, kind, state, reason)
		}
	}
	if a.downloads != nil && a.downloads.connectionStatus().Enabled && a.downloads.engine != nil {
		status, probeErr := a.downloads.engine.probe(ctx)
		if probeErr != nil {
			replaceCapabilityState(&settings, "download", "unavailable", "下载器连接或认证检测失败")
		} else {
			replaceCapabilityState(&settings, "download", status.State, "下载器连接和版本检测通过")
		}
	}
	search, _ := a.torrentSearch.snapshotConfig()
	if search.Enabled {
		state, reason := "ready", "全部索引来源连接检测通过"
		for _, source := range search.Sources {
			if _, _, queryErr := a.torrentSearch.querySource(ctx, source, "nas-capability-check", ""); queryErr != nil {
				state, reason = "unavailable", "至少一个索引来源连接、认证或响应检测失败"
				break
			}
		}
		replaceCapabilityState(&settings, "search", state, reason)
	}
	a.logger.InfoContext(r.Context(), "管理员完成能力连接检测", "获取方式", settings.Mode)
	respond(w, 200, settings)
}

// replaceCapabilityState 替换已有能力诊断并保留其他独立状态。
func replaceCapabilityState(settings *CapabilitySettings, kind string, state string, reason string) {
	for index := range settings.States {
		if settings.States[index].Kind == kind {
			settings.States[index].State = state
			settings.States[index].Reason = reason
			return
		}
	}
	settings.States = append(settings.States, CapabilityState{Kind: kind, Name: kind, State: state, Reason: reason})
}
