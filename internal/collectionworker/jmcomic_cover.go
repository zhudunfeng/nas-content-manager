package collectionworker

import (
	"context"
	"net/http"
	"time"

	contract "nas-content-manager/internal/collectioncontract"
)

// jmcomicCoverHTTP 在共享查询并发和固定上限内读取单本封面。
func (s *Service) jmcomicCoverHTTP(w http.ResponseWriter, r *http.Request) {
	var input contract.JMComicCoverRequest
	if !decodeJSON(w, r, &input) {
		return
	}
	if !contract.ValidJMComicAlbumID(input.AlbumID) || contract.ValidateJMComicAddresses(input.JMComicAddresses) != nil {
		failJSON(w, http.StatusBadRequest, "漫画封面编号或来源配置无效")
		return
	}
	if s.jmcomicPython == "" {
		failJSON(w, http.StatusServiceUnavailable, s.jmcomicCapability().Reason)
		return
	}
	if !s.acquireQuerySlot() {
		failJSON(w, http.StatusTooManyRequests, "漫画封面读取繁忙，请稍后重试")
		return
	}
	defer s.releaseQuerySlot()
	// 封面不是下载：缩短运行上限，不占用任务槽，也不创建文件或检查点。
	ctx, cancel := context.WithTimeout(r.Context(), min(20*time.Second, runtimeDuration(s.limitsForContext(r.Context()), "jmSearchSeconds")))
	defer cancel()
	ctx = withPluginNetwork(ctx, "jmcomic", input.AllowPrivate)
	var output contract.JMComicCoverResponse
	err := s.callJMComic(ctx, jmcomicInput{Action: "cover", AlbumID: input.AlbumID, JMComicAddresses: input.JMComicAddresses}, "", &output)
	if err != nil || !contract.ValidJMComicCover(output.JPEG) {
		s.logger.WarnContext(r.Context(), "漫画插件封面未读取或未通过校验", "albumId", input.AlbumID)
		failJSON(w, http.StatusBadGateway, "封面暂时无法读取，可重试或继续下载")
		return
	}
	s.logger.InfoContext(r.Context(), "漫画插件封面读取完成", "albumId", input.AlbumID, "bytes", len(output.JPEG))
	writeJSON(w, http.StatusOK, output)
}
