package collectionworker

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	contract "nas-content-manager/internal/collectioncontract"
	"nas-content-manager/internal/servicelog"
)

// savedOperation 私密持久记录将请求和公开响应一起原子写入专用目录。
type savedOperation struct {
	ExecutionLimits    contract.DownloadLimits   `json:"executionLimits,omitempty"`  // 本次执行资源策略，独立于原始请求摘要。
	RestartRequested   bool                      `json:"restartRequested,omitempty"` // 等待自有进程退出后按新策略恢复。
	RuntimeResumes     int                       `json:"runtimeResumes,omitempty"`   // 设置更新引起的安全恢复次数，不计入用户尝试。
	Request            contract.OperationRequest `json:"request"`                    // 不公开的获准请求。
	Operation          contract.Operation        `json:"operation"`                  // 可回显的脱敏状态。
	Preview            contract.Preview          `json:"preview"`                    // 提交时锁定的来源版本与内容身份。
	Attempts           int                       `json:"attempts"`                   // 本意图已明确启动的执行次数，最多三次。
	UAVResumeHash      string                    `json:"uavResumeHash,omitempty"`    // 黄果HLS续传绑定的安全播放清单摘要，不保存清单或签名地址。
	uavProgressSavedAt time.Time                 // 视频进度上次尝试持久化的时间，只用于本次进程节流。
}

// savedPreview 保存有效预览及其绑定输入，服务退出后需要重新预览。
type savedPreview struct {
	SettingsRevision string                  // 生成预览时的运行策略修订。
	Request          contract.PreviewRequest // 固定参数快照。
	Response         contract.Preview        // 对外预览。
	Until            time.Time               // 自动过期时间。
}

// Service 管理本实例持久操作、有限执行并发和受控网络代理。
type Service struct {
	downloadRuntime downloadRuntime               // 原子不可变资源策略快照。
	queryActive     int                           // 搜索预览动态准入计数，由mu保护。
	queryCancels    map[string]context.CancelFunc // 设置变更时取消旧策略下只读查询，由mu保护。
	config          Config                        // 已验证的部署参数。
	logger          *slog.Logger                  // 脱敏中文业务日志。
	serviceLogs     *servicelog.Store             // 专用数据根租约内的有界脱敏日志。
	token           string                        // 专用认证令牌，不输出日志。
	instanceID      string                        // 持久实例身份。
	ctx             context.Context               // 服务生命周期。
	cancel          context.CancelFunc            // 关闭准入和执行。
	mu              sync.Mutex                    // 保护操作、预览和执行句柄。
	ops             map[string]savedOperation     // 有界持久操作索引。
	previews        map[string]savedPreview       // 有界临时预览。
	active          map[string]context.CancelFunc // 当前归属操作的取消句柄。
	wg              sync.WaitGroup                // 等待全部获取和后台请求退出。
	proxy           *publicProxy                  // 所有网页工具请求使用的有界公共网络代理。
	privateProxy    *publicProxy                  // 仅显式授权固定插件使用的独立私网代理。
	ytdlp           string                        // 已探测固定网页工具。
	rclone          string                        // 已探测固定复制工具。
	ffmpeg          string                        // 已探测固定后处理工具。
	ytdlpVersion    string                        // 非私密版本说明。
	rcloneVersion   string                        // 非私密版本说明。
	jmcomicPython   string                        // 已解析且通过固定版本探测的受信Python。
	jmcomicReason   string                        // 本地运行时不可用的脱敏中文原因，不含真实路径。
	uavPython       string                        // 已通过固定版本探测的视频插件独立解释器。
	uavReason       string                        // 视频运行时或工具不可用的脱敏中文原因，不含解释器路径或工具原文。
	lease           *workerLease                  // 专用数据根独占锁。
	closing         bool                          // 已关闭HTTP处理器准入。
	requests        sync.WaitGroup                // 已获准处理器数量，保护退出后的文件和锁释放。
	closeOnce       sync.Once                     // 保证关闭过程只执行一次。
	closeErr        error                         // 完整退出的持久错误结果。
}

// Run 启动窄协议HTTP服务，并在退出时等待自有执行进程与请求释放。
func Run(ctx context.Context, config Config, logger *slog.Logger) error {
	listener, err := net.Listen("tcp", config.Addr)
	if err != nil {
		return fmt.Errorf("获取服务监听失败")
	}
	return runWithListener(ctx, config, logger, listener, nil)
}

