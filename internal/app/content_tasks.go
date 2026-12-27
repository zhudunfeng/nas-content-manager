package app

import (
	"context"
	"fmt"
	"net/http"
	"net/url"
)

// contentTask 是内容任务页使用的最小公开投影，后续操作沿用原任务接口。
type contentTask struct {
	Kind        string `json:"kind"`                 // 原任务类型，download 或 collection。
	ID          string `json:"id"`                   // 原任务公开编号。
	Title       string `json:"title"`                // 任务的安全显示名称。
	ContentType string `json:"contentType"`          // 媒体类型。
	State       string `json:"state"`                // 原下载或获取状态。
	ImportState string `json:"importState"`          // 独立的媒体入库状态。
	Message     string `json:"message"`              // 已脱敏的业务说明。
	UpdatedAt   string `json:"updatedAt"`            // 最近持久更新的时间。
	OpenItemID  int64  `json:"openItemId,omitempty"` // 唯一可打开的媒体编号，多条结果时省略。
}

const contentTaskPageSize = 20 // 每次最多返回二十个任务摘要。

// downloadTaskAttention 保留需要选集、继续下载或修复入库的下载任务。
const downloadTaskAttention = `(d.state IN ('awaiting_selection','paused','error','missing')
	OR d.import_state IN ('failed','target_missing','no_supported_files'))`

// collectionTaskAttention 保留尚可通过原收集入口处理的失败和确认事项。
const collectionTaskAttention = `(c.state IN ('awaiting_selection','pending_selection','pending_review','paused','failed','error','missing','reconciliation_required')
	OR (c.state NOT IN ('canceled','cancelled') AND c.import_state IN ('failed','blocked','target_missing','no_supported_files')))`

// contentTaskDownloadItems 以任务目录复用媒体库路径索引，并校验斜线边界与回收状态。
var contentTaskDownloadItems = `SELECT i.id FROM items i WHERE i.library_id=d.target_library_id AND i.type=d.content_type AND i.missing=0
	AND i.relative_path>=d.id AND i.relative_path<d.id||'0'
	AND (i.relative_path=d.id OR substr(i.relative_path,length(d.id)+1,1)='/')
	AND ` + activeRecycleItem("i")

// contentTaskCollectionItems 只使用扫描确认的媒体编号，并校验当前库、类型与回收状态。
var contentTaskCollectionItems = `SELECT DISTINCT i.id FROM json_each(CASE WHEN json_valid(c.item_ids) THEN c.item_ids ELSE '[]' END) source
	JOIN items i ON i.id=source.value WHERE typeof(source.key)='integer' AND source.type='integer'
	AND i.library_id=c.library_id AND i.type=c.content_type AND i.missing=0 AND ` + activeRecycleItem("i")

// contentTaskPageQuery 先读取匹配任务的窄投影，再补充当前页，空页仍返回同一快照内的总数。
// 持久时间均为 UTC，排序移除末尾 Z 以正确比较不同长度的小数秒。
const contentTaskPageQuery = `WITH filtered AS MATERIALIZED (
	SELECT 'download' AS kind,d.id,d.updated_at FROM downloads d WHERE d.archived=0 AND (%s)
	UNION ALL
	SELECT 'collection',c.id,c.updated_at FROM collection_tasks c LEFT JOIN downloads linked ON linked.id=c.download_id
	WHERE (linked.id IS NULL OR linked.archived=1) AND (%s)
), current_page AS MATERIALIZED (
	SELECT kind,id,updated_at FROM filtered ORDER BY rtrim(updated_at,'Z') DESC,kind,id LIMIT ? OFFSET ?
), details AS (
	SELECT p.kind,p.id,d.name AS title,d.content_type,d.state,d.import_state,d.last_error AS message,p.updated_at,%s AS open_item_id
	FROM current_page p JOIN downloads d ON p.kind='download' AND d.id=p.id
	UNION ALL
	SELECT p.kind,p.id,c.title,c.content_type,c.state,c.import_state,c.message,p.updated_at,%s
	FROM current_page p JOIN collection_tasks c ON p.kind='collection' AND c.id=p.id
)
SELECT total,coalesce(kind,''),coalesce(id,''),coalesce(title,''),coalesce(content_type,''),
	coalesce(state,''),coalesce(import_state,''),coalesce(message,''),coalesce(updated_at,''),coalesce(open_item_id,0)
FROM (SELECT count(*) AS total FROM filtered) LEFT JOIN details ON true
ORDER BY rtrim(updated_at,'Z') DESC,kind,id`

