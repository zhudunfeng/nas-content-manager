package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"time"

	"nas-content-manager/internal/collectioncontract"
)

// collectionTaskDeletable 只允许删除未发布且没有下载或入库副作用的失败收集记录。
func (a *App) collectionTaskDeletable(ctx context.Context, task collectionTaskRecord) error {
	if task.State != "failed" && task.State != "canceled" {
		return collectionProblem(409, "只有已停止的失败或取消任务能够删除；活动或待对账任务请先核对状态")
	}
	if task.Kind == "bt" || task.CandidateID != "" || task.DownloadID != "" {
		return collectionProblem(409, "BT 或候选关联任务请前往下载中心管理，不能在收集中心删除")
	}
	if task.Ready || task.JobID != 0 || len(task.ItemIDs) != 0 || (task.ImportState != "pending" && task.ImportState != "failed") {
		return collectionProblem(409, "任务已发布或已经进入入库流程，不能删除收集记录")
	}
	var candidateLinks int
	if err := a.db.QueryRowContext(ctx, "SELECT count(*) FROM collection_candidates WHERE json_extract(body,'$.taskId')=?", task.ID).Scan(&candidateLinks); err != nil {
		return collectionProblem(500, "候选关联状态无法确认，暂不能删除任务")
	}
	if candidateLinks != 0 {
		return collectionProblem(409, "任务仍关联 RSS 候选，请前往下载中心管理")
	}
	switch task.Kind {
	case "register":
		// 只读登记的最终路径是来源目录，删除只移除任务记录，绝不接触该路径。
		return nil
	case "web", "local", "remote", "jmcomic", "uav":
	default:
		return collectionProblem(409, "此类任务没有安全删除流程，请保留记录核对")
	}
	if task.LocalRoot == "" || filepath.Clean(task.LocalRoot) != filepath.Clean(a.config.Collection.ReadRoot) {
		return collectionProblem(409, "原执行端映射已变化，恢复原映射后才能核对删除")
	}
	// 任务创建时已保存预期成品路径，是否发布必须检查真实固定目录而不是路径是否为空。
	if _, err := os.Lstat(filepath.Join(task.LocalRoot, "complete", task.ID)); !os.IsNotExist(err) {
		return collectionProblem(409, "任务存在成品目录或成品状态无法确认，不能删除")
	}
	return nil
}

// collectionAttachUAVSite 仅将已校验的固定来源代号补充到任务详情。
func (a *App) collectionAttachUAVSite(task *collectionTaskRecord) {
	if task.Kind != "uav" {
		return
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return
	}
	private, err := a.readCollectionPrivate(plan.PrivateID)
	if err != nil || private.Request.Kind != "uav" || !collectioncontract.ValidUAVSite(private.Request.UAVSite) {
		return
	}
	task.UAVSite = private.Request.UAVSite
}

