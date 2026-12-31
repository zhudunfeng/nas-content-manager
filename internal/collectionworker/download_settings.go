package collectionworker

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"sync/atomic"
	"time"

	contract "nas-content-manager/internal/collectioncontract"
)

// downloadSettingsState 把资源策略和有限幂等回执保存在独立目录。
type downloadSettingsState struct {
	Version  int                               `json:"version"`  // 设置文件格式版本。
	Revision string                            `json:"revision"` // 当前运行修订。
	Values   contract.DownloadLimits           `json:"values"`   // 完整当前策略。
	Receipts []contract.DownloadSettingsUpdate `json:"receipts"` // 最近32次原始请求。
}

// downloadRuntime 只向读者发布不可变设置快照。
type downloadRuntime struct {
	state atomic.Pointer[downloadSettingsState] // 原子发布的已持久快照。
}

// downloadContextKey 将一次执行的资源策略绑定到上下文，避免新旧参数混用。
type downloadContextKey struct{}

// downloadIdentityKey 将原始内容摘要传递给检查点，不随资源预算切换而改变。
type downloadIdentityKey struct{}

// downloadRevisionKey 用于阻止旧策略下尚未完成的预览提交为新任务。
type downloadRevisionKey struct{}

// downloadContextLimits 为文件遍历等无服务接收者的工具读取同一次执行快照。
func downloadContextLimits(ctx context.Context) contract.DownloadLimits {
	if limits, ok := ctx.Value(downloadContextKey{}).(contract.DownloadLimits); ok && limits != nil {
		return limits
	}
	return contract.DefaultDownloadLimits()
}

// uavSourceBudget 为离线封装副本保留总预算中的剩余空间。
func uavSourceBudget(maxBytes int64, limits contract.DownloadLimits) int64 {
	return maxBytes * limits.Value("uavSourcePercent") / 100
}

// uavDownloadArguments 仅替换固定下载器的数值参数，HLS分片使用单层专属重试预算。
func (s *Service) uavDownloadArguments(ctx context.Context, fragmented bool) []string {
	args := s.webArguments()
	limits := s.limitsForContext(ctx)
	keys := map[string]string{"--socket-timeout": "uavSocketSeconds", "--retries": "uavRetries", "--fragment-retries": "uavFragmentRetries", "--extractor-retries": "uavExtractorRetries"}
	for index := 0; index < len(args)-1; index++ {
		if key, ok := keys[args[index]]; ok {
			args[index+1] = fmt.Sprint(limits.Value(key))
		}
	}
	if fragmented {
		// HLS仅保留一次HTTP续传机会，后续重试由分片预算负责，避免普通重试次数相乘。
		for index := 0; index < len(args)-1; index++ {
			if args[index] == "--retries" {
				args[index+1] = fmt.Sprint(min(limits.Value("uavRetries"), int64(1)))
				break
			}
		}
	}
	return args
}

// downloadSettingsPath 仅允许独立的普通私密目录，避免操作恢复器误读设置文件。
func (s *Service) downloadSettingsPath() (string, error) {
	dir := filepath.Join(s.config.DataDir, "runtime-settings")
	if err := os.Mkdir(dir, 0700); err != nil && !os.IsExist(err) {
		return "", errors.New("无法建立下载设置目录")
	}
	info, err := os.Lstat(dir)
	canonical, canonicalErr := filepath.EvalSymlinks(dir)
	if err != nil || canonicalErr != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 || !sameNativePath(dir, canonical) {
		return "", errors.New("下载设置目录归属无效")
	}
	return filepath.Join(dir, "settings.json"), nil
}

