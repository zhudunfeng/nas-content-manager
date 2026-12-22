package collectionworker

import (
	"crypto/subtle"
	"encoding/hex"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

// retryHTTP 仅重试已停止的失败或取消操作，清理范围固定为本意图的隔离目录。
func (s *Service) retryHTTP(w http.ResponseWriter, r *http.Request) {
	s.mu.Lock()
	defer s.mu.Unlock()
	saved, ok := s.ops[r.PathValue("id")]
	if !ok {
		failJSON(w, 404, "获取操作不存在")
		return
	}
	if _, active := s.active[saved.Operation.ID]; active {
		failJSON(w, 409, "原执行进程尚未退出，请稍后核对")
		return
	}
	if saved.Operation.State == "queued" || saved.Operation.State == "running" {
		writeJSON(w, 200, saved.Operation)
		return
	}
	if saved.Operation.State != "failed" && saved.Operation.State != "canceled" {
		failJSON(w, 409, "只有已确认停止的失败或取消操作能够重试")
		return
	}
	base := filepath.Join(s.config.DataDir, "staging")
	target := filepath.Join(base, saved.Operation.ID)
	absolute, err := s.operationStagingPath(saved.Operation.ID)
	if err != nil {
		failJSON(w, 409, "暂存目录归属无法确认")
		return
	}
	if _, err = os.Lstat(filepath.Join(s.config.DataDir, "complete", saved.Operation.ID)); !os.IsNotExist(err) {
		failJSON(w, 409, "操作存在发布目录，必须先核对结果")
		return
	}
	if int64(saved.Attempts) >= s.runtimeLimits().Value("maxAttempts") && !s.canRetryJMComicCatalogue(saved, absolute) {
		failJSON(w, 409, "此操作已达到当前执行次数上限，可调整下载设置或重新预览")
		return
	}
	if info, e := os.Lstat(target); e == nil {
		if !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			failJSON(w, 409, "暂存目录不是本操作普通目录")
			return
		}
		canonical, e := filepath.EvalSymlinks(target)
		if e != nil || !sameNativePath(absolute, canonical) {
			failJSON(w, 409, "暂存目录存在链接别名")
			return
		}
		switch {
		case saved.Request.Kind == "uav" && saved.Request.UAVSite == "huangguo":
			resume := false
			if s.runtimeLimits().Value("uavResume") == 1 && saved.UAVResumeHash != "" {
				var resumeErr error
				resume, resumeErr = uavResumeStateWithLimits(absolute, s.runtimeLimits())
				if resumeErr != nil {
					failJSON(w, 409, "黄果暂存含非预期文件，已停止重试")
					return
				}
			}
			if !resume {
				if cleanErr := cleanUAVCandidate(absolute); cleanErr != nil {
					failJSON(w, 500, "无法安全清理黄果失败暂存，请检查占用")
					return
				}
				if removeErr := os.Remove(absolute); removeErr != nil && !os.IsNotExist(removeErr) {
					failJSON(w, 500, "无法完成黄果暂存重置，请检查占用")
					return
				}
				saved.UAVResumeHash = ""
				s.logger.InfoContext(r.Context(), "黄果失败任务没有可复用分片，已准备全新下载", "operation", saved.Operation.ID)
			} else {
				s.logger.InfoContext(r.Context(), "黄果失败任务保留安全分片账本用于续传", "operation", saved.Operation.ID)
			}
		case saved.Request.Kind != "jmcomic":
			if os.RemoveAll(absolute) != nil {
				failJSON(w, 500, "无法清理本操作失败暂存，请检查占用")
				return
			}
		}
	} else if !os.IsNotExist(e) {
		failJSON(w, 409, "暂存目录状态无法确认")
		return
	}
	saved.Attempts++
	saved.Operation.State = "queued"
	saved.Operation.Message = "已明确重试原获取意图，等待执行"
	saved.Operation.UpdatedAt = time.Now().UTC().Format(time.RFC3339Nano)
	saved.Operation.Bytes = 0
	saved.Operation.JMComicProgress = nil
	saved.Operation.UAVProgress = nil
	saved.uavProgressSavedAt = time.Time{}
	saved.Operation.Files = saved.Operation.Files[:0]
	if err = s.saveLocked(&saved); err != nil {
		failJSON(w, 500, err.Error())
		return
	}
	s.ops[saved.Operation.ID] = saved
	if saved.Attempts == 4 {
		s.logger.InfoContext(r.Context(), "旧版漫画目录失败任务已使用一次恢复重试", "operation", saved.Operation.ID)
	}
	s.logger.InfoContext(r.Context(), "资源获取任务已明确重试", "operation", saved.Operation.ID, "attempt", saved.Attempts)
	writeJSON(w, 202, saved.Operation)
}

// updateUAVResumeHash 只更新当前运行任务的黄果播放清单摘要，避免覆盖并发进度或取消状态。
func (s *Service) updateUAVResumeHash(id string, hash string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	saved, ok := s.ops[id]
	if !ok || saved.Operation.State != "running" || saved.Request.Kind != "uav" || saved.Request.UAVSite != "huangguo" || len(hash) != 64 {
		return errors.New("黄果续传状态绑定已失效")
	}
	for _, char := range hash {
		if !((char >= '0' && char <= '9') || (char >= 'a' && char <= 'f')) {
			return errors.New("黄果续传摘要格式无效")
		}
	}
	saved.UAVResumeHash = hash
	if err := s.saveLocked(&saved); err != nil {
		return err
	}
	s.ops[id] = saved
	return nil
}

