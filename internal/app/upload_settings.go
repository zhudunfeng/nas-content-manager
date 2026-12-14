package app

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"reflect"
)

// uploadSettingsView 返回已保存的开关、图片预算及当前上传存储实际可用性。
type uploadSettingsView struct {
	Revision       string `json:"revision"`       // 设置的乐观并发版本。
	Enabled        bool   `json:"enabled"`        // 管理员选择的启用状态。
	MaxImagePixels int64  `json:"maxImagePixels"` // 本地上传图片正文的最大像素数。
	Available      bool   `json:"available"`      // 实际通过存储安全检查后是否允许上传。
	Reason         string `json:"reason"`         // 安全的中文状态说明，不返回服务器路径。
	Source         string `json:"source"`         // saved、deployment或default配置来源。
}

// uploadSettingsInput 仅允许修改应用级开关和图片像素预算，不开放部署路径或其他部署预算。
type uploadSettingsInput struct {
	Revision       string `json:"revision"`                 // 用户编辑时读取到的版本。
	RequestID      string `json:"requestId"`                // 未确认结果时重复使用的请求编号。
	Enabled        bool   `json:"enabled"`                  // 本次要求保存的启用状态。
	MaxImagePixels *int64 `json:"maxImagePixels,omitempty"` // 本次要求保存的图片像素预算，旧客户端省略时保留原值。
}

// uploadSettingsReceipt 将有限幂等记录绑定到真实管理员与完整原请求。
type uploadSettingsReceipt struct {
	Owner int64               `json:"owner"` // 原请求真实管理员编号。
	Input uploadSettingsInput `json:"input"` // 完整冻结意图。
}

// uploadSettingsState 与数据目录租约一同保护应用偏好及最近32次保存回执。
type uploadSettingsState struct {
	Version        int                     `json:"version"`                  // 持久文件格式版本。
	Revision       string                  `json:"revision"`                 // 最新设置版本。
	Enabled        bool                    `json:"enabled"`                  // 已保存的上传启用偏好。
	MaxImagePixels int64                   `json:"maxImagePixels,omitempty"` // 已保存的图片正文像素预算。
	Receipts       []uploadSettingsReceipt `json:"receipts"`                 // 有限幂等回执，按接受顺序排列。
}

// loadSettings 在HTTP与后台启动前读取严格有界设置，损坏时保留文件并关闭上传。
func (m *uploadManager) loadSettings() {
	m.reason.Store("")
	m.settings = uploadSettingsState{Version: 1, Revision: "initial", Enabled: m.app.config.Uploads.Enabled, MaxImagePixels: defaultUploadMaxImagePixels, Receipts: []uploadSettingsReceipt{}}
	root, err := os.OpenRoot(m.app.config.DataDir)
	if err != nil {
		m.settingsErr = "无法读取本地上传设置，请检查应用数据目录"
	} else {
		defer root.Close()
		info, statErr := root.Lstat("upload-settings.json")
		if statErr == nil {
			if !info.Mode().IsRegular() || isSnapshotReparsePoint(info) || info.Size() > 16<<10 {
				err = fmt.Errorf("设置文件格式无效")
			} else {
				var file *os.File
				file, err = root.Open("upload-settings.json")
				if err == nil {
					var data []byte
					if err = backupCheckSingleLink(file); err == nil {
						data, err = io.ReadAll(io.LimitReader(file, (16<<10)+1))
					}
					file.Close()
					var state uploadSettingsState
					if err == nil && len(data) <= 16<<10 && uploadJSONShape(data, reflect.TypeOf(state)) == nil && json.Unmarshal(data, &state) == nil && validUploadSettings(state) {
						// 旧设置文件未记录像素预算时沿用现有8000万默认值。
						if state.MaxImagePixels == 0 {
							state.MaxImagePixels = defaultUploadMaxImagePixels
						}
						m.settings, m.saved = state, true
					} else {
						err = fmt.Errorf("设置文件内容无效")
					}
				}
			}
		} else if !os.IsNotExist(statErr) {
			err = statErr
		}
		if err != nil {
			m.settingsErr = "本地上传设置不可读或已损坏，请检查应用数据目录"
		}
	}
	if m.settingsErr != "" {
		m.settings.Enabled = false
		m.reason.Store(m.settingsErr)
		m.app.logger.Warn("本地上传设置加载失败，已停止写入", "reason", m.settingsErr)
	}
	m.enabled.Store(m.settings.Enabled)
	m.maxImagePixels.Store(m.settings.MaxImagePixels)
}

