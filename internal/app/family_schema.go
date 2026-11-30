package app

import (
	"context"
	"database/sql"
	"errors"
	"time"
)

// schemaV7 移除旧单账号限制，保留原账号标识并默认拒绝新成员访问任何媒体库。
const schemaV7 = `
CREATE TABLE family_users_next (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 username TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL,
 auth_revision INTEGER NOT NULL DEFAULT 0 CHECK(auth_revision>=0),
 role TEXT NOT NULL DEFAULT 'viewer' CHECK(role IN ('admin','viewer')),
 disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1)),
 CHECK(id<>1 OR (role='admin' AND disabled=0))
);
INSERT INTO family_users_next(id,username,password_hash,auth_revision,role,disabled)
 SELECT id,username,password_hash,auth_revision,'admin',0 FROM users;
DROP TABLE users;
ALTER TABLE family_users_next RENAME TO users;
CREATE TABLE library_grants (
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
 PRIMARY KEY(user_id,library_id)
);
CREATE INDEX idx_library_grants_library ON library_grants(library_id,user_id);
`

// migrateFamilySchema 在专用连接上重建账号表，关闭外键仅限迁移且所有子表必须完整保留。
func migrateFamilySchema(ctx context.Context, db *sql.DB) (resultErr error) {
	conn, err := db.Conn(ctx)
	if err != nil {
		return err
	}
	defer func() { resultErr = errors.Join(resultErr, conn.Close()) }()
	// SQLite 必须在事务外关闭外键；先改旧表名称会令子表外键追踪到临时表，因此只替换新表。
	if _, err = conn.ExecContext(ctx, "PRAGMA foreign_keys=OFF"); err != nil {
		return err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_, restoreErr := conn.ExecContext(cleanup, "PRAGMA foreign_keys=ON")
		var enabled int
		if restoreErr == nil {
			restoreErr = conn.QueryRowContext(cleanup, "PRAGMA foreign_keys").Scan(&enabled)
			if restoreErr == nil && enabled != 1 {
				restoreErr = errors.New("家庭共享迁移后外键未恢复")
			}
		}
		resultErr = errors.Join(resultErr, restoreErr)
	}()
	var enabled int
	if err = conn.QueryRowContext(ctx, "PRAGMA foreign_keys").Scan(&enabled); err != nil || enabled != 0 {
		return errors.Join(err, errors.New("家庭共享迁移无法安全准备外键边界"))
	}
	tx, err := conn.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer func() {
		if rollbackErr := tx.Rollback(); rollbackErr != nil && rollbackErr != sql.ErrTxDone {
			resultErr = errors.Join(resultErr, rollbackErr)
		}
	}()
	if _, err = tx.ExecContext(ctx, schemaV7); err != nil {
		return err
	}
	rows, err := tx.QueryContext(ctx, "PRAGMA foreign_key_check")
	if err != nil {
		return err
	}
	hasViolation := rows.Next()
	iterationErr, closeErr := rows.Err(), rows.Close()
	if hasViolation || iterationErr != nil || closeErr != nil {
		return errors.Join(iterationErr, closeErr, errors.New("家庭共享迁移外键检查失败"))
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=7"); err != nil {
		return err
	}
	return tx.Commit()
}
