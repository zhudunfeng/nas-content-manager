package collectionworker

import (
	"bytes"
	"io"
	"strconv"
	"strings"
	"time"

	contract "nas-content-manager/internal/collectioncontract"
)

// uavProgressTemplate 只输出固定状态和数值，不把文件名、网址和认证信息放进进度协议。
const uavProgressTemplate = "download:UAV_PROGRESS\t%(progress.status)s\t%(progress.downloaded_bytes|0)s\t%(progress.total_bytes|0)s\t%(progress.fragment_index|0)s\t%(progress.fragment_count|0)s"

// uavProgressOutput 流式消费下载进度；普通工具输出仍使用原有累计预算。
type uavProgressOutput struct {
	pending      []byte                     // 至多4096字节的当前行，不累计保存历史进度。
	dropping     bool                       // 超长固定进度行丢弃至下一换行后恢复。
	ordinary     *limitedOutput             // 非进度标准输出的原有64KiB边界。
	maxBytes     int64                      // 当前线路允许的传输字节上限。
	maxFragments int                        // 当前执行快照允许的有限片段数量。
	consume      func(contract.UAVProgress) // 已严格校验的数值快照回调，不接收原文。
}

// Write 接受任意管道分块，超长进度行不会破坏后续正常行或随时长增长内存。
func (output *uavProgressOutput) Write(data []byte) (int, error) {
	written := len(data)
	for len(data) > 0 {
		index := bytes.IndexByte(data, '\n')
		part := data
		if index >= 0 {
			part = data[:index]
		}
		if !output.dropping {
			if len(output.pending)+len(part) > 4096 {
				prefix := append(append([]byte{}, output.pending...), part[:min(len(part), 32)]...)
				if !bytes.HasPrefix(prefix, []byte("UAV_PROGRESS\t")) {
					return 0, io.ErrShortBuffer
				}
				output.pending = output.pending[:0]
				output.dropping = true
			} else {
				output.pending = append(output.pending, part...)
			}
		}
		if index < 0 {
			break
		}
		if !output.dropping {
			if err := output.flush(); err != nil {
				return 0, err
			}
		}
		output.pending = output.pending[:0]
		output.dropping = false
		data = data[index+1:]
	}
	return written, nil
}

// flush 仅公开固定白名单字段，畸形进度行被消费而不降级保存原始内容。
func (output *uavProgressOutput) flush() error {
	line := strings.TrimSuffix(string(output.pending), "\r")
	if strings.HasPrefix(line, "UAV_PROGRESS\t") {
		if progress, ok := parseUAVToolProgressWithLimit(line, output.maxBytes, output.maxFragments); ok {
			output.consume(progress)
		}
		return nil
	}
	_, err := output.ordinary.Write(append(append([]byte{}, output.pending...), '\n'))
	return err
}

// finish 消费工具正常退出前没有换行的最后一条有界消息。
func (output *uavProgressOutput) finish() error {
	if output.dropping || len(output.pending) == 0 {
		return nil
	}
	err := output.flush()
	output.pending = output.pending[:0]
	return err
}

// parseUAVToolProgress 严格读取固定TSV数字，不接受估算总量、NA、负数或非整数。
func parseUAVToolProgress(line string, maxBytes int64) (contract.UAVProgress, bool) {
	return parseUAVToolProgressWithLimit(line, maxBytes, 20000)
}

// parseUAVToolProgressWithLimit 在固定进度协议内接受本次设置允许的片段数量。
func parseUAVToolProgressWithLimit(line string, maxBytes int64, maxFragments int) (contract.UAVProgress, bool) {
	if maxFragments == 0 {
		maxFragments = 20000
	}
	parts := strings.Split(line, "\t")
	if len(parts) != 6 || parts[0] != "UAV_PROGRESS" || (parts[1] != "downloading" && parts[1] != "finished") {
		return contract.UAVProgress{}, false
	}
	numbers := [4]int64{}
	for index, field := range parts[2:] {
		if field == "" || len(field) > 19 {
			return contract.UAVProgress{}, false
		}
		for _, digit := range field {
			if digit < '0' || digit > '9' {
				return contract.UAVProgress{}, false
			}
		}
		value, err := strconv.ParseInt(field, 10, 64)
		if err != nil {
			return contract.UAVProgress{}, false
		}
		numbers[index] = value
	}
	progress := contract.UAVProgress{Stage: "downloading", DownloadedBytes: numbers[0], TotalBytes: numbers[1], CompletedFragments: int(numbers[2]), TotalFragments: int(numbers[3])}
	if maxBytes < 1 || progress.DownloadedBytes > maxBytes || progress.TotalBytes > maxBytes || (progress.TotalBytes > 0 && progress.DownloadedBytes > progress.TotalBytes) || numbers[2] > int64(maxFragments) || numbers[3] > int64(maxFragments) || numbers[2] > numbers[3] {
		return contract.UAVProgress{}, false
	}
	return progress, true
}

