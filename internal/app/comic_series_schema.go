package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// schemaV13 保存作品、冻结章节目录及原媒体关系，不合并原文件或个人进度。
const schemaV13 = `
CREATE TABLE comic_series (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
 provider TEXT NOT NULL CHECK(provider='jmcomic'), source_id TEXT NOT NULL,
 album_id TEXT NOT NULL, title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 512),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 UNIQUE(library_id,provider,source_id,album_id)
) STRICT;
CREATE TABLE comic_task_chapters (
 task_id TEXT NOT NULL REFERENCES collection_tasks(id) ON DELETE CASCADE,
 chapter_id TEXT NOT NULL, album_id TEXT NOT NULL,
 chapter_order INTEGER NOT NULL CHECK(chapter_order>0),
 relative_prefix TEXT NOT NULL, chapter_title TEXT NOT NULL,
 page_count INTEGER NOT NULL CHECK(page_count>0),
 mapping_version INTEGER NOT NULL CHECK(mapping_version=1),
 PRIMARY KEY(task_id,chapter_id), UNIQUE(task_id,relative_prefix)
) STRICT;
CREATE TABLE comic_chapter_items (
 item_id INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
 series_id INTEGER NOT NULL REFERENCES comic_series(id) ON DELETE CASCADE,
 chapter_id TEXT NOT NULL, chapter_order INTEGER NOT NULL CHECK(chapter_order>0),
 chapter_title TEXT NOT NULL, page_count INTEGER NOT NULL CHECK(page_count>0),
 task_id TEXT NOT NULL REFERENCES collection_tasks(id)
) STRICT;
CREATE INDEX idx_comic_chapters_order ON comic_chapter_items(series_id,chapter_order,chapter_id,item_id);
CREATE INDEX idx_comic_chapters_task ON comic_chapter_items(task_id);
`

// migrateComicSeriesSchema 在独立短事务中增量创建漫集结构，冲突时保留旧版本。
func migrateComicSeriesSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV13); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=13"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkComicSeriesSchemaStructure 核验全部普通STRICT表及非隐藏声明字段，拒绝伪造数据库头。
func checkComicSeriesSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	columns := map[string]string{
		"comic_series":        "id:INTEGER library_id:INTEGER provider:TEXT source_id:TEXT album_id:TEXT title:TEXT created_at:TEXT updated_at:TEXT",
		"comic_task_chapters": "task_id:TEXT chapter_id:TEXT album_id:TEXT chapter_order:INTEGER relative_prefix:TEXT chapter_title:TEXT page_count:INTEGER mapping_version:INTEGER",
		"comic_chapter_items": "item_id:INTEGER series_id:INTEGER chapter_id:TEXT chapter_order:INTEGER chapter_title:TEXT page_count:INTEGER task_id:TEXT",
	}
	for table, declaration := range columns {
		var strict int
		if err := reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name=?", table).Scan(&strict); err != nil || strict != 1 {
			return errors.New("漫集严格表结构不受支持")
		}
		expected := map[string]string{}
		for _, field := range strings.Fields(declaration) {
			parts := strings.SplitN(field, ":", 2)
			expected[parts[0]] = parts[1]
		}
		rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden FROM pragma_table_xinfo(?)", table)
		if err != nil {
			return errors.New("漫集字段不可读取")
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
			return errors.New("漫集字段类型不受支持")
		}
	}
	return nil
}
