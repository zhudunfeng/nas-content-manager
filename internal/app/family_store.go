package app

import (
	"context"
	"database/sql"
	"errors"
	"math"
	"strings"
	"time"
)

// 家庭账号错误只携带固定业务语义，不包含底层 SQL 或秘密信息。
var (
	errFamilyForbidden = errors.New("家庭账号管理权限不足")
	errFamilyProtected = errors.New("不能停用或降级受保护管理员")
	errFamilyConflict  = errors.New("家庭账号修订冲突")
	errFamilyUsername  = errors.New("家庭账号名称冲突")
	errFamilyLibrary   = errors.New("家庭账号授权媒体库不存在")
	errFamilyLimit     = errors.New("家庭账号数量达到上限")
	errFamilyMissing   = errors.New("家庭账号不存在")
)

// validateFamilyActor 在当前事务中核对会话修订和实时管理员角色，阻止延迟请求继续行使已撤销权限。
func validateFamilyActor(ctx context.Context, tx *sql.Tx, actor accountMutationActor) (authenticatedAccountSession, error) {
	session, err := validateAccountMutation(ctx, tx, actor, time.Now())
	if err != nil {
		return session, err
	}
	if session.account.user.Role != "admin" {
		return session, errFamilyForbidden
	}
	return session, nil
}

// readFamilyUser 从当前事务读取公开账号资料及有界显式授权，调用者必须先核对管理员。
func readFamilyUser(ctx context.Context, tx *sql.Tx, id int64) (ManagedUser, error) {
	user := ManagedUser{LibraryIDs: []int64{}}
	err := tx.QueryRowContext(ctx, "SELECT id,username,role,disabled,auth_revision FROM users WHERE id=?", id).
		Scan(&user.ID, &user.Username, &user.Role, &user.Disabled, &user.Revision)
	if errors.Is(err, sql.ErrNoRows) {
		return user, errFamilyMissing
	}
	if err != nil {
		return user, err
	}
	rows, err := tx.QueryContext(ctx, "SELECT library_id FROM library_grants WHERE user_id=? ORDER BY library_id LIMIT ?", id, maxFamilyLibraryGrants+1)
	if err != nil {
		return user, err
	}
	for rows.Next() {
		var libraryID int64
		if err = rows.Scan(&libraryID); err != nil {
			break
		}
		user.LibraryIDs = append(user.LibraryIDs, libraryID)
	}
	iterationErr, closeErr := rows.Err(), rows.Close()
	if len(user.LibraryIDs) > maxFamilyLibraryGrants {
		return user, errFamilyLibrary
	}
	return user, errors.Join(err, iterationErr, closeErr)
}

// readFamilyUsers 在一致事务内查询有界账号，关闭列表游标后才读取各账号授权以适配单连接。
func readFamilyUsers(ctx context.Context, db *sql.DB, actor accountMutationActor) ([]ManagedUser, error) {
	tx, err := db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(ctx, tx, actor)
	if err != nil {
		return nil, err
	}
	rows, err := tx.QueryContext(ctx, "SELECT id FROM users ORDER BY id LIMIT ?", maxFamilyUsers+1)
	if err != nil {
		return nil, err
	}
	ids := []int64{}
	for rows.Next() {
		var id int64
		if err = rows.Scan(&id); err != nil {
			break
		}
		ids = append(ids, id)
	}
	iterationErr, closeErr := rows.Err(), rows.Close()
	if joined := errors.Join(err, iterationErr, closeErr); joined != nil {
		return nil, joined
	}
	if len(ids) > maxFamilyUsers {
		return nil, errFamilyLimit
	}
	users := make([]ManagedUser, 0, len(ids))
	for _, id := range ids {
		user, readErr := readFamilyUser(ctx, tx, id)
		if readErr != nil {
			return nil, readErr
		}
		users = append(users, user)
	}
	if err = validateAccountCommit(ctx, session, time.Now()); err != nil {
		return nil, err
	}
	return users, tx.Commit()
}

// validateFamilyLibraries 在同一写事务验证全部授权目标，删除或未知的库不能悄悄丢失。
func validateFamilyLibraries(ctx context.Context, tx *sql.Tx, libraryIDs []int64) error {
	if len(libraryIDs) == 0 {
		return nil
	}
	args := make([]any, len(libraryIDs))
	for index, id := range libraryIDs {
		args[index] = id
	}
	placeholders := strings.TrimSuffix(strings.Repeat("?,", len(libraryIDs)), ",")
	var count int
	if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM libraries WHERE id IN ("+placeholders+")", args...).Scan(&count); err != nil {
		return err
	}
	if count != len(libraryIDs) {
		return errFamilyLibrary
	}
	return nil
}

// replaceFamilyGrants 在账号写事务内原子替换显式库授权，不覆盖任何个人状态。
func replaceFamilyGrants(ctx context.Context, tx *sql.Tx, userID int64, libraryIDs []int64) error {
	if _, err := tx.ExecContext(ctx, "DELETE FROM library_grants WHERE user_id=?", userID); err != nil {
		return err
	}
	for _, libraryID := range libraryIDs {
		if _, err := tx.ExecContext(ctx, "INSERT INTO library_grants(user_id,library_id) VALUES(?,?)", userID, libraryID); err != nil {
			return err
		}
	}
	return nil
}

// validateFamilyUsername 在写事务中预检名称唯一性，避免向客户端透出约束诊断。
func validateFamilyUsername(ctx context.Context, tx *sql.Tx, username string, exceptID int64) error {
	var count int
	if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM users WHERE username=? AND id<>?", username, exceptID).Scan(&count); err != nil {
		return err
	}
	if count != 0 {
		return errFamilyUsername
	}
	return nil
}

