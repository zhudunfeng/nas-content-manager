package desktop

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"unicode/utf8"

	"nas-content-manager/internal/app"
)

// desktopCapabilityConfig 保存私密期望值及有界操作收据，不进入公开桌面配置。
type desktopCapabilityConfig struct {
	SchemaVersion int                 `json:"schemaVersion"` // 独立版本1，不改变desktop.json和bt.json兼容性。
	Revision      string              `json:"revision"`      // 随机修订同时确定本次私密文件命名空间。
	Values        map[string]string   `json:"values"`        // 白名单参数及仅在私密目录保存的秘密原文。
	Requests      []capabilityReceipt `json:"requests"`      // 最近32次请求的幂等收据，不保存请求秘密。
}

// capabilityReceipt 区分相同请求的安全重试和同键异义操作。
type capabilityReceipt struct {
	ID       string `json:"id"`       // 客户端请求UUID。
	Digest   string `json:"digest"`   // 完整请求意图的SHA256，避免回显秘密。
	Apply    bool   `json:"apply"`    // 原操作是否明确要求重启。
	Revision string `json:"revision"` // 操作实际保存的修订，防止重试误应用后来保存的设置。
}

// capabilityParameter 固定网页参数到现有受信环境参数的映射。
var capabilityParameter = map[string]string{
	"collectionMode": "NAS_DESKTOP_COLLECTION_MODE", "comicEnabled": "NAS_COLLECTION_WORKER_JMCOMIC_ENABLED", "videoEnabled": "NAS_COLLECTION_WORKER_UAV_ENABLED",
	"downloadMode": "NAS_DOWNLOAD_MODE", "downloadRoot": "NAS_DOWNLOAD_ROOT", "downloadEngineRoot": "NAS_DOWNLOAD_ENGINE_ROOT", "qbURL": "NAS_DOWNLOAD_QB_URL", "qbUsername": "NAS_DOWNLOAD_QB_USERNAME", "qbPassword": "NAS_DOWNLOAD_QB_PASSWORD_FILE",
	"searchMode": "NAS_TORRENT_SEARCH_MODE", "searchSourcesFile": "NAS_TORRENT_SEARCH_SOURCES_FILE", "sourceName": "NAS_TORRENT_SEARCH_SOURCES_FILE", "sourceURL": "NAS_TORRENT_SEARCH_SOURCES_FILE", "sourceAPIKey": "NAS_TORRENT_SEARCH_SOURCES_FILE",
	"workerURL": "NAS_COLLECTION_WORKER_URL", "workerToken": "NAS_COLLECTION_WORKER_TOKEN_FILE", "workerReadRoot": "NAS_COLLECTION_READ_ROOT", "workerAllowHTTP": "NAS_COLLECTION_WORKER_ALLOW_HTTP",
}

// capabilityPrivateRoot 仅使用已持有桌面profile租约下的固定私密子目录。
func capabilityPrivateRoot(profile string) string {
	return filepath.Join(profile, "capabilities-private")
}