// collectionDeleteTask 先确认同一执行端安全清理，再以短事务释放原任务的去重身份。
func (a *App) collectionDeleteTask(w http.ResponseWriter, r *http.Request) {
	var input struct {
		Revision int64 `json:"revision"` // 当前任务修订号，防止删除迟到的旧快照。
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	if !validDownloadUUID(r.PathValue("id")) || input.Revision < 1 {
		fail(w, 400, "任务编号或修订号无效，请重新读取任务")
		return
	}
	err := a.removeStoppedCollectionTask(r.Context(), r.PathValue("id"), input.Revision, time.Time{})
	if errors.Is(err, sql.ErrNoRows) {
		fail(w, 404, "收集任务不存在或已经删除")
		return
	}
	if err != nil {
		collectionFail(w, err)
		return
	}
	respond(w, 200, map[string]bool{"ok": true})
}

// reserveStoppedCollectionTask 核对最新记录并占用删除资格；非零截止点表示自动清理。
func (a *App) reserveStoppedCollectionTask(ctx context.Context, id string, revision int64, cutoff time.Time) (collectionTaskRecord, error) {
	a.collections.mu.Lock()
	defer a.collections.mu.Unlock()
	task, err := a.collectionTaskByID(ctx, id)
	if err != nil {
		if !errors.Is(err, sql.ErrNoRows) {
			a.logger.ErrorContext(ctx, "收集删除任务状态读取失败", "reason", err.Error())
			return task, collectionProblem(500, "收集任务读取失败，请稍后重试")
		}
		return task, err
	}
	if task.Revision != revision {
		err = collectionProblem(409, "任务版本已更新，请刷新后删除")
	}
	if err == nil && !cutoff.IsZero() {
		updated, parseErr := time.Parse(time.RFC3339Nano, task.UpdatedAt)
		if parseErr != nil || !updated.Before(cutoff) {
			err = collectionProblem(409, "收集任务尚未确认过期，已保留原记录")
		} else {
			err = checkScheduledCollectionReferences(ctx, a.db, task)
		}
	}
	if err == nil {
		err = a.collectionTaskDeletable(ctx, task)
	}
	if err == nil && a.collections.deleting[task.ID] {
		err = collectionProblem(409, "此任务正在核对并删除，请等待结果后重新读取")
	}
	if err != nil {
		return task, err
	}
	if a.collections.deleting == nil {
		a.collections.deleting = map[string]bool{}
	}
	a.collections.deleting[task.ID] = true
	return task, nil
}

// removeStoppedCollectionTask 让手动删除和定时清理共用执行端核对、任务占用及事务。
func (a *App) removeStoppedCollectionTask(ctx context.Context, id string, revision int64, cutoff time.Time) error {
	task, err := a.reserveStoppedCollectionTask(ctx, id, revision, cutoff)
	if err != nil {
		return err
	}
	defer func() {
		a.collections.mu.Lock()
		delete(a.collections.deleting, task.ID)
		a.collections.mu.Unlock()
	}()

	// 核对期间只保留本任务占用；不跨网络持有数据库事务或全局业务锁。
	cleanupContext, cancel := context.WithTimeout(ctx, 20*time.Second)
	defer cancel()
	if task.Kind != "register" {
		if err = a.collectionDeleteWorkerOperation(cleanupContext, task); err != nil {
			a.logger.WarnContext(ctx, "失败收集任务删除未完成，原记录保留", "taskId", task.ID, "reason", err.Error())
			return err
		}
	}
	a.collections.mu.Lock()
	defer a.collections.mu.Unlock()
	err = a.deleteCollectionTaskRecord(ctx, task, !cutoff.IsZero())
	if err != nil {
		return err
	}
	a.cleanupDeletedCollectionPrivate(ctx, task)
	a.logger.InfoContext(ctx, "失败或取消的收集任务和事件已清理", "taskId", task.ID, "kind", task.Kind)
	return nil
}

// collectionDeleteWorkerOperation 绑定原实例、请求摘要和操作状态后请求执行端清理隔离暂存。
func (a *App) collectionDeleteWorkerOperation(ctx context.Context, task collectionTaskRecord) error {
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return collectionProblem(409, "原收集计划损坏，无法确认执行端归属，删除未完成")
	}
	private, err := a.readCollectionPrivate(plan.PrivateID)
	if err != nil || private.WorkerInstance == "" || private.Request.Kind != task.Kind {
		return collectionProblem(409, "原私密计划缺失或归属不符，恢复原计划后才能核对删除")
	}
	var capabilities collectioncontract.Capabilities
	if _, err = a.collectionWorkerCall(ctx, http.MethodGet, "/v1/capabilities", nil, &capabilities); err != nil {
		return err
	}
	if capabilities.Version != collectioncontract.Version || capabilities.InstanceID != private.WorkerInstance {
		return collectionProblem(409, "当前执行端与原任务实例不同，恢复原执行端后才能删除")
	}
	request := private.Request
	request.ID = task.ID
	request.PreviewID = ""
	expectedHash := collectionDigest(collectionJSON(request))
	var operation collectioncontract.Operation
	status, err := a.collectionWorkerCall(ctx, http.MethodGet, "/v1/operations/"+task.ID, nil, &operation)
	if status == http.StatusNotFound {
		// 同一持久实例已确认没有该操作，允许清理仅保留在应用端的失败记录。
		return nil
	}
	if err != nil {
		return err
	}
	if operation.ID != task.ID || operation.Kind != task.Kind || operation.RequestHash != expectedHash {
		return collectionProblem(409, "执行端操作与原计划不一致，已停止删除并保留任务记录")
	}
	if operation.RelativeDir != "" && operation.RelativeDir != "staging/"+task.ID {
		return collectionProblem(409, "执行端操作目录不属于该任务的隔离暂存，删除未完成")
	}
	if operation.State != "failed" && operation.State != "canceled" {
		return collectionProblem(409, "原执行端操作尚未确认失败或取消，不能删除，请重新读取任务")
	}
	var result struct {
		Removed bool `json:"removed"` // 执行端明确确认私有操作及隔离暂存已经移除。
	}
	input := struct {
		RequestHash string `json:"requestHash"` // 将删除动作绑定同一不可变获取意图。
	}{RequestHash: expectedHash}
	status, err = a.collectionWorkerCall(ctx, http.MethodDelete, "/v1/operations/"+task.ID, input, &result)
	if status == http.StatusNotFound {
		// 旧worker可能把未知DELETE路由也映射为404；只有后续GET确认操作确实消失才安全接受。
		status, err = a.collectionWorkerCall(ctx, http.MethodGet, "/v1/operations/"+task.ID, nil, &operation)
		if status == http.StatusNotFound {
			return nil
		}
		if err != nil {
			return err
		}
		return collectionProblem(409, "执行端未执行安全删除操作，原任务记录保留；请升级执行端后重试")
	}
	if err != nil {
		return err
	}
	if !result.Removed {
		return collectionProblem(502, "执行端未明确确认清理完成，原任务记录保留，请重新读取后重试")
	}
	return nil
}