// runWithListener 接管真实监听器，在完整初始化后就绪，并保留服务与进程回收错误。
func runWithListener(ctx context.Context, config Config, logger *slog.Logger, listener net.Listener, ready func(*Service, string) error) (result error) {
	defer listener.Close()
	service, err := New(ctx, config, logger)
	if err != nil {
		return err
	}
	defer func() { result = errors.Join(result, service.Close()) }()
	server := &http.Server{Handler: service.Handler(), ReadHeaderTimeout: 10 * time.Second, ReadTimeout: 30 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16 << 10, BaseContext: func(net.Listener) context.Context { return service.ctx }}
	defer server.Close()
	done := make(chan error, 1)
	go func() { done <- server.Serve(listener) }()
	if ready != nil {
		if err = ready(service, listener.Addr().String()); err != nil {
			return err
		}
	}
	service.logger.Info("资源获取服务已启动", "addr", listener.Addr().String(), "instance", service.instanceID)
	select {
	case <-ctx.Done():
	case err = <-done:
		if !errors.Is(err, http.ErrServerClosed) {
			return err
		}
		return nil
	}
	service.cancel()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err = server.Shutdown(shutdownCtx); err != nil {
		_ = server.Close()
		return fmt.Errorf("获取服务请求未能完整退出")
	}
	return nil
}

// New 建立独占数据根和执行器，恢复操作只对账、不自动重发不确定请求。
func New(ctx context.Context, config Config, logger *slog.Logger) (*Service, error) {
	if logger == nil {
		logger = slog.Default()
	}
	if err := os.MkdirAll(config.DataDir, 0700); err != nil {
		return nil, fmt.Errorf("无法建立获取服务数据根")
	}
	canonical, err := filepath.EvalSymlinks(config.DataDir)
	if err != nil || !sameNativePath(config.DataDir, canonical) {
		return nil, fmt.Errorf("获取服务数据根不能包含链接别名")
	}
	for _, part := range []string{"", "private-state", "staging", "complete", "probes"} {
		p := filepath.Join(config.DataDir, part)
		if err := os.MkdirAll(p, 0700); err != nil {
			return nil, fmt.Errorf("无法建立获取服务数据目录")
		}
		info, err := os.Lstat(p)
		if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return nil, fmt.Errorf("获取服务数据目录不能是链接")
		}
		if err = os.Chmod(p, 0700); err != nil {
			return nil, fmt.Errorf("获取服务数据目录无法收紧权限")
		}
	}
	lease, err := lockWorker(config.DataDir)
	if err != nil {
		return nil, err
	}
	serviceLogs, logger := servicelog.New("collection-worker", filepath.Join(config.DataDir, "service-logs"), logger)
	token, err := ensureToken(config.TokenFile)
	if err != nil {
		_ = serviceLogs.Close()
		lease.Close()
		return nil, err
	}
	workCtx, cancel := context.WithCancel(ctx)
	s := &Service{config: config, logger: logger, serviceLogs: serviceLogs, token: token, ctx: workCtx, cancel: cancel, ops: map[string]savedOperation{}, previews: map[string]savedPreview{}, active: map[string]context.CancelFunc{}, lease: lease}
	s.instanceID, err = loadInstanceID(config.DataDir)
	if err != nil {
		s.Close()
		return nil, err
	}
	if err = s.loadDownloadSettings(); err != nil {
		s.Close()
		return nil, err
	}
	s.initWebTools()
	s.rclone = toolPath(config.Rclone)
	s.rcloneVersion = s.version(s.rclone, "version")
	if s.rcloneVersion == "" {
		s.rclone = ""
	}
	s.proxy, err = newPublicProxy(workCtx)
	if err != nil {
		s.Close()
		return nil, fmt.Errorf("无法建立网页请求策略代理")
	}
	s.privateProxy, err = newNetworkProxy(workCtx, true)
	if err != nil {
		s.Close()
		return nil, fmt.Errorf("无法建立插件NAS私网授权代理")
	}
	s.proxy.setRuntimeLimits(s.runtimeLimits())
	s.privateProxy.setRuntimeLimits(s.runtimeLimits())
	s.initJMComic()
	s.initUAV()
	entries, err := os.ReadDir(filepath.Join(config.DataDir, "private-state"))
	if err != nil {
		s.Close()
		return nil, fmt.Errorf("无法恢复获取服务状态")
	}
	for _, entry := range entries {
		if !strings.HasSuffix(entry.Name(), ".json") || entry.IsDir() {
			continue
		}
		if len(s.ops) >= 1000000 {
			s.Close()
			return nil, fmt.Errorf("获取历史超过可分配记录范围，请先按保留策略归档")
		}
		p := filepath.Join(config.DataDir, "private-state", entry.Name())
		info, statErr := os.Lstat(p)
		if statErr != nil || !info.Mode().IsRegular() || info.Size() > 256<<20 {
			s.Close()
			return nil, fmt.Errorf("获取历史文件不安全")
		}
		data, readErr := os.ReadFile(p)
		var saved savedOperation
		if readErr != nil || json.Unmarshal(data, &saved) != nil || !safeOperationID(saved.Operation.ID) || saved.Request.ID != saved.Operation.ID {
			s.Close()
			return nil, fmt.Errorf("获取历史文件损坏，需要恢复备份")
		}
		if saved.Operation.State == "running" || saved.Operation.State == "canceling" {
			saved.RestartRequested = false
			saved.Operation.State = "recovery_required"
			saved.Operation.Message = "执行端重启，旧操作结果待核对；未自动重新获取"
		}
		if saved.Operation.State == "publishing" {
			s.recoverPublish(&saved)
		}
		if err = s.saveLocked(&saved); err != nil {
			s.Close()
			return nil, err
		}
		s.ops[saved.Operation.ID] = saved
	}
	s.wg.Add(1)
	go s.scheduler()
	return s, nil
}

