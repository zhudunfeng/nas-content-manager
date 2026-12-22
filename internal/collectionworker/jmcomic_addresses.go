package collectionworker

import (
	"context"
	"net/http"
	"time"

	contract "nas-content-manager/internal/collectioncontract"
)

// jmcomicAddressesHTTP 通过真实固定客户端获取实际地址，复用搜索并发与来源网络授权。
func (s *Service) jmcomicAddressesHTTP(w http.ResponseWriter, r *http.Request) {
	var input struct {
		Addresses    *contract.JMComicAddresses `json:"jmcomicAddresses,omitempty"` // 来源保存的完整目标地址。
		AllowPrivate bool                       `json:"allowPrivate,omitempty"`     // 来源管理员明确授权的私网权限。
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	if err := contract.ValidateJMComicAddresses(input.Addresses); err != nil {
		failJSON(w, 400, err.Error())
		return
	}
	if s.jmcomicPython == "" {
		failJSON(w, 503, s.jmcomicCapability().Reason)
		return
	}
	if s.acquireQuerySlot() {
		defer s.releaseQuerySlot()
	} else {
		failJSON(w, 429, "漫画地址更新正在繁忙，请稍后重试")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 20*time.Second)
	defer cancel()
	ctx = withPluginNetwork(ctx, "jmcomic", input.AllowPrivate)
	var status contract.JMComicAddressStatus
	if err := s.callJMComic(ctx, jmcomicInput{Action: "addresses", JMComicAddresses: input.Addresses}, "", &status); err != nil {
		failJSON(w, 502, safeExecutionError(err))
		return
	}
	if err := contract.ValidateJMComicAddressStatus(&status); err != nil {
		failJSON(w, 502, "漫画地址更新结果无效，请稍后重试")
		return
	}
	s.logger.InfoContext(r.Context(), "漫画来源实际地址已读取", "apiCount", len(status.Addresses.APIDomains), "imageCount", len(status.Addresses.ImageDomains))
	writeJSON(w, 200, status)
}
