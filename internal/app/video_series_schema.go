package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// schemaV12 增量保存媒体库内剧集、分集归属及下载时冻结的归组意图，不重建原媒体或个人进度。
const schemaV12 = `
CREATE TABLE video_series (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
 title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 160),
 normalized_title TEXT NOT NULL CHECK(length(normalized_title)>0),
 revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 UNIQUE(library_id,normalized_title)
) STRICT;
CREATE TABLE video_episodes (
 item_id INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
 series_id INTEGER REFERENCES video_series(id) ON DELETE CASCADE,
 season_number INTEGER NOT NULL CHECK(season_number BETWEEN 0 AND 999),
 episode_number INTEGER NOT NULL CHECK(episode_number BETWEEN 1 AND 9999),
 episode_title TEXT NOT NULL DEFAULT '' CHECK(length(episode_title)<=240),
 metadata_source TEXT NOT NULL CHECK(metadata_source IN('auto','manual')),
 CHECK(series_id IS NOT NULL OR metadata_source='manual')
) STRICT;
CREATE INDEX idx_video_episodes_order ON video_episodes(series_id,season_number,episode_number,item_id);
CREATE TABLE video_download_series (
 download_id TEXT PRIMARY KEY REFERENCES downloads(id) ON DELETE CASCADE,
 title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 160),
 season_number INTEGER NOT NULL CHECK(season_number BETWEEN 0 AND 999)
) STRICT;
`

// migrateVideoSeriesSchema 在单个短事务内创建全部新对象，任何冲突均回滚并保留旧版本。
func migrateVideoSeriesSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV12); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=12"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkVideoSeriesSchemaStructure 核对三张普通严格表及完整非隐藏字段，不把伪造版本号视为兼容结构。
func checkVideoSeriesSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	columns := map[string]string{
		"video_series":          "id:INTEGER library_id:INTEGER title:TEXT normalized_title:TEXT revision:INTEGER created_at:TEXT updated_at:TEXT",
		"video_episodes":        "item_id:INTEGER series_id:INTEGER season_number:INTEGER episode_number:INTEGER episode_title:TEXT metadata_source:TEXT",
		"video_download_series": "download_id:TEXT title:TEXT season_number:INTEGER",
	}
	for table, declaration := range columns {
		var strict int
		if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name=?", table).Scan(&strict); err != nil || strict != 1 {
			return errors.New("剧集严格表结构不受支持")
		}
		expected := make(map[string]string)
		for _, field := range strings.Fields(declaration) {
			parts := strings.SplitN(field, ":", 2)
			expected[parts[0]] = parts[1]
		}
		rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden FROM pragma_table_xinfo(?)", table)
		if err != nil {
			return errors.New("剧集字段不可读取")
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
			return errors.New("剧集字段类型不受支持")
		}
	}
	return nil
}
