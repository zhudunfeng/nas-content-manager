package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// migrateVideoTranscodeSchema 为AVI转码建立独立发布事实和单项活跃任务约束。
func migrateVideoTranscodeSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV16); err != nil {
		return err
	}
	if err = checkUploadFileOutputSchemaStructure(ctx, tx); err != nil {
		return err
	}
	if err = checkVideoTranscodeOutputSchemaStructure(ctx, tx); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=16"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkVideoTranscodeOutputSchemaStructure 核对已有AVI任务的崩溃恢复成品账本。
func checkVideoTranscodeOutputSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	var strict int
	if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name='video_transcode_outputs'").Scan(&strict); err != nil || strict != 1 {
		return errors.New("视频转码恢复表结构不受支持")
	}
	expected := map[string]string{"job_id": "INTEGER", "relative_path": "TEXT", "size_bytes": "INTEGER", "sha256": "TEXT", "mod_time": "INTEGER"}
	primaryKey := map[string]int{"job_id": 1}
	rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden,pk FROM pragma_table_xinfo('video_transcode_outputs')")
	if err != nil {
		return errors.New("视频转码恢复字段不可读取")
	}
	count, valid := 0, true
	for rows.Next() {
		var name, kind string
		var hidden, primary int
		if rows.Scan(&name, &kind, &hidden, &primary) != nil || hidden != 0 || expected[name] != kind || primaryKey[name] != primary {
			valid = false
		}
		count++
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if !valid || count != len(expected) || errors.Join(readErr, closeErr) != nil {
		return errors.New("视频转码恢复字段或主键不受支持")
	}
	var foreignKeys int
	if err = reader.QueryRowContext(ctx, `SELECT count(*) FROM pragma_foreign_key_list('video_transcode_outputs')
		WHERE "table"='jobs' AND "from"='job_id' AND "to"='id' AND upper(on_delete)='CASCADE'`).Scan(&foreignKeys); err != nil || foreignKeys != 1 {
		return errors.New("视频转码恢复任务归属不受支持")
	}
	return nil
}

// checkUploadFileOutputSchemaStructure 核对AVI转码产物账本的严格字段和外键。
func checkUploadFileOutputSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	var strict int
	if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name='upload_file_outputs'").Scan(&strict); err != nil || strict != 1 {
		return errors.New("上传转码产物表结构不受支持")
	}
	expected := map[string]string{"file_id": "TEXT", "relative_path": "TEXT", "temp_path": "TEXT", "size_bytes": "INTEGER", "sha256": "TEXT", "mod_time": "INTEGER"}
	primaryKey := map[string]int{"file_id": 1}
	rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden,pk FROM pragma_table_xinfo('upload_file_outputs')")
	if err != nil {
		return errors.New("上传转码产物字段不可读取")
	}
	count, valid := 0, true
	for rows.Next() {
		var name, kind string
		var hidden, primary int
		if rows.Scan(&name, &kind, &hidden, &primary) != nil || hidden != 0 || expected[name] != kind || primaryKey[name] != primary {
			valid = false
		}
		count++
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if !valid || count != len(expected) || errors.Join(readErr, closeErr) != nil {
		return errors.New("上传转码产物字段或主键不受支持")
	}
	var foreignKeys int
	if err = reader.QueryRowContext(ctx, `SELECT count(*) FROM pragma_foreign_key_list('upload_file_outputs')
		WHERE "table"='upload_files' AND "from"='file_id' AND "to"='id' AND upper(on_delete)='CASCADE'`).Scan(&foreignKeys); err != nil || foreignKeys != 1 {
		return errors.New("上传转码产物归属结构不受支持")
	}
	var indexCount int
	if err = reader.QueryRowContext(ctx, "SELECT count(*) FROM sqlite_schema WHERE type='index' AND name='idx_transcode_active'").Scan(&indexCount); err != nil || indexCount != 1 {
		return errors.New("视频转码任务索引不可用")
	}
	return nil
}

// schemaV16 持久化上传AVI的发布产物，并阻止同一媒体重复排队转码。
const schemaV16 = `
CREATE TABLE upload_file_outputs(
	file_id TEXT PRIMARY KEY REFERENCES upload_files(id) ON DELETE CASCADE,
	relative_path TEXT NOT NULL CHECK(length(relative_path)>0),
	temp_path TEXT NOT NULL DEFAULT '',
	size_bytes INTEGER NOT NULL CHECK(size_bytes>0),
	sha256 TEXT NOT NULL CHECK(length(sha256)=64),
	mod_time INTEGER NOT NULL CHECK(mod_time>0)
) STRICT;
CREATE TABLE video_transcode_outputs(
	job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
	relative_path TEXT NOT NULL CHECK(length(relative_path)>0),
	size_bytes INTEGER NOT NULL CHECK(size_bytes>0),
	sha256 TEXT NOT NULL CHECK(length(sha256)=64),
	mod_time INTEGER NOT NULL CHECK(mod_time>0)
) STRICT;
CREATE UNIQUE INDEX idx_transcode_active ON jobs(item_id) WHERE kind='transcode' AND status IN ('queued','running');
`

// validUploadFileOutput 核验持久上传产物字段，拒绝路径、长度或摘要的含糊值。
func validUploadFileOutput(path string, tempPath string, size int64, sha256 string, modTime int64) bool {
	canonical, err := uploadPath(path)
	if err != nil || canonical != path || size <= 0 || len(sha256) != 64 || strings.Trim(sha256, "0123456789abcdef") != "" || modTime <= 0 {
		return false
	}
	if tempPath == "" {
		return true
	}
	temporary, err := uploadPath(tempPath)
	return err == nil && temporary == tempPath
}
