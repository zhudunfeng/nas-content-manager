package app

import (
	"context"
	"database/sql"
	"errors"
)

// migrateScanJobSchema 为活跃扫描持久化全量请求或媒体增量目录。
func migrateScanJobSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV15); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, `INSERT OR IGNORE INTO scan_job_scopes(job_id,full_scan,relative_path)
		SELECT id,1,'' FROM jobs WHERE kind='scan' AND status IN ('queued','running')`); err != nil {
		return err
	}
	if err = checkScanJobSchemaStructure(ctx, tx); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=15"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkScanJobSchemaStructure 核验扫描范围表的严格字段、去重主键和级联归属。
func checkScanJobSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	var strict int
	if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name='scan_job_scopes'").Scan(&strict); err != nil || strict != 1 {
		return errors.New("扫描范围严格表结构不受支持")
	}
	expected := map[string]string{"job_id": "INTEGER", "full_scan": "INTEGER", "relative_path": "TEXT"}
	primaryKey := map[string]int{"job_id": 1, "full_scan": 2, "relative_path": 3}
	rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden,pk FROM pragma_table_xinfo('scan_job_scopes')")
	if err != nil {
		return errors.New("扫描范围字段不可读取")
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
		return errors.New("扫描范围字段或去重主键不受支持")
	}
	var foreignKeys int
	if err = reader.QueryRowContext(ctx, `SELECT count(*) FROM pragma_foreign_key_list('scan_job_scopes')
		WHERE "table"='jobs' AND "from"='job_id' AND "to"='id' AND upper(on_delete)='CASCADE'`).Scan(&foreignKeys); err != nil || foreignKeys != 1 {
		return errors.New("扫描范围任务归属结构不受支持")
	}
	return nil
}

// schemaV15 为扫描任务增加可恢复的全库与目录扫描范围。
const schemaV15 = `
CREATE TABLE scan_job_scopes (
	job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
	full_scan INTEGER NOT NULL CHECK(full_scan IN (0,1)),
	relative_path TEXT NOT NULL,
	PRIMARY KEY(job_id,full_scan,relative_path),
	CHECK((full_scan=1 AND relative_path='') OR (full_scan=0 AND length(relative_path)>0))
) STRICT;
`
