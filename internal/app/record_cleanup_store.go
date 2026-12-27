package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
	"time"
)

const recordCleanupBatchSize = 200 // 每批最多读取或删除 200 条，避免长期占用唯一数据库连接。

// pruneJobRecords 清理过期的终态任务，每批共享任务取消、重试与执行器收尾的锁。
func (a *App) pruneJobRecords(ctx context.Context, cutoff time.Time) (int64, error) {
	var after, removed int64
	for {
		last, count, err := a.pruneJobRecordBatch(ctx, cutoff, after)
		removed += count
		if err != nil || last == after {
			return removed, err
		}
		after = last
	}
}

// pruneJobRecordBatch 排除仍在退出的执行器以及所有可追溯的业务扫描引用。
func (a *App) pruneJobRecordBatch(ctx context.Context, cutoff time.Time, after int64) (int64, int64, error) {
	a.mu.Lock()
	defer a.mu.Unlock()
	// 旧记录使用可变长度的 RFC3339 小数秒，按真正的时间比较，不能直接比较文本。
	rows, err := a.db.QueryContext(ctx, `SELECT id FROM jobs WHERE id>? AND status IN ('completed','failed','cancelled')
		AND julianday(updated_at)<julianday(?) ORDER BY id LIMIT ?`, after, cutoff.Format(time.RFC3339Nano), recordCleanupBatchSize)
	if err != nil {
		return after, 0, err
	}
	last := after
	ids := make([]any, 0, recordCleanupBatchSize)
	for rows.Next() {
		if err = rows.Scan(&last); err != nil {
			break
		}
		if _, executing := a.cancels[last]; !executing {
			ids = append(ids, last)
		}
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil || len(ids) == 0 {
		return last, 0, err
	}
	// 在删除语句内读取下载、收集与上传的反向引用，防止读取候选后新出现的引用被遗漏。
	placeholders := strings.TrimSuffix(strings.Repeat("?,", len(ids)), ",")
	result, err := a.db.ExecContext(ctx, `DELETE FROM jobs WHERE id IN (`+placeholders+`)
		AND id NOT IN (SELECT scan_job_id FROM downloads WHERE scan_job_id>0
			UNION SELECT job_id FROM collection_tasks WHERE job_id>0
			UNION SELECT CAST(substr(stage,6) AS INTEGER) FROM uploads WHERE stage LIKE 'scan:%')`, ids...)
	if err != nil {
		return last, 0, err
	}
	count, err := result.RowsAffected()
	return last, count, err
}

// scheduledCollectionReferences 将用于发布、章节映射或外部自动入库的状态继续保留。
const scheduledCollectionReferences = `EXISTS (SELECT 1 FROM collection_import_observations o WHERE o.request_id=t.request_id OR o.task_id=t.id)
	OR EXISTS (SELECT 1 FROM comic_task_chapters WHERE task_id=t.id)
	OR EXISTS (SELECT 1 FROM comic_chapter_items WHERE task_id=t.id)`

// checkScheduledCollectionReferences 在预约与事务内都核对长期业务引用。
func checkScheduledCollectionReferences(ctx context.Context, query interface {
	QueryRowContext(context.Context, string, ...any) *sql.Row
}, task collectionTaskRecord) error {
	var linked bool
	if err := query.QueryRowContext(ctx, `SELECT (`+scheduledCollectionReferences+`) FROM collection_tasks t WHERE t.id=?`, task.ID).Scan(&linked); err != nil {
		return err
	}
	if linked {
		return collectionProblem(409, "收集任务仍有入库或漫集业务引用，已保留原记录")
	}
	return nil
}

// pruneCollectionRecords 清理可安全删除的失败任务和已入库任务的旧事件。
func (a *App) pruneCollectionRecords(ctx context.Context, cutoff time.Time) (int64, int64, error) {
	removed, err := a.pruneImportedCollectionEvents(ctx, cutoff)
	if err != nil {
		return removed, 0, err
	}
	var after, failed int64
	for {
		batch, err := a.expiredCollectionTasks(ctx, cutoff, after)
		if err != nil || len(batch) == 0 {
			return removed, failed, err
		}
		for _, task := range batch {
			if ctx.Err() != nil {
				return removed, failed, ctx.Err()
			}
			after = task.row
			err = a.removeStoppedCollectionTask(ctx, task.id, task.revision, cutoff)
			if err == nil {
				removed++
			} else if !errors.Is(err, sql.ErrNoRows) {
				failed++
				a.logger.WarnContext(ctx, "定时清理未能移除收集任务，已保留原记录", "taskId", task.id, "reason", err.Error())
			}
		}
	}
}

// expiredCollectionTask 记录预约前读到的候选快照，只持有必要字段。
type expiredCollectionTask struct {
	row      int64  // 本轮分批遍历的位置。
	id       string // 原收集任务编号。
	revision int64  // 核对状态变化所需的修订号。
}

// expiredCollectionTasks 排除仍有业务用途的任务，执行端或文件归属由原删除流程确认。
func (a *App) expiredCollectionTasks(ctx context.Context, cutoff time.Time, after int64) ([]expiredCollectionTask, error) {
	rows, err := a.db.QueryContext(ctx, `SELECT t.rowid,t.id,t.revision FROM collection_tasks t
		WHERE t.rowid>? AND t.state IN ('failed','canceled') AND t.import_state IN ('pending','failed')
		AND t.kind IN ('register','web','local','remote','jmcomic','uav') AND t.ready=0 AND t.job_id=0
		AND t.candidate_id='' AND t.download_id='' AND json_array_length(t.item_ids)=0
		AND NOT EXISTS (SELECT 1 FROM collection_candidates c WHERE json_extract(c.body,'$.taskId')=t.id)
		AND NOT (`+scheduledCollectionReferences+`) AND julianday(t.updated_at)<julianday(?)
		ORDER BY t.rowid LIMIT ?`, after, cutoff.Format(time.RFC3339Nano), recordCleanupBatchSize)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var tasks []expiredCollectionTask
	for rows.Next() {
		var task expiredCollectionTask
		if err = rows.Scan(&task.row, &task.id, &task.revision); err != nil {
			return nil, err
		}
		tasks = append(tasks, task)
	}
	return tasks, rows.Err()
}

// pruneImportedCollectionEvents 只移除已确认入库任务的过期过程日志，保留权威任务行。
func (a *App) pruneImportedCollectionEvents(ctx context.Context, cutoff time.Time) (int64, error) {
	var after, removed int64
	for {
		var last int64
		err := a.db.QueryRowContext(ctx, `SELECT COALESCE(max(id),0) FROM (
			SELECT id FROM collection_task_events WHERE id>? ORDER BY id LIMIT ?)`, after, recordCleanupBatchSize).Scan(&last)
		if err != nil || last == 0 {
			return removed, err
		}
		result, err := a.db.ExecContext(ctx, `DELETE FROM collection_task_events WHERE id>? AND id<=? AND julianday(created_at)<julianday(?)
			AND task_id IN (SELECT t.id FROM collection_tasks t WHERE t.state='completed' AND t.import_state='imported'
			AND t.kind<>'bt' AND t.candidate_id='' AND t.download_id=''
			AND NOT EXISTS (SELECT 1 FROM collection_candidates c WHERE json_extract(c.body,'$.taskId')=t.id))`,
			after, last, cutoff.Format(time.RFC3339Nano))
		if err != nil {
			return removed, err
		}
		count, err := result.RowsAffected()
		if err != nil {
			return removed, err
		}
		removed += count
		after = last
	}
}