// updateUAVProgress 维护当前线路单调计数，并按阶段或一秒节流原子保存既有操作。
func (s *Service) updateUAVProgress(id string, progress contract.UAVProgress) {
	s.mu.Lock()
	defer s.mu.Unlock()
	saved, ok := s.ops[id]
	if !ok || saved.Operation.Kind != "uav" || saved.Operation.State != "running" || saved.RestartRequested || progress.Attempt < 1 || progress.Attempt > max(7, 1+int(saved.ExecutionLimits.Value("uavFullRetries"))) {
		return
	}
	switch progress.Stage {
	case "resolving", "downloading", "remuxing", "validating", "ready":
	default:
		return
	}
	maxBytes := uavSourceBudget(s.executionRequest(saved).MaxBytes, saved.ExecutionLimits)
	if progress.DownloadedBytes < 0 || progress.DownloadedBytes > maxBytes || progress.TotalBytes < 0 || progress.TotalBytes > maxBytes || progress.CompletedFragments < 0 || progress.TotalFragments < 0 || int64(progress.TotalFragments) > saved.ExecutionLimits.Value("uavFragments") {
		return
	}
	previous := saved.Operation.UAVProgress
	if previous == nil && progress.Attempt != 1 {
		return
	}
	stageChanged := previous == nil || previous.Stage != progress.Stage || previous.Attempt != progress.Attempt
	if previous != nil {
		if progress.Attempt < previous.Attempt || progress.Attempt > previous.Attempt+1 {
			return
		}
		if progress.Attempt > previous.Attempt && (progress.Stage != "resolving" || progress.DownloadedBytes != 0 || progress.TotalBytes != 0 || progress.CompletedFragments != 0 || progress.TotalFragments != 0) {
			return
		}
		if progress.Attempt == previous.Attempt && (progress.DownloadedBytes < previous.DownloadedBytes || progress.CompletedFragments < previous.CompletedFragments) {
			return
		}
		if progress.Attempt == previous.Attempt {
			// 同一线路精确总量一旦确定就固定，缺省后续报告不能把分母重置或换成估算。
			if previous.TotalBytes > 0 {
				if progress.TotalBytes > 0 && progress.TotalBytes != previous.TotalBytes {
					return
				}
				progress.TotalBytes = previous.TotalBytes
			}
			if previous.TotalFragments > 0 {
				if progress.TotalFragments > 0 && progress.TotalFragments != previous.TotalFragments {
					return
				}
				progress.TotalFragments = previous.TotalFragments
			}
		}
	}
	if (progress.TotalBytes > 0 && progress.DownloadedBytes > progress.TotalBytes) || progress.CompletedFragments > progress.TotalFragments {
		return
	}
	stamp := time.Now().UTC()
	progress.UpdatedAt = stamp.Format(time.RFC3339Nano)
	saved.Operation.UAVProgress = &progress
	firstTransfer := previous != nil && previous.Attempt == progress.Attempt && ((previous.DownloadedBytes == 0 && progress.DownloadedBytes > 0) || (previous.CompletedFragments == 0 && progress.CompletedFragments > 0))
	if stageChanged || firstTransfer || stamp.Sub(saved.uavProgressSavedAt) >= time.Second {
		saved.uavProgressSavedAt = stamp
		// 与取消、终态和发布共享同一操作锁，防止较旧快照覆盖新的持久状态。
		if err := s.saveLocked(&saved); err != nil {
			s.logger.Warn("视频获取进度暂未持久化", "operation", id)
		}
	}
	s.ops[id] = saved
	if stageChanged {
		s.logger.Info("视频获取进度阶段已更新", "operation", id, "stage", progress.Stage, "attempt", progress.Attempt)
	}
}

// uavProgressStage 保留当前线路计数，仅推进离线处理阶段。
func (s *Service) uavProgressStage(id string, attempt int, stage string, downloaded int64) {
	s.mu.Lock()
	progress := contract.UAVProgress{Attempt: attempt}
	if saved, ok := s.ops[id]; ok && saved.Operation.UAVProgress != nil && saved.Operation.UAVProgress.Attempt == attempt {
		progress = *saved.Operation.UAVProgress
	}
	s.mu.Unlock()
	progress.Stage = stage
	if progress.TotalBytes == 0 || downloaded <= progress.TotalBytes {
		progress.DownloadedBytes = max(progress.DownloadedBytes, downloaded)
	}
	s.updateUAVProgress(id, progress)
}