// insertFamilyUser 在短事务内验证管理员和目标库，再创建账号与空或显式授权。
func insertFamilyUser(ctx context.Context, db *sql.DB, actor accountMutationActor, input familyCreateInput, passwordHash string) (ManagedUser, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return ManagedUser{}, err
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(ctx, tx, actor)
	if err != nil {
		return ManagedUser{}, err
	}
	var count int
	if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM users").Scan(&count); err != nil {
		return ManagedUser{}, err
	}
	if count >= maxFamilyUsers {
		return ManagedUser{}, errFamilyLimit
	}
	if err = validateFamilyUsername(ctx, tx, input.Username, 0); err != nil {
		return ManagedUser{}, err
	}
	if err = validateFamilyLibraries(ctx, tx, input.LibraryIDs); err != nil {
		return ManagedUser{}, err
	}
	result, err := tx.ExecContext(ctx, "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)", input.Username, passwordHash, input.Role)
	if err != nil {
		return ManagedUser{}, err
	}
	id, err := result.LastInsertId()
	if err != nil {
		return ManagedUser{}, err
	}
	if err = replaceFamilyGrants(ctx, tx, id, input.LibraryIDs); err != nil {
		return ManagedUser{}, err
	}
	user, err := readFamilyUser(ctx, tx, id)
	if err != nil {
		return ManagedUser{}, err
	}
	if err = validateAccountCommit(ctx, session, time.Now()); err != nil {
		return ManagedUser{}, err
	}
	return user, tx.Commit()
}

// replaceFamilyUser 原子检查修订、管理员存活和全部授权，成功后令目标旧会话全部失效。
func replaceFamilyUser(ctx context.Context, db *sql.DB, actor accountMutationActor, id int64, input familyUpdateInput) (ManagedUser, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return ManagedUser{}, err
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(ctx, tx, actor)
	if err != nil {
		return ManagedUser{}, err
	}
	actual, err := readFamilyUser(ctx, tx, id)
	if err != nil {
		return ManagedUser{}, err
	}
	if actual.Revision != input.Revision || actual.Revision == math.MaxInt64 {
		return ManagedUser{}, errFamilyConflict
	}
	if id == 1 && (input.Role != "admin" || input.Disabled) {
		return ManagedUser{}, errFamilyProtected
	}
	if actual.Role == "admin" && !actual.Disabled && (input.Role != "admin" || input.Disabled) {
		var count int
		if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM users WHERE role='admin' AND disabled=0").Scan(&count); err != nil {
			return ManagedUser{}, err
		}
		if count <= 1 {
			return ManagedUser{}, errFamilyProtected
		}
	}
	if err = validateFamilyUsername(ctx, tx, input.Username, id); err != nil {
		return ManagedUser{}, err
	}
	if err = validateFamilyLibraries(ctx, tx, input.LibraryIDs); err != nil {
		return ManagedUser{}, err
	}
	result, err := tx.ExecContext(ctx, "UPDATE users SET username=?,role=?,disabled=?,auth_revision=auth_revision+1 WHERE id=? AND auth_revision=?", input.Username, input.Role, input.Disabled, id, input.Revision)
	if err != nil {
		return ManagedUser{}, err
	}
	count, err := result.RowsAffected()
	if err != nil || count != 1 {
		return ManagedUser{}, errFamilyConflict
	}
	if err = replaceFamilyGrants(ctx, tx, id, input.LibraryIDs); err != nil {
		return ManagedUser{}, err
	}
	if _, err = tx.ExecContext(ctx, "DELETE FROM sessions WHERE user_id=?", id); err != nil {
		return ManagedUser{}, err
	}
	user, err := readFamilyUser(ctx, tx, id)
	if err != nil {
		return ManagedUser{}, err
	}
	if err = validateAccountCommit(ctx, session, time.Now()); err != nil {
		return ManagedUser{}, err
	}
	return user, tx.Commit()
}

// changeFamilyPassword 仅在目标修订仍匹配时更换口令并撤销该账号的全部会话。
func changeFamilyPassword(ctx context.Context, db *sql.DB, actor accountMutationActor, id int64, revision int64, passwordHash string) (ManagedUser, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return ManagedUser{}, err
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(ctx, tx, actor)
	if err != nil {
		return ManagedUser{}, err
	}
	actual, err := readFamilyUser(ctx, tx, id)
	if err != nil {
		return ManagedUser{}, err
	}
	if actual.Revision != revision || revision == math.MaxInt64 {
		return ManagedUser{}, errFamilyConflict
	}
	result, err := tx.ExecContext(ctx, "UPDATE users SET password_hash=?,auth_revision=auth_revision+1 WHERE id=? AND auth_revision=?", passwordHash, id, revision)
	if err != nil {
		return ManagedUser{}, err
	}
	count, err := result.RowsAffected()
	if err != nil || count != 1 {
		return ManagedUser{}, errFamilyConflict
	}
	if _, err = tx.ExecContext(ctx, "DELETE FROM sessions WHERE user_id=?", id); err != nil {
		return ManagedUser{}, err
	}
	user, err := readFamilyUser(ctx, tx, id)
	if err != nil {
		return ManagedUser{}, err
	}
	if err = validateAccountCommit(ctx, session, time.Now()); err != nil {
		return ManagedUser{}, err
	}
	return user, tx.Commit()
}