// operationStagingPath 校验操作 UUID 对应的暂存目录归属和真实目录类型。
func (s *Service) operationStagingPath(id string) (string, error) {
	base := filepath.Join(s.config.DataDir, "staging")
	target := filepath.Join(base, id)
	absolute, err := filepath.Abs(target)
	if err != nil || !within(base, absolute) || !safeOperationID(id) {
		return "", os.ErrInvalid
	}
	info, err := os.Lstat(target)
	if os.IsNotExist(err) {
		return absolute, nil
	}
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		return "", os.ErrInvalid
	}
	canonical, err := filepath.EvalSymlinks(target)
	if err != nil || !sameNativePath(absolute, canonical) {
		return "", os.ErrInvalid
	}
	return absolute, nil
}

// deleteOperationHTTP 仅删除已停止失败或取消的未发布操作及其专属暂存。
func (s *Service) deleteOperationHTTP(w http.ResponseWriter, r *http.Request) {
	var input struct {
		RequestHash string `json:"requestHash"` // 应用侧已核对的不可变获取意图摘要。
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	hashBytes, hashErr := hex.DecodeString(input.RequestHash)
	if hashErr != nil || len(hashBytes) != 32 || len(input.RequestHash) != 64 {
		failJSON(w, 400, "删除请求缺少有效的原始意图摘要")
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	id := r.PathValue("id")
	saved, ok := s.ops[id]
	if !ok {
		failJSON(w, 404, "获取操作不存在")
		return
	}
	if subtle.ConstantTimeCompare([]byte(input.RequestHash), []byte(saved.Operation.RequestHash)) != 1 {
		failJSON(w, 409, "原执行意图已改变，不能删除")
		return
	}
	if _, active := s.active[id]; active {
		failJSON(w, 409, "原执行进程尚未退出，不能删除")
		return
	}
	if saved.Operation.State != "failed" && saved.Operation.State != "canceled" {
		failJSON(w, 409, "只有已确认停止的失败或取消操作能够删除")
		return
	}
	if !safeOperationID(id) {
		failJSON(w, 409, "操作编号无效")
		return
	}
	complete := filepath.Join(s.config.DataDir, "complete", id)
	if _, err := os.Lstat(complete); !os.IsNotExist(err) {
		failJSON(w, 409, "操作存在发布目录，不能删除")
		return
	}
	staging, err := s.operationStagingPath(id)
	if err != nil {
		failJSON(w, 409, "暂存目录归属无法确认，不能删除")
		return
	}
	if _, err = os.Lstat(staging); err == nil {
		if err = os.RemoveAll(staging); err != nil {
			failJSON(w, 500, "失败任务暂存清理未完成，请稍后重试")
			return
		}
	} else if !os.IsNotExist(err) {
		failJSON(w, 409, "暂存目录状态无法确认，不能删除")
		return
	}
	statePath := filepath.Join(s.config.DataDir, "private-state", id+".json")
	if info, statErr := os.Lstat(statePath); statErr == nil {
		if !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || os.Remove(statePath) != nil {
			failJSON(w, 500, "失败任务执行记录清理未完成，请稍后重试")
			return
		}
	} else if !os.IsNotExist(statErr) {
		failJSON(w, 500, "失败任务执行记录状态无法确认")
		return
	}
	delete(s.ops, id)
	s.logger.InfoContext(r.Context(), "失败获取操作及专属暂存已删除", "operation", id, "kind", saved.Request.Kind)
	writeJSON(w, 200, map[string]bool{"removed": true})
}

// canRetryJMComicCatalogue 允许旧版目录误判耗尽次数且未开始写入的原漫画任务额外重试一次。
func (s *Service) canRetryJMComicCatalogue(saved savedOperation, target string) bool {
	if s.runtimeLimits().Value("legacyCatalogueRecovery") != 1 || saved.Attempts != 3 || saved.Request.Kind != "jmcomic" || saved.Operation.State != "failed" || saved.Operation.Message != jmcomicInvalidCatalogue || saved.Preview.JMComic == nil || saved.Operation.JMComicProgress != nil || len(saved.Operation.Files) != 0 || saved.Operation.Bytes != 0 {
		return false
	}
	// 旧任务必须没有任何检查点及阶段产物；只读取一个目录项就足以拒绝复用该例外。
	if _, err := os.Lstat(filepath.Join(s.config.DataDir, "private-state", "jmcomic", saved.Operation.ID)); !os.IsNotExist(err) {
		return false
	}
	info, err := os.Lstat(target)
	if os.IsNotExist(err) {
		return true
	}
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		return false
	}
	canonical, err := filepath.EvalSymlinks(target)
	if err != nil || !sameNativePath(target, canonical) {
		return false
	}
	dir, err := os.Open(target)
	if err != nil {
		return false
	}
	defer dir.Close()
	_, err = dir.Readdirnames(1)
	return err == io.EOF
}
