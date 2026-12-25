package app

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"mime"
	"net/http"
	"reflect"
	"strings"

	"nas-content-manager/internal/collectioncontract"
)

// collectionSettingsSnapshot 是认证执行端成功响应后的不可变资源策略。
type collectionSettingsSnapshot struct {
	Revision   string                            // 设置修订，不参与原内容请求摘要。
	InstanceID string                            // 提供该策略的执行端身份。
	Values     collectioncontract.DownloadLimits // 完整已校验参数，发布后不得改写。
}

// collectionSettings 返回独立副本，未连接时仅提供默认约束而不伪造保存事实。
func (a *App) collectionSettings() collectionSettingsSnapshot {
	if a.collections != nil {
		if saved := a.collections.settings.Load(); saved != nil {
			return collectionSettingsSnapshot{Revision: saved.Revision, InstanceID: saved.InstanceID, Values: saved.Values.Clone()}
		}
	}
	return collectionSettingsSnapshot{Values: collectioncontract.DefaultDownloadLimits()}
}

// collectionCacheSettings 仅发布完整、有限且有执行端身份的设置快照。
func (a *App) collectionCacheSettings(revision string, instance string, values collectioncontract.DownloadLimits) error {
	if len(revision) == 0 || len(revision) > 128 || len(instance) == 0 || len(instance) > 128 || collectioncontract.ValidateDownloadLimits(values) != nil {
		return collectionProblem(502, "执行端下载设置格式无效")
	}
	a.collections.settings.Store(&collectionSettingsSnapshot{Revision: revision, InstanceID: instance, Values: values.Clone()})
	return nil
}

// collectionValidateSettingsView 严格验证字段定义并以主服务的固定中文说明呈现。
func (a *App) collectionValidateSettingsView(view *collectioncontract.DownloadSettingsView) error {
	fields := collectioncontract.DownloadLimitFields()
	if view.Applying < 0 || view.Applying > 100000 || len(view.Fields) != len(fields) || (view.Source != "default" && view.Source != "deployment" && view.Source != "saved") {
		return collectionProblem(502, "执行端下载设置说明无效")
	}
	for index, field := range view.Fields {
		// 文案调整允许主服务与执行端分批更新，键、顺序、单位和数值定义仍须严格一致。
		field.Description = fields[index].Description
		if field != fields[index] {
			return collectionProblem(502, "执行端下载设置说明无效")
		}
	}
	if err := a.collectionCacheSettings(view.Revision, view.InstanceID, view.Values); err != nil {
		return err
	}
	view.Fields = fields
	return nil
}

// collectionGetSettings 读取认证执行端的真实保存值和切换状态。
func (a *App) collectionGetSettings(w http.ResponseWriter, r *http.Request) {
	var view collectioncontract.DownloadSettingsView
	if _, err := a.collectionWorkerCall(r.Context(), http.MethodGet, "/v1/settings", nil, &view); err != nil {
		collectionFail(w, err)
		return
	}
	if err := a.collectionValidateSettingsView(&view); err != nil {
		collectionFail(w, err)
		return
	}
	respond(w, http.StatusOK, view)
}