// Close 停止本实例执行并等待写句柄释放，数据和源文件保留。
func (s *Service) Close() error {
	s.closeOnce.Do(func() {
		s.mu.Lock()
		s.closing = true
		s.cancel()
		s.mu.Unlock()
		if s.proxy != nil {
			s.proxy.Close()
		}
		if s.privateProxy != nil {
			s.privateProxy.Close()
		}
		s.requests.Wait()
		s.wg.Wait()
		if s.serviceLogs != nil {
			s.closeErr = errors.Join(s.closeErr, s.serviceLogs.Close())
		}
		if s.lease != nil {
			s.closeErr = errors.Join(s.closeErr, s.lease.Close())
		}
	})
	return s.closeErr
}

// Handler 注册固定接口，并使用独立令牌和严格请求预算。
func (s *Service) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) { writeJSON(w, 200, map[string]bool{"ok": true}) })
	mux.HandleFunc("GET /v1/capabilities", s.capabilitiesHTTP)
	mux.HandleFunc("GET /v1/logs", s.logsHTTP)
	mux.HandleFunc("GET /v1/settings", s.getDownloadSettings)
	mux.HandleFunc("PUT /v1/settings", s.putDownloadSettings)
	mux.HandleFunc("POST /v1/previews", s.previewHTTP)
	mux.HandleFunc("POST /v1/jmcomic/search", s.jmcomicSearchHTTP)
	mux.HandleFunc("POST /v1/jmcomic/cover", s.jmcomicCoverHTTP)
	mux.HandleFunc("POST /v1/jmcomic/addresses", s.jmcomicAddressesHTTP)
	mux.HandleFunc("POST /v1/uav/search", s.uavSearchHTTP)
	mux.HandleFunc("POST /v1/operations", s.startHTTP)
	mux.HandleFunc("GET /v1/operations", s.listHTTP)
	mux.HandleFunc("GET /v1/operations/{id}", s.operationHTTP)
	mux.HandleFunc("POST /v1/operations/{id}/cancel", s.cancelHTTP)
	mux.HandleFunc("POST /v1/operations/{id}/publish", s.publishHTTP)
	mux.HandleFunc("POST /v1/operations/{id}/retry", s.retryHTTP)
	mux.HandleFunc("DELETE /v1/operations/{id}", s.deleteOperationHTTP)
	mux.HandleFunc("GET /v1/probe", s.probeHTTP)
	mux.HandleFunc("DELETE /v1/probe", s.probeHTTP)
	return servicelog.MiddlewareWithRequestPolicy(s.logger, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		if r.URL.Path != "/healthz" {
			auth := r.Header.Get("Authorization")
			token := strings.TrimPrefix(auth, "Bearer ")
			if !strings.HasPrefix(auth, "Bearer ") || subtle.ConstantTimeCompare([]byte(token), []byte(s.token)) != 1 {
				failJSON(w, 401, "获取服务认证失败")
				return
			}
		}
		s.mu.Lock()
		if s.closing || s.ctx.Err() != nil {
			s.mu.Unlock()
			failJSON(w, 503, "获取服务正在退出")
			return
		}
		s.requests.Add(1)
		s.mu.Unlock()
		defer s.requests.Done()
		state := s.runtimeState()
		ctx, cancel := context.WithCancel(context.WithValue(r.Context(), downloadContextKey{}, state.Values))
		ctx = context.WithValue(ctx, downloadRevisionKey{}, state.Revision)
		if r.Method == http.MethodPost && (r.URL.Path == "/v1/previews" || r.URL.Path == "/v1/jmcomic/search" || r.URL.Path == "/v1/uav/search" || r.URL.Path == "/v1/jmcomic/addresses" || r.URL.Path == "/v1/jmcomic/cover") {
			id := rand.Text()
			s.mu.Lock()
			if s.queryCancels == nil {
				s.queryCancels = map[string]context.CancelFunc{}
			}
			s.queryCancels[id] = cancel
			if state.Revision != s.runtimeState().Revision {
				cancel()
			}
			s.mu.Unlock()
			defer func() { s.mu.Lock(); delete(s.queryCancels, id); s.mu.Unlock() }()
		}
		stop := context.AfterFunc(s.ctx, cancel)
		defer func() { stop(); cancel() }()
		// 保持当前同步入口的请求指针，让外层追踪中间件读到ServeMux匹配的固定路由模板。
		*r = *r.WithContext(ctx)
		bodyLimit := int64(64 << 10)
		if r.Method == http.MethodPost && r.URL.Path == "/v1/previews" {
			bodyLimit = max(bodyLimit, state.Values.Value("jmInputBytes"))
		}
		if r.Method == http.MethodPost && r.URL.Path == "/v1/operations" {
			// 原已受理的长选章请求需要在设置缩小后仍可按原UUID对账；新请求仍受有效预览约束。
			bodyLimit = 1 << 20
		}
		r.Body = http.MaxBytesReader(w, r.Body, bodyLimit)
		mux.ServeHTTP(w, r)
	}), "collection-worker", servicelog.RemoteRequestLogPolicy)
}