// loadDownloadSettings 在调度前恢复策略，损坏设置明确拒绝启动而不覆盖旧文件。
func (s *Service) loadDownloadSettings() error {
	values := contract.DefaultDownloadLimits()
	if s.config.MaxBytes > 0 {
		values["maxBytes"] = s.config.MaxBytes
	}
	if s.config.MaxFiles > 0 {
		values["maxFiles"] = int64(s.config.MaxFiles)
	}
	if s.config.MaxConcurrent > 0 {
		values["maxConcurrent"] = int64(s.config.MaxConcurrent)
	}
	values["minFreeMB"] = s.config.MinFreeMB
	values["directoryEntries"] = max(values["directoryEntries"], max(values["maxFiles"], values["jmCataloguePages"])+values["jmCatalogueChapters"]+1)
	values["stagingEntries"] = max(values["stagingEntries"], values["directoryEntries"])
	if err := contract.ValidateDownloadLimits(values); err != nil {
		return errors.New("部署下载设置超出支持范围")
	}
	state := downloadSettingsState{Version: 1, Revision: "initial", Values: values, Receipts: []contract.DownloadSettingsUpdate{}}
	name, err := s.downloadSettingsPath()
	if err != nil {
		return err
	}
	info, err := os.Lstat(name)
	if err == nil {
		if !info.Mode().IsRegular() || info.Size() > 1<<20 {
			return errors.New("下载设置文件不安全或过大")
		}
		file, openErr := os.Open(name)
		if openErr != nil {
			return errors.New("下载设置无法读取")
		}
		decoder := json.NewDecoder(io.LimitReader(file, (1<<20)+1))
		decoder.DisallowUnknownFields()
		// 必须从空实体解码，不能让JSON缺失字段与默认映射合并掩盖损坏。
		state = downloadSettingsState{}
		err = decoder.Decode(&state)
		var extra any
		trailing := decoder.Decode(&extra)
		file.Close()
		if err != nil || trailing != io.EOF || state.Version != 1 || state.Revision == "" || state.Receipts == nil || len(state.Receipts) > 32 || contract.ValidateDownloadLimits(state.Values) != nil {
			return errors.New("下载设置内容损坏，请恢复设置备份")
		}
		seen := map[string]bool{}
		for _, receipt := range state.Receipts {
			data, _ := json.Marshal(receipt)
			if _, err := contract.DecodeDownloadSettingsUpdate(data); err != nil || seen[receipt.RequestID] {
				return errors.New("下载设置回执损坏，请恢复设置备份")
			}
			seen[receipt.RequestID] = true
		}
	} else if !os.IsNotExist(err) {
		return errors.New("下载设置无法读取")
	}
	s.downloadRuntime.state.Store(&state)
	return nil
}

// runtimeState 为独立依赖探测和历史调用提供无副作用默认值。
func (s *Service) runtimeState() downloadSettingsState {
	if state := s.downloadRuntime.state.Load(); state != nil {
		return *state
	}
	return downloadSettingsState{Version: 1, Revision: "initial", Values: contract.DefaultDownloadLimits(), Receipts: []contract.DownloadSettingsUpdate{}}
}

// runtimeLimits 取得只读运行策略；调用方不得改写映射。
func (s *Service) runtimeLimits() contract.DownloadLimits { return s.runtimeState().Values }

// bridgeRuntimeLimits 只传入各个固定桥接可识别的数值白名单。
func bridgeRuntimeLimits(limits contract.DownloadLimits, kind string) contract.DownloadLimits {
	result := contract.DownloadLimits{}
	for key, value := range limits {
		shared := key == "keywordCharacters" || key == "searchPages" || key == "searchItems"
		uav := key == "uavSearchSeconds" || key == "uavSocketSeconds" || key == "uavManifestBytes" || key == "uavFragments" || key == "uavManifestDepth" || key == "uavOutputBytes" || strings.HasPrefix(key, "hg")
		jm := strings.HasPrefix(key, "jm") && key != "jmDefaultPages" && key != "jmSearchSeconds"
		if shared || kind == "jmcomic" && jm || kind == "uav" && uav {
			result[key] = value
		}
	}
	return result
}