// validUploadSettings 核验版本、请求身份和有界回执，拒绝含糊的旧文件。
func validUploadSettings(state uploadSettingsState) bool {
	if state.Version != 1 || !validDownloadUUID(state.Revision) || state.MaxImagePixels != 0 && !validUploadMaxImagePixels(state.MaxImagePixels) || len(state.Receipts) > 32 || len(state.Receipts) == 0 {
		return false
	}
	seen := make(map[string]bool, len(state.Receipts))
	for _, receipt := range state.Receipts {
		if receipt.Owner <= 0 || !validDownloadUUID(receipt.Input.RequestID) || receipt.Input.Revision != "initial" && !validDownloadUUID(receipt.Input.Revision) || receipt.Input.MaxImagePixels != nil && !validUploadMaxImagePixels(*receipt.Input.MaxImagePixels) || seen[receipt.Input.RequestID] {
			return false
		}
		seen[receipt.Input.RequestID] = true
	}
	return true
}

// sameUploadSettingsInput 比较可选像素字段的值，避免指针地址影响幂等请求匹配。
func sameUploadSettingsInput(left, right uploadSettingsInput) bool {
	if left.Revision != right.Revision || left.RequestID != right.RequestID || left.Enabled != right.Enabled || (left.MaxImagePixels == nil) != (right.MaxImagePixels == nil) {
		return false
	}
	return left.MaxImagePixels == nil || *left.MaxImagePixels == *right.MaxImagePixels
}

// persistSettings 先同步唯一临时文件，再原子替换固定文件，失败不激活新偏好。
func (m *uploadManager) persistSettings(state uploadSettingsState) error {
	root, err := os.OpenRoot(m.app.config.DataDir)
	if err != nil {
		return fmt.Errorf("应用数据目录不可写")
	}
	defer root.Close()
	if info, e := root.Lstat("upload-settings.json"); e == nil {
		if !info.Mode().IsRegular() || isSnapshotReparsePoint(info) {
			return fmt.Errorf("上传设置文件身份已变化")
		}
	} else if !os.IsNotExist(e) {
		return fmt.Errorf("上传设置文件不可访问")
	}
	data, err := json.Marshal(state)
	if err != nil || len(data) > 16<<10 {
		return fmt.Errorf("上传设置超过保存预算")
	}
	name := ".upload-settings-" + newUploadID() + ".tmp"
	file, err := root.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return fmt.Errorf("无法保存本地上传设置")
	}
	defer root.Remove(name)
	_, err = file.Write(data)
	err = errors.Join(err, file.Sync(), file.Close())
	if err == nil {
		err = root.Rename(name, "upload-settings.json")
	}
	if err != nil {
		return fmt.Errorf("无法持久保存本地上传设置")
	}
	// 替换成功后新状态已经是当前事实，目录同步异常只记录，不能误导客户端重放变更。
	if err = syncUploadDirectory(root, "."); err != nil {
		m.app.logger.Warn("本地上传设置已替换，目录同步暂未确认")
	}
	return nil
}

// activateRoot 仅在首次启用或失败重试时打开固定根，成功后不更换活动句柄。
func (m *uploadManager) activateRoot() {
	if m.ready.Load() {
		return
	}
	if err := m.openRoot(); err != nil {
		m.reason.Store(err.Error())
		m.app.logger.Warn("本地上传写入不可用", "reason", err.Error())
		return
	}
	m.reason.Store("")
	m.reconcile.Store(true)
	m.ready.Store(true)
	m.app.logger.Info("本地上传存储已就绪")
}