// logsHTTP 在既有Bearer认证和关闭准入内返回本执行端的有限安全日志。
func (s *Service) logsHTTP(w http.ResponseWriter, r *http.Request) {
	values, err := url.ParseQuery(r.URL.RawQuery)
	if err != nil {
		failJSON(w, http.StatusBadRequest, "日志筛选参数编码无效")
		return
	}
	query, err := servicelog.ParseQuery(values)
	if err != nil {
		failJSON(w, http.StatusBadRequest, "日志筛选参数无效")
		return
	}
	if s.serviceLogs == nil {
		failJSON(w, http.StatusServiceUnavailable, "获取服务日志暂不可用")
		return
	}
	query.RequestPolicy = servicelog.RemoteRequestLogPolicy(r, "collection-worker")
	writeJSON(w, http.StatusOK, s.serviceLogs.Query(query))
}

// capabilitiesHTTP 返回当前真实工具和来源能力，不自动安装或启动工具。
func (s *Service) capabilitiesHTTP(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, 200, s.Capabilities())
}

// Capabilities 生成不含真实来源路径和秘密的执行端能力。
func (s *Service) Capabilities() contract.Capabilities {
	state := s.runtimeState()
	limits := state.Values
	webReady := s.ytdlp != "" && s.ffmpeg != ""
	remoteReady := s.rclone != "" && regularPrivateConfig(s.config.RcloneConfigFile)
	webReason := ""
	if !webReady {
		webReason = "未配置可运行的yt-dlp或ffmpeg"
	}
	remoteReason := ""
	if !remoteReady {
		remoteReason = "未配置可运行的rclone及其专用配置"
	}
	sources := []contract.Source{}
	for _, src := range s.config.Sources {
		sources = append(sources, contract.Source{ID: src.ID, Kind: src.Kind, Name: src.Name})
	}
	return contract.Capabilities{Version: contract.Version, InstanceID: s.instanceID, Capabilities: []contract.Capability{{Kind: "web", Available: webReady, Reason: webReason, Version: s.ytdlpVersion}, {Kind: "remote", Available: remoteReady, Reason: remoteReason, Version: s.rcloneVersion}, {Kind: "local", Available: true, Reason: "", Version: "native-copy-v1"}, s.jmcomicCapability(), s.uavCapability()}, Sources: sources, MaxBytes: limits.Value("maxBytes"), MaxFiles: int(limits.Value("maxFiles")), JMComicMaxPages: int(limits.Value("jmCataloguePages")), DownloadLimits: limits.Clone(), SettingsRevision: state.Revision}
}

