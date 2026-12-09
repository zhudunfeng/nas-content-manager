package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// schemaV10 增量保存个人同类型合集及成员关系，不改写既有媒体、来源或个人进度。
const schemaV10 = `
CREATE TABLE media_albums (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80 AND instr(name,char(0))=0),
 type TEXT NOT NULL CHECK(type IN ('video','image','comic')),
 revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
) STRICT;
CREATE INDEX idx_media_albums_owner ON media_albums(user_id,type,id);
CREATE TABLE media_album_items (
 album_id INTEGER NOT NULL REFERENCES media_albums(id) ON DELETE CASCADE,
 item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 added_at TEXT NOT NULL,
 PRIMARY KEY(album_id,item_id)
) STRICT;
CREATE INDEX idx_media_album_items_item ON media_album_items(item_id);
`

// migrateMediaAlbumSchema 在单个短事务内建立两表并推进版本，冲突时不接管外来对象。
func migrateMediaAlbumSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV10); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=10"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkMediaAlbumSchemaStructure 供快照与离线维护检查真实严格表及完整非隐藏字段集合。
func checkMediaAlbumSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	columns := map[string]string{
		"media_albums":      "id:INTEGER user_id:INTEGER name:TEXT type:TEXT revision:INTEGER created_at:TEXT updated_at:TEXT",
		"media_album_items": "album_id:INTEGER item_id:INTEGER added_at:TEXT",
	}
	for table, declaration := range columns {
		var strict int
		if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name=?", table).Scan(&strict); err != nil || strict != 1 {
			return errors.New("合集严格表结构不受支持")
		}
		expected := make(map[string]string)
		for _, field := range strings.Fields(declaration) {
			parts := strings.SplitN(field, ":", 2)
			expected[parts[0]] = parts[1]
		}
		rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden FROM pragma_table_xinfo(?)", table)
		if err != nil {
			return errors.New("合集字段不可读取")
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
			return errors.New("合集字段类型不受支持")
		}
	}
	return nil
}