// readDesktopCapabilities 读取有界严格私密配置，不存在时保留全部旧配置行为。
func readDesktopCapabilities(profile string) (desktopCapabilityConfig, error) {
	cfg := desktopCapabilityConfig{SchemaVersion: 1, Revision: "initial", Values: map[string]string{}, Requests: []capabilityReceipt{}}
	root := capabilityPrivateRoot(profile)
	info, err := os.Lstat(root)
	if errors.Is(err, os.ErrNotExist) {
		return cfg, nil
	}
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 || !strings.EqualFold(canonicalConfigPath(root), filepath.Clean(root)) {
		return cfg, errors.New("统一能力私密配置目录不可用或包含链接")
	}
	if err = verifyCapabilityOwnership(root); err != nil {
		return cfg, err
	}
	name := filepath.Join(root, "state.json")
	info, err = os.Lstat(name)
	if errors.Is(err, os.ErrNotExist) {
		return cfg, nil
	}
	if err != nil || !info.Mode().IsRegular() || info.Size() > 128<<10 {
		return cfg, errors.New("统一能力私密配置必须是有界普通文件")
	}
	file, err := os.Open(name)
	if err != nil {
		return cfg, errors.New("统一能力私密配置不可读")
	}
	data, readErr := io.ReadAll(io.LimitReader(file, (128<<10)+1))
	closeErr := file.Close()
	if readErr != nil || closeErr != nil || len(data) > 128<<10 || decodeStrictJSON(data, &cfg) != nil || cfg.SchemaVersion != 1 || cfg.Values == nil || len(cfg.Requests) > 32 {
		return cfg, errors.New("统一能力私密配置格式无效，已保留原文件")
	}
	if cfg.Revision != "initial" && !capabilityHex(cfg.Revision, 32) {
		return cfg, errors.New("统一能力私密配置修订无效")
	}
	for key := range cfg.Values {
		if _, ok := capabilityParameter[key]; !ok {
			return cfg, errors.New("统一能力私密配置包含未知参数")
		}
	}
	return cfg, nil
}

// capabilityHex 校验随机修订和摘要的规范小写十六进制形式。
func capabilityHex(value string, length int) bool {
	if len(value) != length {
		return false
	}
	for _, c := range value {
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return false
		}
	}
	return true
}

// cloneDesktopCapabilities 深拷贝可写配置，避免保存影响仍运行的旧快照。
func cloneDesktopCapabilities(cfg desktopCapabilityConfig) desktopCapabilityConfig {
	out := cfg
	out.Values = make(map[string]string, len(cfg.Values))
	for key, value := range cfg.Values {
		out.Values[key] = value
	}
	out.Requests = append([]capabilityReceipt{}, cfg.Requests...)
	return out
}

// capabilityFile 将秘密引用绑定到不可变修订，保存不改变当前进程使用的凭据。
func capabilityFile(profile string, cfg desktopCapabilityConfig, kind string) string {
	return filepath.Join(capabilityPrivateRoot(profile), cfg.Revision+"-"+kind)
}

// capabilityValues 将固定字段转换为现有应用与worker共同使用的配置键。
func capabilityValues(profile string, cfg desktopCapabilityConfig) map[string]string {
	values := map[string]string{}
	for key, value := range cfg.Values {
		envKey := capabilityParameter[key]
		switch key {
		case "sourceName", "sourceURL", "sourceAPIKey":
			continue
		case "comicEnabled", "videoEnabled":
			if value == "auto" {
				continue
			}
		case "qbPassword":
			if value != "" {
				value = capabilityFile(profile, cfg, "qb.secret")
			}
		case "workerToken":
			if value != "" {
				value = capabilityFile(profile, cfg, "worker.secret")
			}
		case "searchSourcesFile":
			if value == "" {
				continue
			}
		}
		values[envKey] = value
	}
	if cfg.Values["searchSourcesFile"] == "" && cfg.Values["sourceURL"] != "" {
		values["NAS_TORRENT_SEARCH_SOURCES_FILE"] = capabilityFile(profile, cfg, "sources.json")
	}
	if _, ok := cfg.Values["downloadEngineRoot"]; !ok || cfg.Values["downloadEngineRoot"] == "" {
		if root := cfg.Values["downloadRoot"]; root != "" {
			values["NAS_DOWNLOAD_ENGINE_ROOT"] = root
		}
	}
	return values
}

// capabilityLookup 在所有调用点保留进程、同级文件、已载入保存值和默认值顺序。
func (c *controller) capabilityLookup(key string) (string, bool) {
	if value, present := c.environment.lookup(key); present {
		return value, true
	}
	if legacy := capabilityLegacySwitch(key); legacy != "" && c.environment.get(legacy) != "" {
		return "", false
	}
	c.capabilityMu.Lock()
	active := cloneDesktopCapabilities(c.capabilityActive)
	c.capabilityMu.Unlock()
	value, present := capabilityValues(c.profile, active)[key]
	return value, present
}

