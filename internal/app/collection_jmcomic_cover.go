package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"net/http"
	"slices"
	"strings"

	"nas-content-manager/internal/collectioncontract"
)

// collectionJMComicCoverInput 从有效的漫画预览中提取唯一封面编号和当前来源授权。
func (a *App) collectionJMComicCoverInput(ctx context.Context, id string) (collectioncontract.JMComicCoverRequest, error) {
	var input collectioncontract.JMComicCoverRequest
	if !validDownloadUUID(id) {
		return input, collectionProblem(404, "漫画预览不存在，请重新预览")
	}
	var body, sourceID, expires string
	var revision int64
	err := a.db.QueryRowContext(ctx, "SELECT body,source_id,source_revision,expires_at FROM collection_previews WHERE id=?", id).Scan(&body, &sourceID, &revision, &expires)
	if errors.Is(err, sql.ErrNoRows) {
		return input, collectionProblem(404, "漫画预览不存在，请重新预览")
	}
	if err != nil {
		return input, err
	}
	var preview CollectionPreview
	if json.Unmarshal([]byte(body), &preview) != nil || preview.ID != id || preview.SourceID != sourceID || preview.Kind != "jmcomic" || preview.JMComic == nil || !collectioncontract.ValidJMComicAlbumID(preview.JMComic.AlbumID) {
		return input, collectionProblem(404, "漫画预览不存在，请重新预览")
	}
	source, err := a.collectionSourceByID(ctx, sourceID)
	if err != nil || source.Kind != "jmcomic" || !source.Enabled || source.Revision != revision || collectionExpired(expires) {
		return input, collectionProblem(409, "漫画来源或预览已失效，请重新预览")
	}
	return collectionJMComicCoverRequest(source, preview.JMComic.AlbumID), nil
}

// collectionJMComicCoverRequest 使用保存的来源配置构造单张封面的内部请求。
func collectionJMComicCoverRequest(source CollectionSource, albumID string) collectioncontract.JMComicCoverRequest {
	// 来源授权图床自动更新时，优先尝试最近验证过的观测节点。
	addresses := source.JMComicAddresses
	if observed := source.JMComicAddressStatus; observed != nil && (addresses == nil || addresses.AutoUpdateImages) && collectioncontract.ValidateJMComicAddressStatus(observed) == nil {
		effective := collectioncontract.DefaultJMComicAddresses()
		if addresses != nil {
			effective = *addresses
		}
		domains := slices.Clone(observed.Addresses.ImageDomains)
		for _, domain := range effective.ImageDomains {
			if len(domains) >= 8 {
				break
			}
			if !slices.ContainsFunc(domains, func(host string) bool { return strings.EqualFold(host, domain) }) {
				domains = append(domains, domain)
			}
		}
		effective.ImageDomains = domains
		addresses = &effective
	}
	return collectioncontract.JMComicCoverRequest{AlbumID: albumID, JMComicAddresses: addresses, AllowPrivate: source.AllowPrivate}
}

// allowCollectionJMComicCover 校验两个封面入口共用的同源限制和参数边界。
func (a *App) allowCollectionJMComicCover(w http.ResponseWriter, r *http.Request) bool {
	if !a.sameOriginRequest(r) {
		fail(w, http.StatusForbidden, "不允许跨站读取漫画封面")
		return false
	}
	if r.URL.RawQuery != "" {
		fail(w, http.StatusBadRequest, "读取漫画封面不接受附加参数")
		return false
	}
	return true
}

