package app

import (
	"context"
	"database/sql"
)

// schemaV8 增量保存目标偏好、异常事实和完成目录观察，不改写既有媒体与任务表。
const schemaV8 = `
CREATE TABLE acquisition_target_preferences(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,source_key TEXT NOT NULL,mode TEXT NOT NULL,content_type TEXT NOT NULL,body TEXT NOT NULL,root_signature TEXT NOT NULL,last_request_id TEXT NOT NULL,PRIMARY KEY(user_id,source_key,mode,content_type)) STRICT;
CREATE TABLE attention_items(id TEXT PRIMARY KEY,entity_kind TEXT NOT NULL,entity_id TEXT NOT NULL,cause_code TEXT NOT NULL,fact_hash TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN('open','resolved')),body TEXT NOT NULL) STRICT;
CREATE INDEX idx_attention_items_state ON attention_items(state,id);
CREATE TABLE collection_import_mappings(id TEXT PRIMARY KEY,source_id TEXT NOT NULL REFERENCES collection_sources(id),revision INTEGER NOT NULL CHECK(revision>0),body TEXT NOT NULL,root_signature TEXT NOT NULL,directory TEXT NOT NULL,baseline_complete INTEGER NOT NULL CHECK(baseline_complete IN(0,1))) STRICT;
CREATE TABLE collection_import_observations(mapping_id TEXT NOT NULL REFERENCES collection_import_mappings(id) ON DELETE CASCADE,unit_path TEXT NOT NULL,manifest_digest TEXT NOT NULL,files TEXT NOT NULL,first_seen_at TEXT NOT NULL,last_seen_at TEXT NOT NULL,stable_since TEXT NOT NULL,request_id TEXT NOT NULL UNIQUE,task_id TEXT NOT NULL DEFAULT '',state TEXT NOT NULL CHECK(state IN('baseline','pending','accepted','blocked')),last_error TEXT NOT NULL DEFAULT '',PRIMARY KEY(mapping_id,unit_path,manifest_digest)) STRICT;
CREATE INDEX idx_import_observations_task ON collection_import_observations(task_id);
`

// migrateAutomationSchema 在一个短事务内建立四表及新数据库头，冲突完整回滚。
func migrateAutomationSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV8); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=8"); err != nil {
		return err
	}
	return tx.Commit()
}
