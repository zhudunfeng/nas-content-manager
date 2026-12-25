package collectionworker

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"

	contract "nas-content-manager/internal/collectioncontract"
)

const uavAACRepairMaxErrors = 32      // 单次只容忍的已知 AAC 重复声道元素诊断数。
const uavAACRepairErrorRate = "0.005" // FFmpeg 解码错误率上限：仅少量损坏可恢复。

var uavAACDuplicateLine = regexp.MustCompile(`^\[aac @ (?:0x)?[0-9a-fA-F]+\] channel element [0-9]+\.[0-9]+ duplicate$`)       // 固定 AAC 解码器诊断。
var uavAACDecodeLine = regexp.MustCompile(`^Error while decoding stream #0:[0-9]+: Invalid data found when processing input$`) // 配套错误只在已知解码诊断后接受。

// uavAACDuplicateCount 只接受完整的已知 AAC 错误序列，0 表示没有可恢复的诊断。
func uavAACDuplicateCount(stderr []byte) int {
	count := 0
	pending := false
	for _, line := range bytes.Split(bytes.TrimSpace(stderr), []byte{'\n'}) {
		line = bytes.TrimRight(line, "\r")
		switch {
		case uavAACDuplicateLine.Match(line):
			count++
			if count > uavAACRepairMaxErrors {
				return 0
			}
			pending = true
		case pending && uavAACDecodeLine.Match(line):
			pending = false
		default:
			return 0
		}
	}
	return count
}

// recoverHuangguoAAC 仅重编码黄果的有界坏音轨，从同一 TS 复制视频并独立复核成品。
func (s *Service) recoverHuangguoAAC(ctx context.Context, input contract.OperationRequest, target string, source string, destination string, fullDecode []string, expectedSeconds float64) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	// 只允许操作自有的两个普通文件。先删除无效 MP4，再写同名候选，不占第三份视频空间。
	entries, err := os.ReadDir(target)
	if err != nil {
		return errUAVStorage
	}
	if len(entries) != 2 {
		return errors.New("黄果音轨恢复暂存含非预期产物，拒绝发布")
	}
	for _, entry := range entries {
		path := filepath.Join(target, entry.Name())
		info, statErr := os.Lstat(path)
		if statErr != nil {
			return errUAVStorage
		}
		if (path != source && path != destination) || !info.Mode().IsRegular() || info.Size() < 1 {
			return errors.New("黄果音轨恢复暂存文件无效，拒绝发布")
		}
	}
	if err := s.checkWriteBudget(target, input.MaxBytes, input.MaxFiles); err != nil {
		return err
	}
	if err := os.Remove(destination); err != nil {
		return errUAVStorage
	}
	args := []string{"-nostdin", "-hide_banner", "-loglevel", "error", "-nostats", "-max_error_rate", uavAACRepairErrorRate,
		"-abort_on", "empty_output_stream", "-err_detect", "explode", "-protocol_whitelist", "file,pipe,crypto,data", "-f", "mpegts", "-i", source,
		"-map", "0:v:0", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", "-f", "mp4", "-n", destination}
	stderr, err := s.runToolDiagnostics(ctx, s.ffmpeg, args, target, nil, &limitedOutput{limit: 4096}, false)
	if ctxErr := ctx.Err(); ctxErr != nil {
		return ctxErr
	}
	if errors.Is(err, errUAVStorage) || errors.Is(err, errUAVProcess) {
		return err
	}
	count := uavAACDuplicateCount(stderr)
	if err != nil || (count == 0 && len(bytes.TrimSpace(stderr)) != 0) {
		return fmt.Errorf("%w：黄果音轨损坏无法安全恢复，拒绝发布", errUAVCandidate)
	}
	if err := s.checkWriteBudget(target, input.MaxBytes, input.MaxFiles); err != nil {
		return err
	}
	// 恢复时允许跳过少量坏音频帧；随后以原严格参数验证音视频，再独立检查音轨完整时长。
	audio := []string{"-nostdin", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1", "-stats_period", "86400", "-xerror",
		"-err_detect", "explode", "-protocol_whitelist", "file,pipe,crypto,data", "-i", destination, "-map", "0:a", "-vn", "-abort_on", "empty_output_stream", "-f", "null", "-"}
	for i, check := range [][]string{fullDecode, audio} {
		stdout := &limitedOutput{limit: 4096}
		stderr, err := s.runToolDiagnostics(ctx, s.ffmpeg, check, target, nil, stdout, false)
		if ctxErr := ctx.Err(); ctxErr != nil {
			return ctxErr
		}
		if errors.Is(err, errUAVStorage) || errors.Is(err, errUAVProcess) {
			return err
		}
		output := stdout.data.Bytes()
		if err != nil || len(bytes.TrimSpace(stderr)) != 0 || !bytes.HasSuffix(bytes.TrimSpace(output), []byte("\nprogress=end")) || (i == 0 && !uavDecodedFrames(output)) || !uavDecodedDuration(output, expectedSeconds) {
			return fmt.Errorf("%w：黄果音轨恢复后未通过完整校验，拒绝发布", errUAVCandidate)
		}
	}
	s.logger.InfoContext(ctx, "黄果已恢复少量损坏的 AAC 音轨帧，音视频通过完整校验", "operation", input.ID, "site", input.UAVSite, "count", count)
	return nil
}