// contentTaskFilters 只返回固定阶段的 SQL 过滤条件，分页参数通过绑定传入。
func contentTaskFilters(phase string) (download string, collection string) {
	switch phase {
	case "active":
		return `NOT ` + downloadTaskAttention + ` AND (d.state IN ('submitting','metadata','queued','downloading','checking','moving')
			OR d.import_state IN ('publishing','queued','scanning') OR (d.state IN ('completed','seeding') AND d.import_state='pending'))`,
			`linked.id IS NULL AND NOT ` + collectionTaskAttention + `
			AND c.state IN ('queued','dispatching','retrying','canceling','acquiring','verifying','publishing','importing','submitting','metadata','downloading','checking','moving')`
	case "attention":
		return downloadTaskAttention, `linked.id IS NULL AND ` + collectionTaskAttention
	case "ready":
		download = `NOT ` + downloadTaskAttention + ` AND d.ready=1 AND d.import_state='imported' AND EXISTS (` + contentTaskDownloadItems + `)`
		// 收集使用实际确认的媒体编号。原 BT 即使归档，也须仍有发布和入库事实。
		collection = `c.state='completed' AND c.import_state='imported'
			AND ((c.download_id='' AND c.ready=1) OR (linked.archived=1 AND linked.ready=1 AND linked.import_state='imported'))
			AND EXISTS (` + contentTaskCollectionItems + `)`
		return download, collection
	default:
		return "", ""
	}
}

// listContentTasks 按阶段读取已持久化任务，保持原系统的写入操作和媒体读取门禁。
func (a *App) listContentTasks(w http.ResponseWriter, r *http.Request) {
	query, err := url.ParseQuery(r.URL.RawQuery)
	if err != nil {
		fail(w, http.StatusBadRequest, "内容任务查询参数无效")
		return
	}
	for key, values := range query {
		if (key != "phase" && key != "page") || len(values) != 1 || values[0] == "" {
			fail(w, http.StatusBadRequest, "内容任务查询参数无效")
			return
		}
	}
	phase := query.Get("phase")
	if phase == "" {
		phase = "active"
	}
	downloadFilter, collectionFilter := contentTaskFilters(phase)
	if downloadFilter == "" {
		fail(w, http.StatusBadRequest, "内容任务筛选阶段无效")
		return
	}
	page, _, err := downloadPage(r, contentTaskPageSize, contentTaskPageSize)
	if err != nil {
		fail(w, http.StatusBadRequest, "内容任务页码无效")
		return
	}

	// 在一份数据库快照中去重、计数和读取本页，不逐任务查询引擎或扫描文件。
	tasks, total, err := a.readContentTaskPage(r.Context(), phase, downloadFilter, collectionFilter, page)
	if err != nil {
		if r.Context().Err() == nil {
			a.logger.WarnContext(r.Context(), "内容任务列表读取失败", "phase", phase, "page", page, "error", err)
		}
		fail(w, http.StatusInternalServerError, "内容任务列表暂不可读取")
		return
	}
	a.logger.DebugContext(r.Context(), "内容任务列表已读取", "phase", phase, "page", page, "tasks", len(tasks), "total", total)
	respond(w, http.StatusOK, map[string]any{"tasks": tasks, "total": total, "page": page, "pageSize": contentTaskPageSize})
}

// readContentTaskPage 在同一个 SQL 语句中返回计数和最多一页的公开记录。
func (a *App) readContentTaskPage(ctx context.Context, phase string, downloadFilter string, collectionFilter string, page int) ([]contentTask, int, error) {
	downloadItem, collectionItem := "0", "0"
	if phase == "ready" {
		// 页内只需区分唯一结果与多个结果，每个原任务最多确认两个条目。
		downloadItem = contentTaskSingleItem(contentTaskDownloadItems)
		collectionItem = contentTaskSingleItem(contentTaskCollectionItems)
	}
	statement := fmt.Sprintf(contentTaskPageQuery, downloadFilter, collectionFilter, downloadItem, collectionItem)
	rows, err := a.db.QueryContext(ctx, statement, contentTaskPageSize, (page-1)*contentTaskPageSize)
	if err != nil {
		return nil, 0, err
	}
	defer rows.Close()
	var total int
	tasks := make([]contentTask, 0, contentTaskPageSize)
	for rows.Next() {
		var task contentTask
		if err := rows.Scan(&total, &task.Kind, &task.ID, &task.Title, &task.ContentType, &task.State,
			&task.ImportState, &task.Message, &task.UpdatedAt, &task.OpenItemID); err != nil {
			return nil, 0, err
		}
		if task.Kind != "" {
			tasks = append(tasks, task)
		}
	}
	if err := rows.Err(); err != nil {
		return nil, 0, err
	}
	return tasks, total, nil
}

// contentTaskSingleItem 为指定固定查找表达式生成唯一结果投影。
func contentTaskSingleItem(items string) string {
	return `(SELECT CASE WHEN count(*)=1 THEN min(id) ELSE 0 END FROM (` + items + ` LIMIT 2))`
}