// capabilityLegacySwitch 保留旧布尔环境开关高于新保存mode的优先级。
func capabilityLegacySwitch(key string) string {
	switch key {
	case "NAS_DOWNLOAD_MODE":
		return "NAS_DOWNLOAD_ENABLED"
	case "NAS_TORRENT_SEARCH_MODE":
		return "NAS_TORRENT_SEARCH_ENABLED"
	}
	return ""
}

// capabilityRuntimeValues 将保存值与同一次启动环境合并，显式空值仍屏蔽下层值。
func (c *controller) capabilityRuntimeValues(cfg desktopCapabilityConfig) map[string]string {
	values := capabilityValues(c.profile, cfg)
	for key := range values {
		if value, present := c.environment.lookup(key); present {
			values[key] = value
		} else if legacy := capabilityLegacySwitch(key); legacy != "" && c.environment.get(legacy) != "" {
			delete(values, key)
		}
	}
	return values
}

// capabilityGet 为现有字符串配置读取器提供同一启动快照。
func (c *controller) capabilityGet(key string) string {
	value, _ := c.capabilityLookup(key)
	return value
}

// loadCapabilityActivation 在串行启动前载入新快照，后台准备始终使用本次激活值。
func (c *controller) loadCapabilityActivation() error {
	c.capabilityMu.Lock()
	defer c.capabilityMu.Unlock()
	cfg, err := readDesktopCapabilities(c.profile)
	if err != nil {
		return err
	}
	c.capabilitySaved = cloneDesktopCapabilities(cfg)
	c.capabilityActive = cloneDesktopCapabilities(cfg)
	c.capabilityRestartQueued = false
	return nil
}

// capabilityWritePrivate 原子替换私密文件，不修改未知链接或普通配置文件。
func capabilityWritePrivate(root string, name string, data []byte) error {
	target := filepath.Join(root, name)
	if info, err := os.Lstat(target); err == nil && !info.Mode().IsRegular() {
		return errors.New("私密配置目标不是普通文件")
	}
	file, err := os.CreateTemp(root, ".pending-")
	if err != nil {
		return errors.New("私密配置目录不可写")
	}
	temp := file.Name()
	defer os.Remove(temp)
	if err = file.Chmod(0600); err == nil {
		_, err = file.Write(data)
	}
	if err == nil {
		err = file.Sync()
	}
	closeErr := file.Close()
	if err != nil || closeErr != nil {
		return errors.New("私密配置未完整写入")
	}
	if err = replaceConfigFile(temp, target); err != nil {
		return errors.New("私密配置原子保存失败")
	}
	return nil
}

// verifyCapabilityOwnership 拒绝接管同名未知目录，归属标记不包含秘密。
func verifyCapabilityOwnership(root string) error {
	name := filepath.Join(root, "owner.json")
	info, err := os.Lstat(name)
	if err != nil || !info.Mode().IsRegular() || info.Size() > 1024 {
		return errors.New("统一能力私密目录归属不明，拒绝修改")
	}
	file, err := os.Open(name)
	if err != nil {
		return errors.New("统一能力私密目录归属不可读取")
	}
	data, readErr := io.ReadAll(io.LimitReader(file, 1025))
	closeErr := file.Close()
	var owner struct {
		SchemaVersion int    `json:"schemaVersion"` /* 归属格式版本。 */
		Component     string `json:"component"`     /* 固定能力配置组件身份。 */
	}
	if readErr != nil || closeErr != nil || len(data) > 1024 || decodeStrictJSON(data, &owner) != nil || owner.SchemaVersion != 1 || owner.Component != "capability-settings" {
		return errors.New("统一能力私密目录归属不匹配，拒绝接管")
	}
	return nil
}

