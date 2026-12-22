package app

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
	"unicode/utf8"

	"nas-content-manager/internal/collectioncontract"
)

// collectionSaveJMComicAddressStatus 在来源修订仍一致时保存观测快照，不修改配置版本或任务身份。
func (a *App) collectionSaveJMComicAddressStatus(ctx context.Context, source CollectionSource, status *collectioncontract.JMComicAddressStatus) (CollectionSource, error) {
	if status != nil {
		updatedAt, err := time.Parse(time.RFC3339Nano, status.UpdatedAt)
		if err != nil || updatedAt.IsZero() || len(status.UpdatedAt) > 40 || collectioncontract.ValidateJMComicAddressStatus(status) != nil {
			return source, collectionProblem(502, "漫画插件地址快照无效，请稍后重新刷新")
		}
	}
	a.collections.mu.Lock()
	defer a.collections.mu.Unlock()
	current, err := a.collectionSourceByID(ctx, source.ID)
	if err != nil || current.Kind != "jmcomic" || !current.Enabled || current.Revision != source.Revision {
		return source, collectionProblem(409, "漫画来源已变化或停用，请重新读取后刷新")
	}
	if status == nil {
		return current, nil
	}
	// 同修订的多个请求只接纳较新的观测结果，避免慢请求覆盖后来完成的快照。
	if current.JMComicAddressStatus != nil {
		previousTime, previousErr := time.Parse(time.RFC3339Nano, current.JMComicAddressStatus.UpdatedAt)
		currentTime, _ := time.Parse(time.RFC3339Nano, status.UpdatedAt)
		if previousErr == nil && !currentTime.After(previousTime) {
			return current, nil
		}
	}
	current.JMComicAddressStatus = status
	if _, err = a.db.ExecContext(ctx, "UPDATE collection_sources SET body=? WHERE id=?", collectionJSON(current), source.ID); err != nil {
		return source, err
	}
	return current, nil
}

