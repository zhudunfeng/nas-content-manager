package app

import (
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"sync"
	"time"
)

const (
	recordCleanupSettingsFile = "record-cleanup-settings.json" // 应用数据根中的清理配置文件。
	recordCleanupResultsFile  = "record-cleanup-results.json"  // 应用数据根中的最近清理结果文件。
	recordCleanupInitialRev   = "initial"                      // 尚未保存任何清理配置的版本。
	recordCleanupDaily        = -1                             // 每天执行；0 至 6 对应周日至周六。
	recordCleanupDefaultTime  = "03:00"                        // 新配置的每日默认执行时间。
	recordCleanupDefaultDays  = 30                             // 新配置的默认保留天数。
	recordCleanupMaxDays      = 3650                           // 可配置的最长保留期限。
)

// recordCleanupIDs 定义可配置的固定清理对象和响应顺序。
var recordCleanupIDs = [...]string{"jobs", "nas-logs", "collection"}

// recordCleanupTimePattern 限制输入为零填充的二十四小时制分钟。
var recordCleanupTimePattern = regexp.MustCompile(`^(?:[01][0-9]|2[0-3]):[0-5][0-9]$`)

// recordCleanupPolicy 描述一种记录的定时清理规则。
type recordCleanupPolicy struct {
	ID            string `json:"id"`            // 固定清理对象标识。
	Enabled       bool   `json:"enabled"`       // 是否按此规则调度。
	Weekday       int    `json:"weekday"`       // -1 为每天，0 至 6 对应周日至周六。
	Time          string `json:"time"`          // 服务时区中的 HH:mm 执行时间。
	RetentionDays int    `json:"retentionDays"` // 距开始时间多少个 24 小时以内的记录应保留。
}

// recordCleanupSettings 是私有配置与管理员写入共享的可编辑字段。
type recordCleanupSettings struct {
	Revision string                `json:"revision"` // 防止并发覆盖的配置版本。
	Policies []recordCleanupPolicy `json:"policies"` // 固定清理对象各一条规则。
}

// recordCleanupResult 保存每种清理最近一次执行的实际结果。
type recordCleanupResult struct {
	StartedAt  time.Time `json:"startedAt"`  // 清理开始时间，使用 UTC。
	FinishedAt time.Time `json:"finishedAt"` // 清理结束时间，使用 UTC。
	Removed    int64     `json:"removed"`    // 实际移除的任务、独立事件或去重日志记录数。
	Failed     int64     `json:"failed"`     // 未完成的记录或执行步骤数。
	Error      string    `json:"error"`      // 可公开的中文结果说明；成功时为空。
}

// recordCleanupPolicyView 把只读运行状态附加到可编辑规则。
type recordCleanupPolicyView struct {
	recordCleanupPolicy                      // 配置中当前生效的规则。
	NextRun             *time.Time           `json:"nextRun"` // 下次预计开始时间，含服务时区偏移；关闭时为空。
	LastRun             *recordCleanupResult `json:"lastRun"` // 最近已结束的执行；从未执行时为空。
}

// recordCleanupView 返回配置、服务时区与状态。
type recordCleanupView struct {
	Revision string                    `json:"revision"` // 保存时使用的当前配置版本。
	Timezone string                    `json:"timezone"` // 服务调度使用的时区说明。
	Policies []recordCleanupPolicyView `json:"policies"` // 固定顺序的规则和运行状态。
}

// recordCleanupState 把保存、计划领取与结果发布串行化，实际清理在锁外运行。
type recordCleanupState struct {
	mu       sync.Mutex                     // 保护配置、排程与最近结果。
	settings recordCleanupSettings          // 当前已生效的配置。
	next     map[string]time.Time           // 每种已启用规则尚未领取的下一次时间。
	last     map[string]recordCleanupResult // 每种规则最近一次已完成结果。
	running  map[string]bool                // 已经领取且未完成的清理规则。
	wake     chan struct{}                  // 合并配置变更，立即重新计算下一次等待。
}

