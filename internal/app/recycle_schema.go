package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// schemaV9 保存独立于媒体库生命周期的回收凭据，媒体索引仍承载个人状态。
const schemaV9 = `
CREATE TABLE recycle_entries (
 id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL UNIQUE, library_id INTEGER NOT NULL,
 library_name TEXT NOT NULL, title TEXT NOT NULL, library_path TEXT NOT NULL, relative_path TEXT NOT NULL,
 token TEXT NOT NULL UNIQUE, parent_identity TEXT NOT NULL, bin_identity TEXT NOT NULL, payload_identity TEXT NOT NULL,
 size INTEGER NOT NULL, is_dir INTEGER NOT NULL CHECK(is_dir IN (0,1)),
 deleted_ms INTEGER NOT NULL, expires_ms INTEGER NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('moving','ready','restoring','purging')),
 last_error TEXT NOT NULL DEFAULT '', manifest TEXT NOT NULL DEFAULT '[]'
) STRICT;
CREATE INDEX idx_recycle_expiry ON recycle_entries(state,expires_ms,id);
CREATE TABLE recycle_settings (
 id INTEGER PRIMARY KEY CHECK(id=1),
 retention_days INTEGER NOT NULL CHECK(retention_days BETWEEN 1 AND 3650),
 revision INTEGER NOT NULL CHECK(revision>0)
) STRICT;
INSERT INTO recycle_settings(id,retention_days,revision) VALUES(1,30,1);
`

// migrateRecycleSchema 以单个事务推进数据库版本，保留既有索引及个人数据。
func migrateRecycleSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV9); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=9"); err != nil {
		return err
	}
	return tx.Commit()
}

// recycleSchemaReader 允许快照连接和离线维护事务复用同一只读结构核验。
type recycleSchemaReader interface {
	QueryContext(ctx context.Context, query string, args ...any) (*sql.Rows, error)
	QueryRowContext(ctx context.Context, query string, args ...any) *sql.Row
}

// checkRecycleSchemaStructure 核对两张真实严格表、精确列和合法配置单例，不读取回收路径数据。
func checkRecycleSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	columns := map[string]string{
		"recycle_entries":  "id:INTEGER item_id:INTEGER library_id:INTEGER library_name:TEXT title:TEXT library_path:TEXT relative_path:TEXT token:TEXT parent_identity:TEXT bin_identity:TEXT payload_identity:TEXT size:INTEGER is_dir:INTEGER deleted_ms:INTEGER expires_ms:INTEGER state:TEXT last_error:TEXT manifest:TEXT",
		"recycle_settings": "id:INTEGER retention_days:INTEGER revision:INTEGER",
	}
	for table, declaration := range columns {
		var strict int
		if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name=?", table).Scan(&strict); err != nil || strict != 1 {
			return errors.New("回收站严格表结构不受支持")
		}
		expected := make(map[string]string)
		for _, field := range strings.Fields(declaration) {
			parts := strings.SplitN(field, ":", 2)
			expected[parts[0]] = parts[1]
		}
		rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden FROM pragma_table_xinfo(?)", table)
		if err != nil {
			return errors.New("回收站字段不可读取")
		}
		count, valid := 0, true
		for rows.Next() {
			var name, kind string
			var hidden int
			if rows.Scan(&name, &kind, &hidden) != nil || hidden != 0 || expected[name] != kind {
				valid = false
			}
			count++
		}
		readErr, closeErr := rows.Err(), rows.Close()
		if !valid || count != len(expected) || errors.Join(readErr, closeErr) != nil {
			return errors.New("回收站字段类型不受支持")
		}
	}
	var count, valid int
	err := reader.QueryRowContext(ctx, `SELECT count(*),coalesce(sum(id=1 AND retention_days BETWEEN 1 AND 3650 AND revision>0),0) FROM recycle_settings`).Scan(&count, &valid)
	if err != nil || count != 1 || valid != 1 {
		return errors.New("回收站配置单例不受支持")
	}
	return nil
}