// persistDesktopCapabilities 发布本修订的秘密材料后，最后原子替换唯一配置指针。
func persistDesktopCapabilities(profile string, cfg desktopCapabilityConfig, validate func() error) error {
	root := capabilityPrivateRoot(profile)
	created := false
	if info, err := os.Lstat(root); err == nil {
		if !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("统一能力私密配置目录包含链接或非目录")
		}
		if err = verifyCapabilityOwnership(root); err != nil {
			return err
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return errors.New("统一能力私密配置目录不可访问")
	}
	if !strings.EqualFold(canonicalConfigPath(root), filepath.Clean(root)) {
		return errors.New("统一能力私密配置目录不能经过链接")
	}
	if err := os.Mkdir(root, 0700); err == nil {
		created = true
	} else if !errors.Is(err, os.ErrExist) {
		return errors.New("无法创建统一能力私密配置目录")
	}
	if err := validateLocalDataDir(root); err != nil {
		return errors.New("无法保护统一能力私密配置目录权限")
	}
	if created {
		if err := capabilityWritePrivate(root, "owner.json", []byte("{\"schemaVersion\":1,\"component\":\"capability-settings\"}\n")); err != nil {
			return err
		}
	}
	for _, secret := range []struct {
		key  string
		name string
	}{{"qbPassword", "qb.secret"}, {"workerToken", "worker.secret"}} {
		if value := cfg.Values[secret.key]; value != "" {
			if err := capabilityWritePrivate(root, cfg.Revision+"-"+secret.name, []byte(value)); err != nil {
				return err
			}
		}
	}
	if cfg.Values["sourceURL"] != "" {
		document := struct {
			Sources []app.TorrentSearchSource `json:"sources"`
		}{Sources: []app.TorrentSearchSource{{ID: "primary", Name: cfg.Values["sourceName"], URL: cfg.Values["sourceURL"], APIKey: cfg.Values["sourceAPIKey"]}}}
		data, _ := json.Marshal(document)
		if err := capabilityWritePrivate(root, cfg.Revision+"-sources.json", data); err != nil {
			return err
		}
	}
	if validate != nil {
		if err := validate(); err != nil {
			for _, name := range []string{"qb.secret", "worker.secret", "sources.json"} {
				_ = os.Remove(filepath.Join(root, cfg.Revision+"-"+name))
			}
			return &app.CapabilityError{Status: 400, Message: err.Error()}
		}
	}
	data, err := json.Marshal(cfg)
	if err != nil {
		return errors.New("统一能力配置编码失败")
	}
	return capabilityWritePrivate(root, "state.json", append(data, '\n'))
}

// validateCapabilityPatch 拒绝未知字段、隐式秘密变更和不完整身份，保留未修改参数。
func validateCapabilityPatch(previous desktopCapabilityConfig, update app.CapabilityUpdate, baseline ...map[string]string) (desktopCapabilityConfig, error) {
	cfg := cloneDesktopCapabilities(previous)
	fields := map[string]app.CapabilityField{}
	for _, field := range app.CapabilityFields() {
		fields[field.Key] = field
	}
	for key, value := range update.Values {
		field, ok := fields[key]
		if !ok {
			return cfg, errors.New("能力设置包含不支持的参数")
		}
		if !utf8.ValidString(value) || len(value) > 4096 || strings.ContainsAny(value, "\x00\r\n") {
			return cfg, errors.New("能力参数长度、编码或单行格式无效")
		}
		if field.Type == "secret" && value == "" {
			continue
		}
		if field.Type != "secret" && strings.TrimSpace(value) != value {
			return cfg, errors.New("能力参数首尾不能包含空白")
		}
		if field.Type == "select" {
			valid := false
			for _, option := range field.Options {
				valid = valid || value == option
			}
			if !valid {
				return cfg, errors.New("能力参数选项无效")
			}
		}
		cfg.Values[key] = value
	}
	for _, identity := range []struct {
		keys   []string
		secret string
	}{{[]string{"qbURL", "qbUsername"}, "qbPassword"}, {[]string{"sourceURL"}, "sourceAPIKey"}, {[]string{"workerURL"}, "workerToken"}} {
		changed := false
		for _, key := range identity.keys {
			oldValue := previous.Values[key]
			if len(baseline) > 0 {
				oldValue = baseline[0][key]
			}
			if value, present := update.Values[key]; present {
				changed = changed || value != oldValue
			}
		}
		if changed && update.Values[identity.secret] == "" {
			return cfg, errors.New("连接地址或账号变更后必须重新输入对应秘密")
		}
	}
	for _, key := range []string{"downloadRoot", "searchSourcesFile", "workerReadRoot"} {
		if value := cfg.Values[key]; value != "" && !filepath.IsAbs(value) {
			return cfg, errors.New("下载根、私密来源文件和只读映射必须为绝对路径")
		}
	}
	if value := cfg.Values["workerToken"]; value != "" && (len(value) < 24 || strings.TrimSpace(value) != value || strings.ContainsAny(value, " \t")) {
		return cfg, errors.New("执行端令牌需至少24字节，不能包含空白")
	}
	if cfg.Values["sourceURL"] != "" && (cfg.Values["sourceName"] == "" || cfg.Values["sourceAPIKey"] == "") {
		return cfg, errors.New("普通索引来源需同时填写名称、接口地址和API密钥")
	}
	return cfg, nil
}