// UnmarshalJSON 在请求和持久文件上使用同一套严格字段校验。
func (settings *recordCleanupSettings) UnmarshalJSON(data []byte) error {
	type wireSettings recordCleanupSettings
	if err := strictControlJSONShape(data, reflect.TypeFor[wireSettings]()); err != nil {
		return err
	}
	return json.Unmarshal(data, (*wireSettings)(settings))
}

// defaultRecordCleanup 生成默认关闭的规则，因此升级不会触发清理。
func defaultRecordCleanup() recordCleanupSettings {
	settings := recordCleanupSettings{Revision: recordCleanupInitialRev}
	for _, id := range recordCleanupIDs {
		settings.Policies = append(settings.Policies, recordCleanupPolicy{
			ID: id, Weekday: recordCleanupDaily, Time: recordCleanupDefaultTime, RetentionDays: recordCleanupDefaultDays,
		})
	}
	return settings
}

// normalizeRecordCleanup 校验完整固定目录和字段范围，再按目录顺序整理规则。
func normalizeRecordCleanup(settings *recordCleanupSettings) bool {
	if (settings.Revision != recordCleanupInitialRev && !validDownloadUUID(settings.Revision)) || len(settings.Policies) != len(recordCleanupIDs) {
		return false
	}
	byID := make(map[string]recordCleanupPolicy, len(recordCleanupIDs))
	for _, policy := range settings.Policies {
		if policy.Weekday < recordCleanupDaily || policy.Weekday > int(time.Saturday) || !recordCleanupTimePattern.MatchString(policy.Time) ||
			policy.RetentionDays < 1 || policy.RetentionDays > recordCleanupMaxDays {
			return false
		}
		byID[policy.ID] = policy
	}
	for i, id := range recordCleanupIDs {
		policy, ok := byID[id]
		if !ok {
			return false
		}
		settings.Policies[i] = policy
	}
	return true
}

// apply 更新下一次计划；未改变排程的规则保留原触发点。
func (state *recordCleanupState) apply(settings recordCleanupSettings, now time.Time) {
	for i, policy := range settings.Policies {
		if !policy.Enabled {
			delete(state.next, policy.ID)
			continue
		}
		if i < len(state.settings.Policies) {
			previous := state.settings.Policies[i]
			if previous.Enabled && previous.Time == policy.Time && previous.Weekday == policy.Weekday {
				continue
			}
		}
		state.next[policy.ID] = nextRecordCleanup(policy, now)
	}
	state.settings = settings
}

// view 构造独立响应快照，避免响应编码时仍占用设置锁。
func (state *recordCleanupState) view(now time.Time) recordCleanupView {
	timezone := now.Location().String()
	if timezone == "Local" {
		timezone = now.Format("MST (UTC-07:00)")
	}
	view := recordCleanupView{Revision: state.settings.Revision, Timezone: timezone, Policies: make([]recordCleanupPolicyView, 0, len(recordCleanupIDs))}
	for _, policy := range state.settings.Policies {
		entry := recordCleanupPolicyView{recordCleanupPolicy: policy}
		if due, ok := state.next[policy.ID]; ok && !due.IsZero() {
			entry.NextRun = &due
		}
		if result, ok := state.last[policy.ID]; ok {
			result.StartedAt = result.StartedAt.In(now.Location())
			result.FinishedAt = result.FinishedAt.In(now.Location())
			entry.LastRun = &result
		}
		view.Policies = append(view.Policies, entry)
	}
	return view
}