// limitsForContext 优先使用当前执行的完整策略，避免重启前进程读到新值的一部分。
func (s *Service) limitsForContext(ctx context.Context) contract.DownloadLimits {
	if limits, ok := ctx.Value(downloadContextKey{}).(contract.DownloadLimits); ok {
		return limits
	}
	return s.runtimeLimits()
}

// settingsViewLocked 在操作锁内返回保存事实与仍待旧进程退出的任务数。
func (s *Service) settingsViewLocked() contract.DownloadSettingsView {
	state := s.runtimeState()
	applying := 0
	for _, saved := range s.ops {
		if saved.RestartRequested || saved.Operation.State == "queued" && saved.RuntimeResumes > 0 && saved.Operation.ExecutionBudget != nil && saved.Operation.ExecutionBudget.Revision != state.Revision {
			applying++
		}
	}
	source := "deployment"
	if state.Revision != "initial" {
		source = "saved"
	}
	return contract.DownloadSettingsView{Revision: state.Revision, InstanceID: s.instanceID, Values: state.Values.Clone(), Fields: contract.DownloadLimitFields(), Applying: applying, Source: source}
}

// getDownloadSettings 返回真实执行端设置，不启动下载或重启进程。
func (s *Service) getDownloadSettings(w http.ResponseWriter, r *http.Request) {
	s.mu.Lock()
	defer s.mu.Unlock()
	writeJSON(w, 200, s.settingsViewLocked())
}

// putDownloadSettings 原子保存完整新策略，再请求活动任务安全退出并按原任务恢复。
func (s *Service) putDownloadSettings(w http.ResponseWriter, r *http.Request) {
	data, err := io.ReadAll(io.LimitReader(r.Body, (64<<10)+1))
	if err != nil || len(data) > 64<<10 {
		failJSON(w, 400, "下载设置请求过大或不可读")
		return
	}
	input, err := contract.DecodeDownloadSettingsUpdate(data)
	if err != nil {
		failJSON(w, 400, err.Error())
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	state := s.runtimeState()
	for _, receipt := range state.Receipts {
		if receipt.RequestID == input.RequestID {
			if !reflect.DeepEqual(receipt, input) {
				failJSON(w, 409, "原请求编号不能保存不同下载设置")
				return
			}
			writeJSON(w, 200, s.settingsViewLocked())
			return
		}
	}
	if input.Revision != state.Revision {
		failJSON(w, 409, "下载设置已变化，请重新读取")
		return
	}
	next := downloadSettingsState{Version: 1, Revision: rand.Text(), Values: input.Values.Clone(), Receipts: append(append([]contract.DownloadSettingsUpdate{}, state.Receipts...), input)}
	if len(next.Receipts) > 32 {
		next.Receipts = next.Receipts[len(next.Receipts)-32:]
	}
	name, err := s.downloadSettingsPath()
	if err != nil {
		failJSON(w, 503, err.Error())
		return
	}
	if info, statErr := os.Lstat(name); statErr == nil && !info.Mode().IsRegular() || statErr != nil && !os.IsNotExist(statErr) {
		failJSON(w, 503, "下载设置文件身份已变化")
		return
	}
	body, _ := json.Marshal(next)
	if err = atomicFile(name, body); err != nil {
		failJSON(w, 503, "下载设置保存失败，原设置保留")
		return
	}
	s.downloadRuntime.state.Store(&next)
	if s.proxy != nil {
		s.proxy.setRuntimeLimits(next.Values)
	}
	if s.privateProxy != nil {
		s.privateProxy.setRuntimeLimits(next.Values)
	}
	// 内容请求和摘要不变；只给当前自有执行进程标记资源策略切换。
	for id, cancel := range s.active {
		saved := s.ops[id]
		if saved.Operation.State != "running" || (saved.Request.Kind != "jmcomic" && saved.Request.Kind != "uav") {
			continue
		}
		saved.RestartRequested = true
		saved.Operation.Message = "下载设置已更新，正在安全停止并恢复当前阶段"
		// 已保存的新策略必须最终生效；状态写入失败时仍保留内存切换意图并安全停止。
		if err := s.saveLocked(&saved); err != nil {
			s.logger.ErrorContext(r.Context(), "下载设置任务切换状态未能保存，已保留安全停止意图", "operation", id)
		}
		s.ops[id] = saved
		cancel()
	}
	// 清除未提交预览；原已受理请求仍由UUID优先对账。
	s.previews = map[string]savedPreview{}
	for _, cancel := range s.queryCancels {
		cancel()
	}
	s.logger.InfoContext(r.Context(), "下载限制已保存并热更新", "revision", next.Revision, "applying", s.settingsViewLocked().Applying)
	writeJSON(w, 200, s.settingsViewLocked())
}

// acquireQuerySlot 对动态并发准入计数，不替换正在使用的channel。
func (s *Service) acquireQuerySlot() bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.queryActive >= int(s.runtimeLimits().Value("queryConcurrent")) {
		return false
	}
	s.queryActive++
	return true
}