// CapabilitySettings 公开保存期望值与当前激活值，并标明真实上层来源。
func (c *controller) CapabilitySettings(ctx context.Context) (app.CapabilitySettings, error) {
	if err := ctx.Err(); err != nil {
		return app.CapabilitySettings{}, err
	}
	cfg, reply := c.snapshot()
	c.capabilityMu.Lock()
	saved := cloneDesktopCapabilities(c.capabilitySaved)
	active := cloneDesktopCapabilities(c.capabilityActive)
	c.capabilityMu.Unlock()
	settings := app.CapabilitySettings{Revision: saved.Revision, Mode: cfg.Mode, Editable: cfg.Mode == "native", Message: "仅保存会记录设置，等下次启动后生效。保存并应用会重启本机媒体与获取服务，当前播放和下载协调可能短暂中断。启动参数、进程环境和程序 .env 可覆盖保存值。", RestartPending: saved.Revision != active.Revision, Fields: app.CapabilityFields(), States: []app.CapabilityState{}}
	if settings.Revision == "" {
		settings.Revision = "initial"
	}
	defaults := map[string]string{"collectionMode": cfg.CollectionMode, "comicEnabled": "auto", "videoEnabled": "auto", "downloadMode": "disabled", "searchMode": "disabled", "workerAllowHTTP": "false"}
	legacy, err := loadNativeBTValues(c.profile, c.environment.get)
	if err != nil {
		return settings, err
	}
	for index := range settings.Fields {
		field := &settings.Fields[index]
		key := field.Key
		envKey := capabilityParameter[key]
		field.Value = defaults[key]
		if value, ok := legacy[envKey]; ok && !strings.HasPrefix(key, "source") {
			field.Value = value
			field.Source = "saved"
		}
		if value, ok := active.Values[key]; ok {
			field.Value = value
			field.Source = "saved"
		}
		if value, present := c.environment.lookup(envKey); present {
			field.Value = value
			field.Source = c.environment.sources[strings.ToUpper(envKey)]
			if field.Source == "" {
				field.Source = "process"
			}
			if strings.HasPrefix(key, "source") {
				field.Value = ""
				field.Configured = value != ""
			}
		} else if legacyKey := capabilityLegacySwitch(envKey); legacyKey != "" && c.environment.get(legacyKey) != "" {
			field.Value = "disabled"
			if c.environment.get(legacyKey) == "true" {
				field.Value = "external"
			}
			field.Source = c.environment.sources[strings.ToUpper(legacyKey)]
			if field.Source == "" {
				field.Source = "process"
			}
		}
		if key == "collectionMode" {
			field.Value = cfg.CollectionMode
			if field.Source == "default" {
				field.Source = "saved"
			}
			if c.options.CollectionMode != "" {
				field.Source = "cli"
			}
		}
		field.SavedValue = field.Value
		if value, ok := saved.Values[key]; ok {
			field.SavedValue = value
		}
		field.Configured = field.Configured || field.Value != "" && field.Value != "auto"
		field.Overridden = field.Source == "process" || field.Source == "dotenv" || field.Source == "cli"
		if field.Type == "secret" {
			field.Configured = field.Configured || active.Values[key] != ""
			field.Value = ""
			field.SavedValue = ""
		}
	}
	for _, plugin := range []struct {
		kind string
		name string
	}{{"jmcomic", "漫画"}, {"uav", "视频"}} {
		state, reason := collectionPluginState(reply, plugin.kind), reply.CollectionMessage
		status := "unavailable"
		switch state {
		case "已停用":
			status = "disabled"
		case "已就绪":
			status = "ready"
		case "正在初始化":
			status = "preparing"
		case "外接服务":
			status = "configured"
		case "未配置":
			status = "disabled"
		}
		if initialization := collectionInitializationForKind(reply, plugin.kind); initialization != nil && initialization.State == "initializing" {
			reason = initialization.Stage
		}
		settings.States = append(settings.States, app.CapabilityState{Kind: plugin.kind, Name: plugin.name, State: status, Reason: reason})
	}
	return settings, nil
}