// collectionRefreshJMComicAddresses 显式刷新已保存来源的实际地址，不接收浏览器临时配置。
func (a *App) collectionRefreshJMComicAddresses(w http.ResponseWriter, r *http.Request) {
	var public map[string]json.RawMessage
	if !decodeJSON(w, r, &public) {
		return
	}
	if public == nil || len(public) != 0 {
		fail(w, 400, "漫画地址刷新只接受空配置对象")
		return
	}
	source, err := a.collectionSourceByID(r.Context(), r.PathValue("id"))
	if err != nil || source.Kind != "jmcomic" {
		fail(w, 404, "漫画插件来源不存在")
		return
	}
	if !source.Enabled {
		fail(w, 409, "漫画插件来源已停用")
		return
	}
	input := struct {
		JMComicAddresses *collectioncontract.JMComicAddresses `json:"jmcomicAddresses,omitempty"` // 仅注入来源已保存地址。
		AllowPrivate     bool                                 `json:"allowPrivate,omitempty"`     // 仅使用来源已保存网络权限。
	}{source.JMComicAddresses, source.AllowPrivate}
	var status collectioncontract.JMComicAddressStatus
	if _, err = a.collectionWorkerCall(r.Context(), "POST", "/v1/jmcomic/addresses", input, &status); err != nil {
		collectionFail(w, err)
		return
	}
	current, err := a.collectionSaveJMComicAddressStatus(r.Context(), source, &status)
	if err != nil {
		collectionFail(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "漫画来源实际地址已刷新", "sourceId", source.ID, "apiCount", len(status.Addresses.APIDomains), "imageCount", len(status.Addresses.ImageDomains))
	respond(w, 200, map[string]any{"source": current, "jmcomicAddressStatus": current.JMComicAddressStatus})
}

// collectionJMComicAddresses 严格校验来源完整地址对象，旧客户端省略时保留原配置。
func collectionJMComicAddresses(raw json.RawMessage, kind string, previous *collectioncontract.JMComicAddresses) (*collectioncontract.JMComicAddresses, error) {
	if kind != "jmcomic" {
		if raw != nil {
			return nil, fmt.Errorf("只有JMComic漫画来源可配置漫画目标地址")
		}
		return nil, nil
	}
	if raw == nil {
		return previous, nil
	}
	if bytes.Equal(bytes.TrimSpace(raw), []byte("null")) {
		return nil, fmt.Errorf("漫画地址配置必须为完整对象，不能为null")
	}
	var addresses collectioncontract.JMComicAddresses
	if json.Unmarshal(raw, &addresses) != nil {
		return nil, fmt.Errorf("漫画地址配置格式无效，请提供完整地址对象")
	}
	if err := collectioncontract.ValidateJMComicAddresses(&addresses); err != nil {
		return nil, err
	}
	return &addresses, nil
}

// collectionJMComicPageBudget 核验来源页面预算，旧编辑缺省时保留已保存值。
func collectionJMComicPageBudget(raw json.RawMessage, kind string, previous int) (int, error) {
	return collectionJMComicPageBudgetWithLimits(raw, kind, previous, collectioncontract.DefaultDownloadLimits())
}

// collectionJMComicPageBudgetWithLimits 使用当前目录预算，新来源采用设置中的默认页数。
func collectionJMComicPageBudgetWithLimits(raw json.RawMessage, kind string, previous int, limits collectioncontract.DownloadLimits) (int, error) {
	if kind != "jmcomic" {
		if raw != nil {
			return 0, fmt.Errorf("只有JMComic漫画来源可配置下载页数预算")
		}
		return 0, nil
	}
	if raw == nil {
		if previous > 0 {
			return previous, nil
		}
		return int(limits.Value("jmDefaultPages")), nil
	}
	var pages int
	if json.Unmarshal(raw, &pages) != nil || pages < 1 || pages > int(limits.Value("jmCataloguePages")) {
		return 0, fmt.Errorf("漫画单次下载最大页数必须为1至%d的整数", limits.Value("jmCataloguePages"))
	}
	return pages, nil
}

// collectionJMComicSearch 通过获授权来源调用固定漫画插件，不保存查询或远程链接。
func (a *App) collectionJMComicSearch(w http.ResponseWriter, r *http.Request) {
	var public struct {
		Query   string `json:"query"`   // 有界关键词，不允许客户端附带私网授权。
		Page    int    `json:"page"`    // 从1开始的搜索页码。
		OrderBy string `json:"orderBy"` // 固定排序白名单。
		Time    string `json:"time"`    // 固定时间范围白名单。
	}
	if !decodeJSON(w, r, &public) {
		return
	}
	input := collectioncontract.JMComicSearchRequest{Query: public.Query, Page: public.Page, OrderBy: public.OrderBy, Time: public.Time}
	source, err := a.collectionSourceByID(r.Context(), r.PathValue("id"))
	if err != nil || source.Kind != "jmcomic" {
		fail(w, 404, "漫画插件来源不存在")
		return
	}
	if !source.Enabled {
		fail(w, 409, "漫画插件来源已停用")
		return
	}
	// 私网访问只能来自当前来源的管理员授权，公开搜索参数不能提升权限。
	input.AllowPrivate = source.AllowPrivate
	input.JMComicAddresses = source.JMComicAddresses
	caps, err := a.collectionWorkerReady(r.Context())
	if err != nil {
		collectionFail(w, err)
		return
	}
	limits := a.collectionSettings().Values
	if err = collectioncontract.NormalizeJMComicSearchWithLimits(&input, limits); err != nil {
		fail(w, 400, err.Error())
		return
	}
	available := false
	for _, capability := range caps.Capabilities {
		if capability.Kind == "jmcomic" && capability.Available {
			available = true
		}
	}
	if !available {
		fail(w, 503, "执行端漫画插件未启用或固定依赖不可用，请检查插件配置")
		return
	}
	var output collectioncontract.JMComicSearchResponse
	if _, err = a.collectionWorkerCall(r.Context(), "POST", "/v1/jmcomic/search", input, &output); err != nil {
		collectionFail(w, err)
		return
	}
	if output.Page != input.Page || output.Query != input.Query || output.Total < 0 || output.Total > 100000000 || !collectioncontract.ValidJMComicSearchPagination(output) || len(output.Items) > int(limits.Value("searchItems")) {
		fail(w, 502, "漫画插件搜索响应格式无效")
		return
	}
	if output.Items == nil {
		output.Items = []collectioncontract.JMComicSearchItem{}
	}
	for i := range output.Items {
		item := &output.Items[i]
		if !collectioncontract.ValidJMComicAlbumID(item.AlbumID) || !utf8.ValidString(item.Title) || len(item.Title) > 1024 || strings.ContainsAny(item.Title, "\x00\r\n") || len(item.Tags) > int(limits.Value("jmTags")) {
			fail(w, 502, "漫画插件返回的结果超出安全限制")
			return
		}
		if item.Tags == nil {
			item.Tags = []string{}
		}
		for _, tag := range item.Tags {
			if len(tag) > 1024 || !utf8.ValidString(tag) || strings.ContainsAny(tag, "\x00\r\n") {
				fail(w, 502, "漫画插件返回的标签无效")
				return
			}
		}
	}
	if _, err = a.collectionSaveJMComicAddressStatus(r.Context(), source, output.JMComicAddressStatus); err != nil {
		collectionFail(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "漫画来源搜索已完成", "sourceId", source.ID, "page", input.Page, "count", len(output.Items))
	respond(w, 200, output)
}

// collectionValidJMComicMetadata 在控制面再次验证目录顺序、选择绑定与预算标志。
func collectionValidJMComicMetadata(metadata *collectioncontract.JMComicMetadata, request collectioncontract.PreviewRequest) bool {
	return collectionValidJMComicMetadataWithLimits(metadata, request, collectioncontract.DefaultDownloadLimits())
}

// collectionValidJMComicMetadataWithLimits 按当前完整目录预算核验新预览，保留身份与完整性规则。
func collectionValidJMComicMetadataWithLimits(metadata *collectioncontract.JMComicMetadata, request collectioncontract.PreviewRequest, limits collectioncontract.DownloadLimits) bool {
	if metadata == nil || metadata.AlbumID != request.AlbumID || len(metadata.Chapters) < 1 || len(metadata.Chapters) > int(limits.Value("jmCatalogueChapters")) || len(metadata.SelectedChapterIDs) < 1 || metadata.PageCount < 1 || metadata.PageCount > int(limits.Value("jmCataloguePages")) || metadata.OverBudget != (metadata.PageCount > request.MaxFiles) || metadata.MaxPages != 0 && metadata.MaxPages != request.MaxFiles {
		return false
	}
	if collectioncontract.ValidateJMComicChapters(metadata.SelectedChapterIDs) != nil {
		return false
	}
	wanted := map[string]bool{}
	for _, id := range request.ChapterIDs {
		wanted[id] = true
	}
	selected := []string{}
	seen := map[string]bool{}
	pages, total := 0, 0
	for _, chapter := range metadata.Chapters {
		if !collectioncontract.ValidJMComicAlbumID(chapter.ID) || seen[chapter.ID] || chapter.PageCount < 1 || chapter.PageCount > int(limits.Value("jmCataloguePages"))-total || !utf8.ValidString(chapter.Title) || len(chapter.Title) > 1024 || strings.ContainsAny(chapter.Title, "\x00\r\n") {
			return false
		}
		seen[chapter.ID] = true
		total += chapter.PageCount
		if len(wanted) == 0 || wanted[chapter.ID] {
			selected = append(selected, chapter.ID)
			pages += chapter.PageCount
		}
	}
	if pages != metadata.PageCount || len(selected) != len(metadata.SelectedChapterIDs) || len(wanted) > 0 && len(selected) != len(wanted) {
		return false
	}
	if metadata.ReportedPageCount < 0 || int64(metadata.ReportedPageCount) > limits.Value("jmCataloguePages") || metadata.ReportedPageCount != 0 && metadata.ReportedPageCount == total {
		return false
	}
	for i := range selected {
		if selected[i] != metadata.SelectedChapterIDs[i] {
			return false
		}
	}
	return true
}

// collectionAttachJMComicProgress 以短超时读取已绑定操作进度，执行端不可达时保留正常任务事实。
func (a *App) collectionAttachJMComicProgress(ctx context.Context, task *collectionTaskRecord) {
	if task.Kind != "jmcomic" {
		return
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return
	}
	private, err := a.readCollectionPrivate(plan.PrivateID)
	if err != nil {
		return
	}
	request := private.Request
	request.ID, request.PreviewID = task.ID, ""
	progressCtx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()
	var operation collectioncontract.Operation
	if _, err = a.collectionWorkerCall(progressCtx, "GET", "/v1/operations/"+task.ID, nil, &operation); err != nil || operation.ID != task.ID || operation.Kind != task.Kind || operation.RequestHash != collectionDigest(collectionJSON(request)) {
		return
	}
	progress := operation.JMComicProgress
	maxFiles, maxBytes := request.MaxFiles, request.MaxBytes
	if budget := plan.ExecutionBudget; collectionValidExecutionBudget(budget, request) {
		maxFiles, maxBytes = budget.MaxFiles, budget.MaxBytes
	}
	if budget := operation.ExecutionBudget; collectionValidExecutionBudget(budget, request) {
		maxFiles, maxBytes = budget.MaxFiles, budget.MaxBytes
	}
	if progress == nil || progress.TotalPages < 1 || progress.TotalPages > maxFiles || progress.CompletedPages < 0 || progress.CompletedPages > progress.TotalPages || progress.Bytes < 0 || progress.Bytes > maxBytes || progress.ReusedPages < 0 || progress.ReusedPages > progress.CompletedPages {
		return
	}
	task.JMComicProgress = progress
}