// releaseQuerySlot 在请求真正结束时释放动态准入计数。
func (s *Service) releaseQuerySlot() { s.mu.Lock(); s.queryActive--; s.mu.Unlock() }

// executionRequest 在原请求副本上应用本次运行预算，不改写持久不可变请求。
func (s *Service) executionRequest(saved savedOperation) contract.OperationRequest {
	input := saved.Request
	if budget := saved.Operation.ExecutionBudget; budget != nil {
		input.MaxBytes = budget.MaxBytes
		input.MaxFiles = budget.MaxFiles
	}
	return input
}

// setExecutionBudgetLocked 在执行开始前保存实际预算，供进度、发布和应用独立验证。
func (s *Service) setExecutionBudgetLocked(saved *savedOperation) {
	if saved.Request.Kind != "jmcomic" && saved.Request.Kind != "uav" {
		return
	}
	state := s.runtimeState()
	limits := state.Values
	files := int(limits.Value("maxFiles"))
	if saved.Request.Kind == "jmcomic" {
		files = min(saved.Request.MaxFiles, int(limits.Value("jmCataloguePages")))
	}
	saved.Operation.ExecutionBudget = &contract.ExecutionBudget{Revision: state.Revision, MaxBytes: limits.Value("maxBytes"), MaxFiles: files, SourceBytes: limits.Value("maxBytes") * limits.Value("uavSourcePercent") / 100, Fragments: int(limits.Value("uavFragments")), CataloguePages: int(limits.Value("jmCataloguePages"))}
	saved.ExecutionLimits = limits.Clone()
}

// prepareRuntimeResume 保留可信漫画页或黄果账本，其他受控产物按原规则安全重置。
func (s *Service) prepareRuntimeResume(saved *savedOperation) error {
	target, err := s.operationStagingPath(saved.Operation.ID)
	if err != nil {
		return err
	}
	if _, err := os.Lstat(target); os.IsNotExist(err) {
		return nil
	} else if err != nil {
		return err
	}
	if saved.Request.Kind == "jmcomic" {
		return nil
	}
	if saved.Request.Kind == "uav" && saved.Request.UAVSite == "huangguo" && s.runtimeLimits().Value("uavResume") == 1 && saved.UAVResumeHash != "" {
		if resume, err := uavResumeStateWithLimits(target, s.runtimeLimits()); err != nil {
			return err
		} else if resume {
			return nil
		}
	}
	if err := cleanUAVCandidate(target); err != nil {
		return err
	}
	return os.Remove(target)
}

// runtimeDuration 将已校验秒数转换为有限时间，不接受无限等待。
func runtimeDuration(limits contract.DownloadLimits, key string) time.Duration {
	return time.Duration(limits.Value(key)) * time.Second
}
