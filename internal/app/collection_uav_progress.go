package app

import (
	"context"
	"encoding/json"
	"time"

	"nas-content-manager/internal/collectioncontract"
)

// collectionAttachUAVProgress 只读取已绑定任务的有界进度，执行端离线不影响持久任务详情。
func (a *App) collectionAttachUAVProgress(ctx context.Context, task *collectionTaskRecord) {
	if task.Kind != "uav" || task.State == "retrying" {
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
	progress := operation.UAVProgress
	maxBytes, fragments := request.MaxBytes/2, 20000
	if budget := plan.ExecutionBudget; collectionValidExecutionBudget(budget, request) {
		maxBytes, fragments = budget.SourceBytes, budget.Fragments
	}
	if budget := operation.ExecutionBudget; collectionValidExecutionBudget(budget, request) {
		maxBytes, fragments = budget.SourceBytes, budget.Fragments
	}
	if !collectionValidUAVProgressWithBudget(progress, maxBytes, fragments, 7+int(a.collectionSettings().Values.Value("uavFullRetries"))) {
		return
	}
	task.UAVProgress = progress
}

// collectionValidUAVProgress 独立校验执行端快照，未知总量只能是零，不能用于虚构百分比。
func collectionValidUAVProgress(progress *collectioncontract.UAVProgress, maxBytes int64) bool {
	return collectionValidUAVProgressWithBudget(progress, maxBytes, 20000, 7)
}

// collectionValidUAVProgressWithBudget 按任务实际分片和原视频预算核验观察值。
func collectionValidUAVProgressWithBudget(progress *collectioncontract.UAVProgress, maxBytes int64, fragments int, attempts int) bool {
	if progress == nil || maxBytes < 1 || progress.Attempt < 1 || progress.Attempt > attempts || progress.DownloadedBytes < 0 || progress.DownloadedBytes > maxBytes || progress.TotalBytes < 0 || progress.TotalBytes > maxBytes || (progress.TotalBytes > 0 && progress.DownloadedBytes > progress.TotalBytes) || progress.CompletedFragments < 0 || progress.TotalFragments < 0 || progress.TotalFragments > fragments || progress.CompletedFragments > progress.TotalFragments {
		return false
	}
	switch progress.Stage {
	case "resolving", "downloading", "remuxing", "validating", "ready":
	default:
		return false
	}
	stamp, err := time.Parse(time.RFC3339Nano, progress.UpdatedAt)
	return err == nil && !stamp.IsZero() && !stamp.After(time.Now().UTC().Add(time.Minute))
}