// deleteCollectionTaskRecord 在同一事务重新校验快照并删除事件和任务，原子释放请求号与指纹。
func (a *App) deleteCollectionTaskRecord(ctx context.Context, expected collectionTaskRecord, scheduled bool) error {
	// 完成目录检查放在事务外，避免数据库写锁跨越文件系统访问。
	current, err := a.collectionTaskByID(ctx, expected.ID)
	if err != nil {
		return collectionProblem(409, "任务记录已变化，请重新读取确认删除结果")
	}
	if current.Revision != expected.Revision || current.Plan != expected.Plan || current.Kind != expected.Kind || current.Fingerprint != expected.Fingerprint {
		return collectionProblem(409, "任务版本已更新，删除未完成，请重新读取")
	}
	if err = a.collectionTaskDeletable(ctx, current); err != nil {
		return err
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	task, err := scanCollectionTask(tx.QueryRowContext(ctx, collectionSelect+" WHERE id=?", expected.ID))
	if err != nil {
		return collectionProblem(409, "任务记录已变化，请重新读取确认删除结果")
	}
	if task.Revision != expected.Revision || task.Plan != expected.Plan || task.Kind != expected.Kind || task.Fingerprint != expected.Fingerprint {
		return collectionProblem(409, "任务版本已更新，删除未完成，请重新读取")
	}
	if scheduled {
		if err = checkScheduledCollectionReferences(ctx, tx, task); err != nil {
			return err
		}
	}
	// 文件检查已在网络前和执行端完成，事务内仅校验数据库事实，不访问文件系统。
	if task.State != "failed" && task.State != "canceled" || task.Kind == "bt" || task.CandidateID != "" || task.DownloadID != "" || task.Ready || task.JobID != 0 || len(task.ItemIDs) != 0 || (task.ImportState != "pending" && task.ImportState != "failed") {
		return collectionProblem(409, "任务已进入其他流程，不能删除原记录")
	}
	var candidateLinks int
	if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM collection_candidates WHERE json_extract(body,'$.taskId')=?", task.ID).Scan(&candidateLinks); err != nil || candidateLinks != 0 {
		return collectionProblem(409, "任务仍关联 RSS 候选或候选状态无法确认，删除未完成")
	}
	if _, err = tx.ExecContext(ctx, "DELETE FROM collection_task_events WHERE task_id=?", task.ID); err != nil {
		return err
	}
	result, err := tx.ExecContext(ctx, "DELETE FROM collection_tasks WHERE id=? AND revision=?", task.ID, expected.Revision)
	if err != nil {
		return err
	}
	count, err := result.RowsAffected()
	if err != nil || count != 1 {
		return collectionProblem(409, "任务版本已更新，请重新读取删除结果")
	}
	return tx.Commit()
}

// cleanupDeletedCollectionPrivate 只清理已经无预览或其他记录引用的原私密文件。
func (a *App) cleanupDeletedCollectionPrivate(ctx context.Context, task collectionTaskRecord) {
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil || !validDownloadUUID(plan.PrivateID) {
		return
	}
	// 接受任务时复用预览私密快照；仍被预览或其他任务引用时必须保留。
	var references int
	err := a.db.QueryRowContext(ctx, `SELECT
		(SELECT count(*) FROM collection_previews WHERE private_ref=?) +
		(SELECT count(*) FROM collection_tasks WHERE json_extract(plan,'$.privateId')=?) +
		(SELECT count(*) FROM collection_sources WHERE id=?) +
		(SELECT count(*) FROM collection_candidates WHERE id=?) +
		(SELECT count(*) FROM collection_external_connections WHERE private_ref=?) +
		(SELECT count(*) FROM collection_external_actions WHERE private_ref=?) +
		(SELECT count(*) FROM collection_external_choices WHERE private_ref=?)`, plan.PrivateID, plan.PrivateID, plan.PrivateID, plan.PrivateID, plan.PrivateID, plan.PrivateID, plan.PrivateID).Scan(&references)
	if err != nil || references != 0 {
		return
	}
	path, err := a.collectionSecretPath(plan.PrivateID)
	if err != nil {
		return
	}
	info, err := os.Lstat(path)
	if os.IsNotExist(err) {
		return
	}
	if err != nil || !info.Mode().IsRegular() {
		a.logger.WarnContext(ctx, "已删除收集任务的无引用私密文件状态异常，已保留文件", "taskId", task.ID)
		return
	}
	if err = os.Remove(path); err != nil && !os.IsNotExist(err) {
		a.logger.WarnContext(ctx, "已删除收集任务的无引用私密文件清理失败", "taskId", task.ID)
	}
}