// SaveCapabilitySettings 串行验证与落盘，明确应用时只排队并立即返回，不等待当前HTTP退出。
func (c *controller) SaveCapabilitySettings(ctx context.Context, update app.CapabilityUpdate) (app.CapabilitySettings, error) {
	if err := ctx.Err(); err != nil {
		return app.CapabilitySettings{}, err
	}
	cfg, _ := c.snapshot()
	if cfg.Mode != "native" {
		return app.CapabilitySettings{}, &app.CapabilityError{Status: 409, Message: "当前入口不支持修改容器部署配置"}
	}
	c.capabilityMu.Lock()
	previous := cloneDesktopCapabilities(c.capabilitySaved)
	data, _ := json.Marshal(update)
	sum := sha256.Sum256(data)
	digest := hex.EncodeToString(sum[:])
	for _, receipt := range previous.Requests {
		if receipt.ID == update.RequestID {
			c.capabilityMu.Unlock()
			if receipt.Digest != digest {
				return app.CapabilitySettings{}, &app.CapabilityError{Status: 409, Message: "请求编号已用于不同配置，请刷新页面并生成新编号"}
			}
			return c.CapabilitySettings(ctx)
		}
	}
	if update.Revision != previous.Revision {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, &app.CapabilityError{Status: 409, Message: "能力设置已更新，请刷新后重试"}
	}
	if c.capabilityRestartQueued {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, &app.CapabilityError{Status: 409, Message: "能力配置正在应用，请等待本机服务重启后刷新"}
	}
	baseline, err := c.capabilityIdentityBaseline(previous)
	if err != nil {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, err
	}
	next, err := validateCapabilityPatch(previous, update, baseline)
	if err != nil {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, &app.CapabilityError{Status: 400, Message: err.Error()}
	}
	var random [16]byte
	if _, err = rand.Read(random[:]); err != nil {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, errors.New("无法生成能力配置修订")
	}
	next.Revision = hex.EncodeToString(random[:])
	next.Requests = append(next.Requests, capabilityReceipt{ID: update.RequestID, Digest: digest, Apply: update.Apply, Revision: next.Revision})
	if len(next.Requests) > 32 {
		next.Requests = next.Requests[len(next.Requests)-32:]
	}
	if err = c.validateCapabilityConfiguration(cfg, next); err != nil {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, &app.CapabilityError{Status: 400, Message: err.Error()}
	}
	if err = persistDesktopCapabilities(c.profile, next, func() error { return c.validateCapabilityApplication(cfg, next) }); err != nil {
		c.capabilityMu.Unlock()
		return app.CapabilitySettings{}, err
	}
	c.capabilitySaved = cloneDesktopCapabilities(next)
	pruneCapabilityFiles(c.profile, next, c.capabilityActive.Revision)
	c.capabilityMu.Unlock()
	c.logger.Info("管理员已保存统一能力配置", "应用重启", update.Apply, "修订", next.Revision)
	return c.CapabilitySettings(ctx)
}