// settingView 在设置锁内生成实际状态，保存启用不冒充目录已就绪。
func (m *uploadManager) settingView() uploadSettingsView {
	v := uploadSettingsView{Revision: m.settings.Revision, Enabled: m.enabled.Load(), MaxImagePixels: m.settings.MaxImagePixels, Source: "default"}
	if m.app.config.Uploads.EnabledExplicit {
		v.Source = "deployment"
	}
	if m.saved {
		v.Source = "saved"
	}
	v.Reason = m.availabilityReason()
	v.Available = v.Enabled && v.Reason == ""
	return v
}

// availabilityReason 只读实际开关与已发布根身份，不生成目录或媒体库。
func (m *uploadManager) availabilityReason() string {
	if m.settingsErr != "" {
		return m.settingsErr
	}
	if !m.enabled.Load() {
		return "本地上传已关闭，可在能力设置中启用；已上传内容仍可读取"
	}
	if reason, _ := m.reason.Load().(string); reason != "" {
		return reason
	}
	if err := m.checkRoot(nil); err != nil {
		return err.Error()
	}
	return ""
}

// getSettings 返回管理员可编辑的应用设置，与宿主部署配置保持各自所有权。
func (m *uploadManager) getSettings(w http.ResponseWriter, r *http.Request) {
	m.settingsMu.Lock()
	defer m.settingsMu.Unlock()
	respondUpload(w, 200, m.settingView())
}

// putSettings 用版本比较与有限回执持久保存，并立即切换后续写入准入。
func (m *uploadManager) putSettings(w http.ResponseWriter, r *http.Request) {
	var in uploadSettingsInput
	if !decodeUploadJSON(w, r, &in) {
		return
	}
	if !validDownloadUUID(in.RequestID) || in.Revision != "initial" && !validDownloadUUID(in.Revision) {
		fail(w, 400, "上传设置请求编号或版本无效")
		return
	}
	if in.MaxImagePixels != nil && !validUploadMaxImagePixels(*in.MaxImagePixels) {
		fail(w, 400, "图片像素上限须为100万至40000万，且按100万递增")
		return
	}
	m.settingsMu.Lock()
	defer m.settingsMu.Unlock()
	if m.settingsErr != "" {
		fail(w, 503, m.settingsErr)
		return
	}
	for _, receipt := range m.settings.Receipts {
		if receipt.Input.RequestID == in.RequestID {
			if receipt.Owner != currentUser(r).ID || !sameUploadSettingsInput(receipt.Input, in) {
				fail(w, 409, "该请求编号已用于不同的上传设置")
				return
			}
			respondUpload(w, 200, m.settingView())
			return
		}
	}
	if in.Revision != m.settings.Revision {
		fail(w, 409, "上传设置已变化，请重新读取后保存")
		return
	}
	m.commitGate.Lock()
	defer m.commitGate.Unlock()
	if r.Context().Err() != nil || m.app.ctx.Err() != nil {
		return
	}
	maxImagePixels := m.settings.MaxImagePixels
	if in.MaxImagePixels != nil {
		maxImagePixels = *in.MaxImagePixels
	}
	state := uploadSettingsState{Version: 1, Revision: newUploadID(), Enabled: in.Enabled, MaxImagePixels: maxImagePixels, Receipts: append(append([]uploadSettingsReceipt{}, m.settings.Receipts...), uploadSettingsReceipt{Owner: currentUser(r).ID, Input: in})}
	if len(state.Receipts) > 32 {
		state.Receipts = state.Receipts[len(state.Receipts)-32:]
	}
	if err := m.persistSettings(state); err != nil {
		fail(w, 503, err.Error())
		return
	}
	m.settings, m.saved = state, true
	m.enabled.Store(in.Enabled)
	m.maxImagePixels.Store(state.MaxImagePixels)
	if in.Enabled {
		m.activateRoot()
	} else {
		// 停止正在进行的有界合并读取，确认分片与原任务状态仍然保留。
		m.mu.Lock()
		for _, cancel := range m.workCancels {
			cancel()
		}
		m.mu.Unlock()
	}
	m.app.logger.Info("本地上传设置已保存并生效", "enabled", in.Enabled, "maxImagePixels", state.MaxImagePixels, "userId", currentUser(r).ID)
	m.notify()
	respondUpload(w, 200, m.settingView())
}