// collectionPutSettings 保留原始请求编号和完整正文，未知结果由相同请求重试对账。
func (a *App) collectionPutSettings(w http.ResponseWriter, r *http.Request) {
	contentType, _, mediaErr := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if mediaErr != nil || contentType != "application/json" {
		fail(w, 415, "请使用 JSON 请求")
		return
	}
	data, err := io.ReadAll(io.LimitReader(r.Body, (64<<10)+1))
	if err != nil || len(data) > 64<<10 {
		fail(w, 400, "下载设置请求过大或不可读")
		return
	}
	input, err := collectioncontract.DecodeDownloadSettingsUpdate(data)
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	var view collectioncontract.DownloadSettingsView
	if _, err = a.collectionWorkerCall(r.Context(), http.MethodPut, "/v1/settings", json.RawMessage(data), &view); err != nil {
		collectionFail(w, err)
		return
	}
	if err = a.collectionValidateSettingsView(&view); err != nil {
		collectionFail(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "下载运行设置已由执行端确认", "requestId", input.RequestID, "revision", view.Revision, "applying", view.Applying)
	select {
	case a.collections.wake <- struct{}{}:
	default:
	}
	respond(w, http.StatusOK, view)
}

// collectionWorkerResponseLimit 覆盖大目录、搜索和协议清单，绝对分配上限保持有限。
func (a *App) collectionWorkerResponseLimit(ctx context.Context, endpoint string) int64 {
	if strings.SplitN(endpoint, "?", 2)[0] == "/v1/logs" {
		return serviceLogResponseBytes
	}
	if endpoint == "/v1/capabilities" {
		// 能力清单只有固定元数据，不沿用下载清单的大响应预算，保证监控等只读轮询轻量。
		return 64 << 10
	}
	if endpoint == "/v1/jmcomic/cover" {
		return collectioncontract.JMComicCoverResponseBytes
	}
	limits := a.collectionSettings().Values
	files := max(limits.Value("maxFiles"), limits.Value("jmCataloguePages"))
	parts := strings.Split(strings.TrimPrefix(endpoint, "/v1/operations/"), "/")
	if a.db != nil && strings.HasPrefix(endpoint, "/v1/operations/") && len(parts) > 0 && validDownloadUUID(parts[0]) {
		var planBody string
		var plan collectionPlan
		if a.db.QueryRowContext(ctx, "SELECT plan FROM collection_tasks WHERE id=?", parts[0]).Scan(&planBody) == nil && json.Unmarshal([]byte(planBody), &plan) == nil {
			if budget := plan.ExecutionBudget; collectionValidExecutionBudget(budget, collectioncontract.OperationRequest{MaxFiles: 100000}) {
				files = max(files, int64(budget.MaxFiles))
			} else if private, err := a.readCollectionPrivate(plan.PrivateID); err == nil && private.Request.MaxFiles > 0 && private.Request.MaxFiles <= 100000 {
				files = max(files, int64(private.Request.MaxFiles))
			}
		}
	}
	// 单条清单含路径和摘要；完整目录元数据使用桥接输出预算。
	return min(int64(384<<20), max(int64(2<<20), limits.Value("jmOutputBytes")*2, limits.Value("uavOutputBytes")*2, files*3072))
}

// collectionValidExecutionBudget 只接纳独立预算，不更改原请求或越过协议绝对边界。
func collectionValidExecutionBudget(budget *collectioncontract.ExecutionBudget, request collectioncontract.OperationRequest) bool {
	if budget == nil || len(budget.Revision) == 0 || len(budget.Revision) > 128 || strings.ContainsAny(budget.Revision, "\x00\r\n") || budget.MaxBytes < 1<<20 || budget.MaxBytes > 1<<40 || budget.MaxFiles < 1 || budget.MaxFiles > 100000 || budget.SourceBytes < 1 || budget.SourceBytes >= budget.MaxBytes || budget.Fragments < 1 || budget.Fragments > 200000 || budget.CataloguePages < 1 || budget.CataloguePages > 100000 {
		return false
	}
	return request.Kind != "jmcomic" || budget.MaxFiles <= request.MaxFiles && budget.MaxFiles <= budget.CataloguePages
}

// collectionAdoptExecutionBudget 核对执行端实例后保存实际策略，后续发布和历史复核不读取当前限额。
func (a *App) collectionAdoptExecutionBudget(ctx context.Context, task *collectionTaskRecord, private collectionPrivate, operation collectioncontract.Operation) error {
	if task.Kind != "jmcomic" && task.Kind != "uav" || operation.ExecutionBudget == nil {
		return nil
	}
	if !collectionValidExecutionBudget(operation.ExecutionBudget, private.Request) {
		return fmt.Errorf("执行端实际预算无效")
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return fmt.Errorf("任务计划无法读取")
	}
	if reflect.DeepEqual(plan.ExecutionBudget, operation.ExecutionBudget) {
		return nil
	}
	caps, err := a.collectionWorkerReady(ctx)
	if err != nil || caps.InstanceID != private.WorkerInstance {
		return fmt.Errorf("执行端实例与原请求不一致")
	}
	copy := *operation.ExecutionBudget
	plan.ExecutionBudget = &copy
	task.Plan = collectionJSON(plan)
	return a.persistCollectionTask(ctx, task)
}

// collectionTaskBudget 恢复独立执行预算或旧版原始请求预算，已发布内容不受新设置缩小影响。
func (a *App) collectionTaskBudget(task collectionTaskRecord) (int, int64, error) {
	if task.Kind != "jmcomic" && task.Kind != "uav" {
		return a.config.Collection.MaxFiles, a.config.Collection.MaxBytes, nil
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return 0, 0, fmt.Errorf("任务冻结预算不可用")
	}
	if plan.ExecutionBudget != nil {
		// 预算已经在保存时绑定原操作；历史读取不依赖执行端在线或额外私密输入。
		if !collectionValidExecutionBudget(plan.ExecutionBudget, collectioncontract.OperationRequest{Kind: task.Kind, MaxFiles: 100000}) {
			return 0, 0, fmt.Errorf("任务实际执行预算无效")
		}
		return plan.ExecutionBudget.MaxFiles, plan.ExecutionBudget.MaxBytes, nil
	}
	private, err := a.readCollectionPrivate(plan.PrivateID)
	if err != nil || private.Request.Kind != task.Kind || private.Request.MaxFiles < 1 || private.Request.MaxFiles > 100000 || private.Request.MaxBytes < 1 || private.Request.MaxBytes > 1<<40 {
		return 0, 0, fmt.Errorf("任务冻结预算不可用")
	}
	return private.Request.MaxFiles, private.Request.MaxBytes, nil
}