// capabilityIdentityBaseline 比较当前期望的完整连接身份，未更改旧配置时不要求重复输入秘密。
func (c *controller) capabilityIdentityBaseline(previous desktopCapabilityConfig) (map[string]string, error) {
	legacy, err := loadNativeBTValues(c.profile, c.environment.get)
	if err != nil {
		return nil, err
	}
	values := map[string]string{}
	for _, key := range []string{"qbURL", "qbUsername", "sourceURL", "workerURL"} {
		envKey := capabilityParameter[key]
		if key != "sourceURL" {
			values[key] = legacy[envKey]
		}
		if value, present := previous.Values[key]; present {
			values[key] = value
		}
		if value, present := c.environment.lookup(envKey); present && key != "sourceURL" {
			values[key] = value
		}
	}
	return values, nil
}

// pruneCapabilityFiles 仅删除固定命名的过期私密材料，保留当前运行修订和有界请求收据。
func pruneCapabilityFiles(profile string, cfg desktopCapabilityConfig, activeRevision string) {
	keep := map[string]bool{cfg.Revision: true, activeRevision: true}
	for _, receipt := range cfg.Requests {
		keep[receipt.Revision] = true
	}
	root := capabilityPrivateRoot(profile)
	entries, err := os.ReadDir(root)
	if err != nil {
		return
	}
	for _, entry := range entries {
		name := entry.Name()
		if len(name) < 34 || !capabilityHex(name[:32], 32) || name[32] != '-' || keep[name[:32]] {
			continue
		}
		suffix := name[33:]
		if suffix != "qb.secret" && suffix != "worker.secret" && suffix != "sources.json" {
			continue
		}
		if entry.Type().IsRegular() {
			_ = os.Remove(filepath.Join(root, name))
		}
	}
}

// ApplyCapabilitySettings 仅在HTTP响应已刷新后投递固定重启命令，重复请求不会重复重启。
func (c *controller) ApplyCapabilitySettings(ctx context.Context, requestID string) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	c.capabilityMu.Lock()
	defer c.capabilityMu.Unlock()
	for _, receipt := range c.capabilitySaved.Requests {
		if receipt.ID != requestID {
			continue
		}
		if !receipt.Apply {
			return nil
		}
		if c.capabilityActive.Revision == receipt.Revision || c.capabilityRestartQueued {
			return nil
		}
		if c.capabilitySaved.Revision != receipt.Revision {
			return &app.CapabilityError{Status: 409, Message: "该应用请求已有更新设置，请刷新后重新应用"}
		}
		select {
		case c.commands <- desktopCommand{Kind: "capabilities"}:
			c.capabilityRestartQueued = true
			return nil
		default:
			return &app.CapabilityError{Status: 409, Message: "设置已保存但重启队列忙，请稍后重新应用"}
		}
	}
	return &app.CapabilityError{Status: 409, Message: "未找到待应用的能力配置请求"}
}