// collectionJMComicSourceCover 根据启用来源和漫画编号读取封面，无需创建下载预览。
func (a *App) collectionJMComicSourceCover(w http.ResponseWriter, r *http.Request) {
	if !a.allowCollectionJMComicCover(w, r) {
		return
	}
	// 同站不同源的 GET 可能不携带 Origin，仍需拒绝浏览器声明的跨源读取。
	for _, value := range r.Header.Values("Sec-Fetch-Site") {
		for _, site := range strings.Split(value, ",") {
			if strings.EqualFold(strings.TrimSpace(site), "same-site") {
				fail(w, http.StatusForbidden, "不允许跨站读取漫画封面")
				return
			}
		}
	}
	albumID := r.PathValue("albumId")
	if !collectioncontract.ValidJMComicAlbumID(albumID) {
		fail(w, http.StatusBadRequest, "漫画封面编号无效")
		return
	}
	sourceID := r.PathValue("id")
	source, err := a.collectionSourceByID(r.Context(), sourceID)
	if errors.Is(err, sql.ErrNoRows) || err == nil && source.Kind != "jmcomic" {
		fail(w, http.StatusNotFound, "漫画插件来源不存在")
		return
	}
	if err != nil {
		collectionFail(w, err)
		return
	}
	if !source.Enabled {
		fail(w, http.StatusConflict, "漫画插件来源已停用")
		return
	}
	a.collectionServeJMComicCover(w, r, collectionJMComicCoverRequest(source, albumID), func(ctx context.Context) error {
		// 读取期间来源停用或修订变化时，丢弃按原配置取得的图片。
		current, err := a.collectionSourceByID(ctx, sourceID)
		if err != nil && !errors.Is(err, sql.ErrNoRows) {
			return err
		}
		if err != nil || current.Kind != "jmcomic" || !current.Enabled || current.Revision != source.Revision {
			return collectionProblem(http.StatusConflict, "漫画来源已变更，请重新搜索")
		}
		return nil
	})
}

// collectionJMComicCover 按需返回有效漫画预览的单张封面，不写入任务或导入数据。
func (a *App) collectionJMComicCover(w http.ResponseWriter, r *http.Request) {
	if !a.allowCollectionJMComicCover(w, r) {
		return
	}
	id := r.PathValue("id")
	input, err := a.collectionJMComicCoverInput(r.Context(), id)
	if err != nil {
		collectionFail(w, err)
		return
	}
	a.collectionServeJMComicCover(w, r, input, func(ctx context.Context) error {
		_, err := a.collectionJMComicCoverInput(ctx, id)
		return err
	})
}

// collectionServeJMComicCover 复用执行端的图片读取和校验，只返回仍获授权的封面。
func (a *App) collectionServeJMComicCover(w http.ResponseWriter, r *http.Request, input collectioncontract.JMComicCoverRequest, recheck func(context.Context) error) {
	var output collectioncontract.JMComicCoverResponse
	if status, err := a.collectionWorkerCall(r.Context(), http.MethodPost, "/v1/jmcomic/cover", input, &output); err != nil {
		a.logger.WarnContext(r.Context(), "漫画封面未能读取", "albumId", input.AlbumID, "status", status)
		switch status {
		case http.StatusNotFound:
			fail(w, http.StatusServiceUnavailable, "执行端暂不支持查看封面，请更新执行端后重试")
		case http.StatusServiceUnavailable:
			fail(w, status, "漫画执行端不可用，请检查插件状态后重试")
		case http.StatusTooManyRequests:
			fail(w, status, "漫画封面读取繁忙，请稍后重试")
		default:
			fail(w, http.StatusBadGateway, "封面暂时无法读取，可重试或继续下载")
		}
		return
	}
	if !collectioncontract.ValidJMComicCover(output.JPEG) {
		a.logger.WarnContext(r.Context(), "漫画封面未通过图片校验", "albumId", input.AlbumID)
		fail(w, http.StatusBadGateway, "封面图片无效，可重试或继续下载")
		return
	}
	// 封面网络请求不持有写锁，返回前按入口重新核验来源与预览状态。
	if err := recheck(r.Context()); err != nil {
		collectionFail(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "漫画封面读取完成", "albumId", input.AlbumID, "bytes", len(output.JPEG))
	respond(w, http.StatusOK, output)
}