// startHTTP 先检查幂等记录，再在有效预览和预算约束下保存待执行意图。
func (s *Service) startHTTP(w http.ResponseWriter, r *http.Request) {
	var input contract.OperationRequest
	if !decodeJSON(w, r, &input) {
		return
	}
	if !safeOperationID(input.ID) {
		failJSON(w, 400, "操作标识必须为安全UUID")
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	limits := s.runtimeLimits().Clone()
	previous, exists := s.ops[input.ID]
	// 已受理的原UUID必须先按原预算对账，后续设置缩小不能把未知结果误判为新请求。
	if exists {
		limits["maxBytes"] = max(limits.Value("maxBytes"), previous.Request.MaxBytes)
		limits["maxFiles"] = max(limits.Value("maxFiles"), int64(previous.Request.MaxFiles))
		limits["jmCataloguePages"] = max(limits.Value("jmCataloguePages"), int64(previous.Request.MaxFiles))
		if input.MaxBytes == 0 {
			input.MaxBytes = previous.Request.MaxBytes
		}
		if input.MaxFiles == 0 {
			input.MaxFiles = previous.Request.MaxFiles
		}
	}
	previewRequest := requestPreview(input)
	if err := s.validateRequestWithLimits(&previewRequest, limits); err != nil {
		failJSON(w, 400, err.Error())
		return
	}
	input.MaxBytes = previewRequest.MaxBytes
	input.MaxFiles = previewRequest.MaxFiles
	input.Profile = previewRequest.Profile
	input.Path = previewRequest.Path
	input.VideoID = previewRequest.VideoID
	input.UAVURL = previewRequest.UAVURL
	if saved, ok := s.ops[input.ID]; ok {
		canonicalJMComicSelection(&input, saved.Request.ChapterIDs)
		hash := requestHash(input)
		if saved.Operation.RequestHash != hash {
			failJSON(w, 409, "同一操作标识已绑定其他获取意图")
			return
		}
		writeJSON(w, 200, saved.Operation)
		return
	}
	if int64(len(s.ops)) >= s.runtimeLimits().Value("maxOperations") {
		failJSON(w, 409, "获取任务记录已达当前容量，请调整下载设置或按保留策略归档")
		return
	}
	p, ok := s.previews[input.PreviewID]
	if ok {
		canonicalJMComicSelection(&input, p.Request.ChapterIDs)
		previewRequest.ChapterIDs = input.ChapterIDs
	}
	if !ok || p.SettingsRevision != s.runtimeState().Revision || time.Now().After(p.Until) || previewHash(p.Request) != previewHash(previewRequest) {
		failJSON(w, 409, "预览已过期或参数改变，请重新预览")
		return
	}
	if input.Kind == "jmcomic" && p.Response.JMComic != nil && (p.Response.JMComic.OverBudget || p.Response.JMComic.PageCount > input.MaxFiles) {
		failJSON(w, 422, "漫画选择超过页数预算，请减少章节后重新预览")
		return
	}
	hash := requestHash(input)
	stamp := time.Now().UTC().Format(time.RFC3339Nano)
	op := contract.Operation{ID: input.ID, Kind: input.Kind, State: "queued", Message: "已登记获取意图，等待执行", CreatedAt: stamp, UpdatedAt: stamp, RelativeDir: "staging/" + input.ID, Files: []contract.File{}, RequestHash: hash}
	saved := savedOperation{Request: input, Operation: op, Preview: p.Response, Attempts: 1}
	if err := s.saveLocked(&saved); err != nil {
		failJSON(w, 500, err.Error())
		return
	}
	s.ops[input.ID] = saved
	s.logger.InfoContext(r.Context(), "资源获取任务已登记", "operation", input.ID, "kind", input.Kind)
	writeJSON(w, 202, op)
}

// operationHTTP 返回操作事实，未找到的标识不会创建新任务。
func (s *Service) operationHTTP(w http.ResponseWriter, r *http.Request) {
	s.mu.Lock()
	saved, ok := s.ops[r.PathValue("id")]
	s.mu.Unlock()
	if !ok {
		failJSON(w, 404, "获取操作不存在")
		return
	}
	writeJSON(w, 200, saved.Operation)
}

// listHTTP 返回有界操作快照，客户端可通过稳定标识继续对账。
func (s *Service) listHTTP(w http.ResponseWriter, r *http.Request) {
	limit := 100
	if v := r.URL.Query().Get("limit"); v != "" {
		n, e := strconv.Atoi(v)
		if e != nil || n < 1 || n > 100 {
			failJSON(w, 400, "列表数量需要在1至100之间")
			return
		}
		limit = n
	}
	s.mu.Lock()
	ops := make([]contract.Operation, 0, len(s.ops))
	for _, saved := range s.ops {
		ops = append(ops, saved.Operation)
	}
	s.mu.Unlock()
	sort.Slice(ops, func(i, j int) bool { return ops[i].CreatedAt > ops[j].CreatedAt })
	if len(ops) > limit {
		ops = ops[:limit]
	}
	writeJSON(w, 200, ops)
}

// cancelHTTP 持久记录取消意图，执行句柄退出前不报告取消完成。
func (s *Service) cancelHTTP(w http.ResponseWriter, r *http.Request) {
	s.mu.Lock()
	defer s.mu.Unlock()
	saved, ok := s.ops[r.PathValue("id")]
	if !ok {
		failJSON(w, 404, "获取操作不存在")
		return
	}
	if saved.Operation.State == "published" || saved.Operation.State == "publishing" {
		failJSON(w, 409, "产物已发布或正在发布，不能撤销获取")
		return
	}
	if saved.Operation.State == "recovery_required" {
		failJSON(w, 409, "旧执行结果尚未确认，不能通过取消绕过对账")
		return
	}
	if cancel, active := s.active[saved.Operation.ID]; active {
		saved.Operation.State = "canceling"
		saved.Operation.Message = "正在停止本操作执行进程"
		if err := s.saveLocked(&saved); err != nil {
			failJSON(w, 500, err.Error())
			return
		}
		s.ops[saved.Operation.ID] = saved
		cancel()
	} else {
		saved.Operation.State = "canceled"
		saved.Operation.Message = "已取消，源文件和已取得数据保留"
		if err := s.saveLocked(&saved); err != nil {
			failJSON(w, 500, err.Error())
			return
		}
		s.ops[saved.Operation.ID] = saved
	}
	writeJSON(w, 200, saved.Operation)
}

// scheduler 仅启动已持久登记的排队操作，不恢复结果不确定的执行。
func (s *Service) scheduler() {
	defer s.wg.Done()
	ticker := time.NewTicker(300 * time.Millisecond)
	defer ticker.Stop()
	for {
		select {
		case <-s.ctx.Done():
			return
		case <-ticker.C:
			s.mu.Lock()
			for id, saved := range s.ops {
				if len(s.active) >= int(s.runtimeLimits().Value("maxConcurrent")) {
					break
				}
				if saved.Operation.State != "queued" {
					continue
				}
				ctx, cancel := context.WithCancel(s.ctx)
				s.setExecutionBudgetLocked(&saved)
				ctx = context.WithValue(ctx, downloadContextKey{}, saved.ExecutionLimits)
				ctx = context.WithValue(ctx, downloadIdentityKey{}, saved.Operation.RequestHash)
				saved.Operation.State = "running"
				saved.Operation.Message = "正在获取资源"
				if err := s.saveLocked(&saved); err != nil {
					cancel()
					continue
				}
				s.ops[id] = saved
				s.active[id] = cancel
				s.wg.Add(1)
				go s.execute(ctx, saved)
			}
			s.mu.Unlock()
		}
	}
}

// execute 在锁外执行I/O，返回后按当前取消意图提交事实。
func (s *Service) execute(ctx context.Context, saved savedOperation) {
	defer s.wg.Done()
	id := saved.Operation.ID
	files, err := s.acquire(ctx, saved)
	s.mu.Lock()
	defer s.mu.Unlock()
	current := s.ops[id]
	cancel := s.active[id]
	delete(s.active, id)
	if cancel != nil {
		cancel()
	}
	if current.RestartRequested && current.Operation.State == "running" && s.ctx.Err() == nil {
		// acquire返回意味着进程树和监控均已退出，才允许同任务重新排队。
		if errors.Is(err, errUAVProcess) {
			current.RestartRequested = false
			current.Operation.State = "recovery_required"
			current.Operation.Message = "旧进程尚未完整退出，下载设置恢复已暂停"
		} else if resumeErr := s.prepareRuntimeResume(&current); resumeErr != nil {
			current.RestartRequested = false
			current.Operation.State = "failed"
			current.Operation.Message = safeExecutionError(resumeErr)
		} else {
			current.RestartRequested = false
			current.RuntimeResumes++
			current.Operation.State = "queued"
			current.Operation.Message = "当前阶段已安全停止，等待使用新下载设置恢复"
			current.Operation.JMComicProgress = nil
			current.Operation.UAVProgress = nil
			current.Operation.Bytes = 0
			current.Operation.Files = []contract.File{}
		}
		if saveErr := s.saveLocked(&current); saveErr != nil {
			s.logger.ErrorContext(ctx, "下载设置恢复事实暂未保存，调度前将再次持久化", "operation", id)
		}
		// 旧进程已确认退出，内存不能保留伪活动状态；调度器先保存running后才启动新进程。
		s.ops[id] = current
		return
	}
	current.RestartRequested = false
	if err == nil && current.Operation.State != "canceling" {
		current.Operation.State = "acquired"
		current.Operation.Message = "获取完成，等待控制面验证发布"
		current.Operation.Files = files
		for _, f := range files {
			current.Operation.Bytes += f.Size
		}
	}
	wasCanceling := current.Operation.State == "canceling"
	if err != nil {
		current.Operation.State = "failed"
		current.Operation.Message = safeExecutionError(err)
	}
	if wasCanceling || errors.Is(err, context.Canceled) {
		current.Operation.State = "canceled"
		current.Operation.Message = "操作已取消，源文件和暂存数据保留"
	}
	if errors.Is(err, errUAVProcess) {
		// 用户取消也不能越过完整退出屏障，不允许以canceled状态开启第二次执行。
		current.Operation.State = "recovery_required"
		current.Operation.Message = "执行进程尚未确认完整退出，保留数据并暂停重试"
	}
	if s.ctx.Err() != nil && err != nil {
		current.Operation.State = "recovery_required"
		current.Operation.Message = "获取服务退出，保留数据并等待显式对账"
	}
	if saveErr := s.saveLocked(&current); saveErr != nil {
		s.logger.ErrorContext(ctx, "资源获取状态保存失败", "operation", id)
		s.ops[id] = current
		return
	}
	s.ops[id] = current
	if saved.Operation.Kind == "jmcomic" && current.Operation.State == "failed" {
		s.logger.WarnContext(ctx, "漫画获取未完成", "operation", id, "reason", current.Operation.Message)
	}
	s.logger.InfoContext(ctx, "资源获取阶段已结束", "operation", id, "state", current.Operation.State)
}

// saveLocked 在专属目录原子落盘意图和状态，调用方必须持有操作锁。
func (s *Service) saveLocked(saved *savedOperation) error {
	saved.Operation.UpdatedAt = time.Now().UTC().Format(time.RFC3339Nano)
	data, err := json.Marshal(saved)
	if err != nil {
		return fmt.Errorf("获取状态无法编码")
	}
	return atomicFile(filepath.Join(s.config.DataDir, "private-state", saved.Operation.ID+".json"), data)
}

// atomicFile 写入有界临时文件、同步并原子替换，仅用于本实例私密元数据。
func atomicFile(path string, data []byte) error {
	f, err := os.CreateTemp(filepath.Dir(path), ".pending-")
	if err != nil {
		return fmt.Errorf("获取状态无法写入")
	}
	name := f.Name()
	defer os.Remove(name)
	if err = f.Chmod(0600); err == nil {
		_, err = f.Write(data)
	}
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil || closeErr != nil {
		return fmt.Errorf("获取状态无法持久化")
	}
	if err = os.Rename(name, path); err != nil {
		return fmt.Errorf("获取状态无法原子提交")
	}
	return nil
}

// loadInstanceID 返回持久实例标识，目录归属不会随服务重启改变。
func loadInstanceID(root string) (string, error) {
	p := filepath.Join(root, "private-state", "instance")
	data, err := os.ReadFile(p)
	if err == nil && safeID.MatchString(strings.TrimSpace(string(data))) {
		return strings.TrimSpace(string(data)), nil
	}
	if err != nil && !os.IsNotExist(err) {
		return "", fmt.Errorf("无法读取执行端身份")
	}
	id := rand.Text()
	if err = atomicFile(p, []byte(id)); err != nil {
		return "", err
	}
	return id, nil
}

// safeOperationID 只允许UUID形状的幂等标识，不允许路径字符。
func safeOperationID(id string) bool {
	if len(id) != 36 {
		return false
	}
	for i, c := range id {
		if i == 8 || i == 13 || i == 18 || i == 23 {
			if c != '-' {
				return false
			}
		} else if !((c >= 'a' && c <= 'f') || (c >= '0' && c <= '9')) {
			return false
		}
	}
	return true
}

// requestPreview 从不可变获取意图抽取预览绑定字段。
func requestPreview(r contract.OperationRequest) contract.PreviewRequest {
	return contract.PreviewRequest{Kind: r.Kind, URL: r.URL, Profile: r.Profile, SourceID: r.SourceID, Path: r.Path, MaxBytes: r.MaxBytes, MaxFiles: r.MaxFiles, AlbumID: r.AlbumID, UAVSite: r.UAVSite, VideoID: r.VideoID, ChapterIDs: r.ChapterIDs, UAVOptions: r.UAVOptions, UAVURL: r.UAVURL, AllowPrivate: r.AllowPrivate, JMComicAddresses: r.JMComicAddresses}
}

// canonicalJMComicSelection 在集合完全相同时复用已冻结的上游顺序，不改变全本的旧意图。
func canonicalJMComicSelection(input *contract.OperationRequest, frozen []string) {
	if input.Kind != "jmcomic" || len(input.ChapterIDs) == 0 || len(input.ChapterIDs) != len(frozen) {
		return
	}
	seen := make(map[string]bool, len(input.ChapterIDs))
	for _, id := range input.ChapterIDs {
		seen[id] = true
	}
	for _, id := range frozen {
		if !seen[id] {
			return
		}
	}
	input.ChapterIDs = append([]string{}, frozen...)
}

// requestHash 不把短期预览令牌作为业务意图身份。
func requestHash(r contract.OperationRequest) string {
	r.PreviewID = ""
	data, _ := json.Marshal(r)
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

// previewHash 对规范化的输入预算和来源版本计算不可逆摘要。
func previewHash(r contract.PreviewRequest) string {
	data, _ := json.Marshal(r)
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

// decodeJSON 严格限制字段及单一JSON对象，不接受尾随数据。
func decodeJSON(w http.ResponseWriter, r *http.Request, target any) bool {
	d := json.NewDecoder(r.Body)
	d.DisallowUnknownFields()
	if d.Decode(target) != nil {
		failJSON(w, 400, "请求内容或字段无效")
		return false
	}
	var extra any
	if d.Decode(&extra) != io.EOF {
		failJSON(w, 400, "请求包含多余内容")
		return false
	}
	return true
}

// writeJSON 用统一JSON和显式状态响应窄协议。
func writeJSON(w http.ResponseWriter, status int, value any) {
	servicelog.WriteJSON(w, status, value)
}

// failJSON 返回安全中文错误，不能直接回显工具stderr。
func failJSON(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, contract.Error{Error: message})
}