// validateCapabilityConfiguration 复用共享配置校验，保存前检查应用读取路径与原有隔离门禁。
func (c *controller) validateCapabilityConfiguration(cfg Config, next desktopCapabilityConfig) error {
	values := capabilityValues(c.profile, next)
	lookup := func(key string) string {
		if value, present := c.environment.lookup(key); present {
			return value
		}
		if value, present := values[key]; present {
			return value
		}
		return c.environment.get(key)
	}
	mode := cfg.CollectionMode
	if value := next.Values["collectionMode"]; value != "" {
		mode = value
	}
	if value := c.environment.get("NAS_DESKTOP_COLLECTION_MODE"); value != "" {
		mode = value
	}
	if c.options.CollectionMode != "" {
		mode = c.options.CollectionMode
	}
	if !validCollectionMode(mode) {
		return errors.New("资源获取方式无效")
	}
	// 尚未发布的秘密仅验证形状，正式LoadConfig只读取来源文件；使用内存来源检查阻止无效端点。
	for _, key := range []string{"qbURL", "sourceURL", "workerURL"} {
		if value := next.Values[key]; value != "" {
			if !validCapabilityURL(value, key != "sourceURL") {
				return errors.New("连接地址必须是无凭据、无查询和无片段的有效HTTP(S)端点")
			}
		}
	}
	if next.Values["downloadMode"] == "external" && (lookup("NAS_DOWNLOAD_QB_URL") == "" || lookup("NAS_DOWNLOAD_QB_USERNAME") == "" || lookup("NAS_DOWNLOAD_QB_PASSWORD_FILE") == "" || lookup("NAS_DOWNLOAD_ROOT") == "") {
		return errors.New("启用BT下载需同时填写地址、账号、密码和专用下载根")
	}
	if mode == "external" && (lookup("NAS_COLLECTION_WORKER_URL") == "" || lookup("NAS_COLLECTION_WORKER_TOKEN_FILE") == "" || lookup("NAS_COLLECTION_READ_ROOT") == "") {
		return errors.New("外接资源获取需同时填写地址、令牌和只读映射")
	}
	return nil
}

// validCapabilityURL 校验有限网络地址，基础服务禁止路径，Torznab保留API路径。
func validCapabilityURL(value string, base bool) bool {
	parsed, err := url.Parse(value)
	if err != nil || parsed.Hostname() == "" || parsed.User != nil || parsed.RawQuery != "" || parsed.ForceQuery || parsed.Fragment != "" || (parsed.Scheme != "http" && parsed.Scheme != "https") || parsed.Opaque != "" {
		return false
	}
	if base && parsed.Path != "" && parsed.Path != "/" {
		return false
	}
	return true
}

// validateCapabilityApplication 通过现有LoadConfig检查私密来源和下载隔离，失败不会发布新配置。
func (c *controller) validateCapabilityApplication(cfg Config, next desktopCapabilityConfig) error {
	legacy, err := loadNativeBTValues(c.profile, c.environment.get)
	if err != nil {
		return err
	}
	values := c.capabilityRuntimeValues(next)
	for key, value := range legacy {
		if _, present := values[key]; !present {
			values[key] = value
		}
	}
	lookup := func(key string) string {
		if value, present := c.environment.lookup(key); present {
			return value
		}
		return values[key]
	}
	mode := cfg.CollectionMode
	if value := lookup("NAS_DESKTOP_COLLECTION_MODE"); value != "" {
		mode = value
	}
	if c.options.CollectionMode != "" {
		mode = c.options.CollectionMode
	}
	if mode != "external" {
		for _, key := range []string{"NAS_COLLECTION_WORKER_URL", "NAS_COLLECTION_WORKER_TOKEN_FILE", "NAS_COLLECTION_READ_ROOT"} {
			values[key] = ""
		}
	}
	values["NAS_ADDR"] = "127.0.0.1:" + strconv.Itoa(cfg.Port)
	values["NAS_DATA_DIR"] = cfg.DataDir
	roots := append([]string{}, cfg.MediaRoots...)
	if root := lookup("NAS_DOWNLOAD_ROOT"); root != "" {
		roots = append(roots, filepath.Join(root, "complete"))
	}
	values["NAS_MEDIA_ROOTS"] = mediaRootList(roots)
	_, err = app.LoadConfigWithLookup(func(key string) string {
		if mode != "external" && (key == "NAS_COLLECTION_WORKER_URL" || key == "NAS_COLLECTION_WORKER_TOKEN_FILE" || key == "NAS_COLLECTION_READ_ROOT") {
			return ""
		}
		if key == "NAS_ADDR" || key == "NAS_DATA_DIR" || key == "NAS_MEDIA_ROOTS" {
			return values[key]
		}
		return lookup(key)
	})
	return err
}
