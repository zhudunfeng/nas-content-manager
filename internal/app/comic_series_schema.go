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

// schemaV14 允许手工章节无下载任务，原自动章节的任务引用和值原样复制。
const schemaV14 = `
CREATE TABLE comic_chapter_items_v14 (
 item_id INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
 series_id INTEGER NOT NULL REFERENCES comic_series(id) ON DELETE CASCADE,
 chapter_id TEXT NOT NULL, chapter_order INTEGER NOT NULL CHECK(chapter_order>0),
 chapter_title TEXT NOT NULL, page_count INTEGER NOT NULL CHECK(page_count>0),
 task_id TEXT REFERENCES collection_tasks(id),
 CHECK(task_id IS NOT NULL OR chapter_id='local-'||item_id)
) STRICT;
INSERT INTO comic_chapter_items_v14(item_id,series_id,chapter_id,chapter_order,chapter_title,page_count,task_id)
 SELECT item_id,series_id,chapter_id,chapter_order,chapter_title,page_count,task_id FROM comic_chapter_items;
DROP TABLE comic_chapter_items;
ALTER TABLE comic_chapter_items_v14 RENAME TO comic_chapter_items;
CREATE INDEX idx_comic_chapters_order ON comic_chapter_items(series_id,chapter_order,chapter_id,item_id);
CREATE INDEX idx_comic_chapters_task ON comic_chapter_items(task_id);
`

// migrateManualComicChaptersSchema 在单一事务中重新生成章节表及原索引，保留原有章节和外键。
func migrateManualComicChaptersSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if err = checkComicSeriesSchemaStructure(ctx, tx, false); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, schemaV14); err != nil {
		return err
	}
	if err = checkComicSeriesSchemaStructure(ctx, tx, true); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=14"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkComicSeriesSchemaStructure 核验普通STRICT表、非隐藏字段及当前版本的章节来源列约束。
func checkComicSeriesSchemaStructure(ctx context.Context, reader recycleSchemaReader, allowsManual bool) error {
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
		rows, err := reader.QueryContext(ctx, `SELECT name,type,hidden,"notnull" FROM pragma_table_xinfo(?)`, table)
		if err != nil {
			return errors.New("漫集字段不可读取")
		}
		count, valid := 0, true
		for rows.Next() {
			var name, kind string
			var hidden int
			var notNull bool
			if rows.Scan(&name, &kind, &hidden, &notNull) != nil || hidden != 0 || expected[name] != kind ||
				table == "comic_chapter_items" && name == "task_id" && notNull == allowsManual {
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
