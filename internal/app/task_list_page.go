package app

import (
	"context"
	"database/sql"
)

// taskListPageWhere 仅按内部行号补齐当前页，排序由各业务列表提供。
const taskListPageWhere = " WHERE rowid IN (SELECT value FROM json_each(?)) ORDER BY "

// readTaskListPage 共用同一筛选结果，返回供 SQLite 补齐当前页的行号数组和总数。
func readTaskListPage(ctx context.Context, tx *sql.Tx, projection string, order string, args []any, size int, offset int) (string, int, error) {
	// 只暂存行号和排序字段。行号数组直接交给 SQLite，空页仍有筛选总数。
	query := `WITH filtered AS MATERIALIZED (` + projection + `)
	 SELECT count(*),CASE WHEN count(*)>? THEN (SELECT json_group_array(rowid) FROM (
	   SELECT rowid FROM filtered ORDER BY ` + order + ` LIMIT ? OFFSET ?
	 )) ELSE '[]' END FROM filtered`
	var ids string
	var total int
	err := tx.QueryRowContext(ctx, query, append(args, offset, size, offset)...).Scan(&total, &ids)
	return ids, total, err
}