// loadRecordCleanup 在接收 HTTP 请求前读取设置，异常时默认停止所有计划。
func (a *App) loadRecordCleanup() {
	state := &a.recordCleanup
	state.next = make(map[string]time.Time, len(recordCleanupIDs))
	state.last = make(map[string]recordCleanupResult, len(recordCleanupIDs))
	state.wake = make(chan struct{}, 1)
	var settings recordCleanupSettings
	if err := readEngineJSON(a.config.DataDir, recordCleanupSettingsFile, &settings); err != nil || settings.Revision == recordCleanupInitialRev || !normalizeRecordCleanup(&settings) {
		if !errors.Is(err, os.ErrNotExist) {
			a.logger.Warn("定时清理配置读取失败，已停用所有清理计划")
		}
		settings = defaultRecordCleanup()
	}
	var last map[string]recordCleanupResult
	if err := readEngineJSON(a.config.DataDir, recordCleanupResultsFile, &last); err == nil {
		for _, id := range recordCleanupIDs {
			if result, ok := last[id]; ok && !result.StartedAt.IsZero() && !result.FinishedAt.Before(result.StartedAt) && result.Removed >= 0 && result.Failed >= 0 {
				state.last[id] = result
			}
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		a.logger.Warn("无法读取最近一次定时清理结果")
	}
	state.apply(settings, time.Now())
}

// getRecordCleanup 返回当前生效配置及运行状态。
func (a *App) getRecordCleanup(w http.ResponseWriter, _ *http.Request) {
	a.recordCleanup.mu.Lock()
	view := a.recordCleanup.view(time.Now())
	a.recordCleanup.mu.Unlock()
	respond(w, http.StatusOK, view)
}

// putRecordCleanup 按版本保存管理员配置，成功后唤醒原调度器。
func (a *App) putRecordCleanup(w http.ResponseWriter, r *http.Request) {
	var settings recordCleanupSettings
	if !decodeJSON(w, r, &settings) {
		return
	}
	if !normalizeRecordCleanup(&settings) {
		fail(w, http.StatusBadRequest, "请核对清理类别、星期、执行时间及保留天数")
		return
	}
	view, status, message := a.saveRecordCleanup(r, settings)
	if status != http.StatusOK {
		fail(w, status, message)
		return
	}
	respond(w, http.StatusOK, view)
}

// saveRecordCleanup 把版本核对、持久发布和运行配置切换置于同一临界区。
func (a *App) saveRecordCleanup(r *http.Request, settings recordCleanupSettings) (recordCleanupView, int, string) {
	state := &a.recordCleanup
	state.mu.Lock()
	defer state.mu.Unlock()
	if settings.Revision != state.settings.Revision {
		return recordCleanupView{}, http.StatusConflict, "定时清理配置已更新，请重新读取后保存"
	}
	if r.Context().Err() != nil {
		return recordCleanupView{}, http.StatusServiceUnavailable, "定时清理配置保存已中断"
	}
	revision, err := newDownloadUUID()
	if err != nil {
		return recordCleanupView{}, http.StatusServiceUnavailable, "无法生成定时清理配置版本"
	}
	settings.Revision = revision
	published, err := a.publishRecordCleanup(recordCleanupSettingsFile, settings)
	if !published {
		a.logger.WarnContext(r.Context(), "定时清理配置保存失败，原配置仍在生效")
		return recordCleanupView{}, http.StatusServiceUnavailable, "定时清理配置保存失败，请重试"
	}
	if err != nil {
		a.logger.WarnContext(r.Context(), "定时清理配置已发布，目录同步暂未确认")
	}
	now := time.Now()
	state.apply(settings, now)
	state.notify()
	a.logger.InfoContext(r.Context(), "定时清理配置已保存并生效", "revision", revision, "userId", currentUser(r).ID)
	return state.view(now), http.StatusOK, ""
}

// publishRecordCleanup 只替换固定名称的私有普通文件，拒绝重解析点及特殊文件。
func (a *App) publishRecordCleanup(name string, value any) (bool, error) {
	path := filepath.Join(a.config.DataDir, name)
	info, err := os.Lstat(path)
	if err == nil && (!info.Mode().IsRegular() || isSnapshotReparsePoint(info)) {
		return false, errors.New("定时清理文件不可安全替换")
	}
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return false, err
	}
	return publishPrivateJSON(path, value)
}
