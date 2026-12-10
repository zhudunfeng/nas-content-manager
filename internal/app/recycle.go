package app

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"time"
)

const (
	recycleTick      = time.Hour // 后台到期检查间隔。
	recycleBatchSize = 100       // 清理时每页最多加载的持久化记录数。
)

// recycleEntry 保存回收凭据，并仅向客户端公开可展示信息。
type recycleEntry struct {
	ID             int64         `json:"id"`              // 回收站记录编号。
	Title          string        `json:"title"`           // 删除时的媒体名称。
	LibraryName    string        `json:"libraryName"`     // 删除时的媒体库名称。
	RelativePath   string        `json:"relativePath"`    // 原媒体库内路径。
	Size           int64         `json:"size"`            // 索引中记录的媒体字节数。
	DeletedAt      string        `json:"deletedAt"`       // 进入回收站的 UTC 时间。
	ExpiresAt      string        `json:"expiresAt"`       // 到期清理的 UTC 时间。
	State          string        `json:"state"`           // 当前持久化操作状态。
	Error          string        `json:"error,omitempty"` // 上一次失败的用户可读原因。
	itemID         int64         // 保留个人状态的原内容编号。
	libraryID      int64         // 仅用于恢复确认仍然纳管。
	libraryPath    string        // 服务端核验用原媒体库根。
	token          string        // 服务器生成的独立实体文件名。
	parentIdentity string        // 原父目录文件系统身份。
	binIdentity    string        // 回收目录文件系统身份。
	identity       string        // 源文件或漫画目录的文件系统身份。
	directory      bool          // 媒体实体是否为目录漫画。
	expiresMS      int64         // 可排序且精确的到期时间戳。
	manifest       []recyclePage // 入站时的文件身份清单，不允许清理后新增或被替换的文件。
}

// recycleColumns 用于回收站列表、单条和后台批量对账的统一投影。
const recycleColumns = "id,item_id,library_id,library_name,title,library_path,relative_path,token,parent_identity,bin_identity,payload_identity,size,is_dir,deleted_ms,expires_ms,state,last_error,manifest"

// activeRecycleItem 从现有媒体视图中隐藏回收中的索引，直到原文件恢复。
func activeRecycleItem(alias string) string {
	return "NOT EXISTS(SELECT 1 FROM recycle_entries r_bin WHERE r_bin.item_id=" + alias + ".id)"
}

// scanRecycleEntry 转换数据库字段，保留处理过程中需要的未公开路径与身份。
func scanRecycleEntry(row rowScanner) (recycleEntry, error) {
	var entry recycleEntry
	var deleted int64
	var manifest string
	err := row.Scan(&entry.ID, &entry.itemID, &entry.libraryID, &entry.LibraryName, &entry.Title, &entry.libraryPath,
		&entry.RelativePath, &entry.token, &entry.parentIdentity, &entry.binIdentity, &entry.identity, &entry.Size, &entry.directory,
		&deleted, &entry.expiresMS, &entry.State, &entry.Error, &manifest)
	if err == nil && json.Unmarshal([]byte(manifest), &entry.manifest) != nil {
		err = errRecycleUnsafe
	}
	entry.DeletedAt = time.UnixMilli(deleted).UTC().Format(time.RFC3339Nano)
	entry.ExpiresAt = time.UnixMilli(entry.expiresMS).UTC().Format(time.RFC3339Nano)
	return entry, err
}

// recycleUpdate 保存下一步前必须可恢复的操作状态。
func (a *App) recycleUpdate(ctx context.Context, id int64, state string, message string) error {
	_, err := a.db.ExecContext(ctx, "UPDATE recycle_entries SET state=?,last_error=? WHERE id=?", state, message, id)
	return err
}

// recycleFailure 留下用户可读状态，同时只在内部日志记录原始错误。
func (a *App) recycleFailure(ctx context.Context, entry recycleEntry, err error) {
	message := "回收文件暂不可操作，请检查原挂载与目录权限后重试"
	if errors.Is(err, errRecycleUnsafe) || errors.Is(err, errRecycleManaged) {
		message = err.Error()
	}
	if entry.Error != message {
		a.logger.Warn("系统回收站操作待处理", "entryId", entry.ID, "state", entry.State, "error", err)
		_ = a.recycleUpdate(ctx, entry.ID, entry.State, message)
	}
}

// finishRecycleRemove 在文件永久消失后删除索引和个人状态，或恢复原索引的可见性。
func (a *App) finishRecycleRemove(ctx context.Context, entry recycleEntry, purge bool) error {
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if !purge {
		// 恢复原文件与撤销发布处置标记一起提交，旧后台快照不能覆盖本次恢复。
		if err = a.updateRecyclePublication(ctx, tx, entry, false); err != nil {
			return err
		}
	}
	if purge {
		_, err = tx.ExecContext(ctx, "DELETE FROM items WHERE id=?", entry.itemID)
	} else {
		_, err = tx.ExecContext(ctx, "UPDATE items SET missing=0,scan_token=? WHERE id=?", now(), entry.itemID)
	}
	if err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "DELETE FROM recycle_entries WHERE id=?", entry.ID); err != nil {
		return err
	}
	return tx.Commit()
}

// recycleMove 先登记意图，再将已确认的实体从原父目录移动到同卷回收目录。
func (a *App) recycleMove(ctx context.Context, actor int64, id int64) error {
	settings, err := a.readRecycleSettings(ctx)
	if err != nil {
		return err
	}
	var entry recycleEntry
	var version int64
	err = a.db.QueryRowContext(ctx, `SELECT i.id,l.id,l.name,i.title,l.path,i.relative_path,i.size,i.is_dir,i.mod_time
		FROM items i JOIN libraries l ON l.id=i.library_id WHERE i.id=? AND i.missing=0 AND `+activeRecycleItem("i"), id).
		Scan(&entry.itemID, &entry.libraryID, &entry.LibraryName, &entry.Title, &entry.libraryPath, &entry.RelativePath, &entry.Size, &entry.directory, &version)
	if err != nil {
		return err
	}
	source, mounts, err := a.recycleLocation(ctx, entry)
	if err != nil {
		return err
	}
	if err = a.checkRecycleOverlap(ctx, entry, source, mounts); err != nil {
		return err
	}
	parent, parentFile, parentID, err := openRecycleParent(source)
	if err != nil {
		return errRecycleChanged
	}
	defer parent.Close()
	defer parentFile.Close()
	name := filepath.Base(source)
	payload, info, payloadID, err := openRecycleObject(parent, name, entry.directory)
	if err != nil {
		if errors.Is(err, errRecycleUnsafe) {
			return err
		}
		return errRecycleChanged
	}
	payload.Close()
	if entry.directory {
		pages, size, newest, checkErr := recycleComicManifest(parent, name)
		if checkErr != nil || len(pages) == 0 {
			return errRecycleUnsafe
		}
		entry.manifest = pages
		if size != entry.Size || newest != version {
			return errRecycleChanged
		}
	} else if info.Size() != entry.Size || info.ModTime().UnixNano() != version {
		return errRecycleChanged
	} else {
		entry.manifest = []recyclePage{{Identity: payloadID, Size: info.Size(), ModTime: info.ModTime().UnixNano()}}
	}
	bin, binFile, err := recycleBinRoot(parent, mounts, true)
	if err != nil {
		if errors.Is(err, errRecycleUnsafe) {
			return err
		}
		a.logger.Warn("无法创建或打开媒体回收目录", "itemId", id, "error", err)
		return errRecycleStorage
	}
	defer bin.Close()
	defer binFile.Close()
	entry.binIdentity, err = recycleIdentity(binFile, false)
	if err != nil {
		return err
	}
	var key [16]byte
	rand.Read(key[:])
	entry.token = hex.EncodeToString(key[:])
	start := time.Now().UTC()
	entry.expiresMS = start.AddDate(0, 0, settings.RetentionDays).UnixMilli()
	manifest, err := json.Marshal(entry.manifest)
	if err != nil {
		return err
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if err = a.updateRecyclePublication(ctx, tx, entry, true); err != nil {
		return err
	}
	result, err := tx.ExecContext(ctx, `INSERT INTO recycle_entries
		(item_id,library_id,library_name,title,library_path,relative_path,token,parent_identity,bin_identity,payload_identity,size,is_dir,deleted_ms,expires_ms,state,manifest)
		VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'moving',?)`, id, entry.libraryID, entry.LibraryName, entry.Title, entry.libraryPath,
		entry.RelativePath, entry.token, parentID, entry.binIdentity, payloadID, entry.Size, entry.directory, start.UnixMilli(), entry.expiresMS, string(manifest))
	if err != nil {
		return err
	}
	entry.ID, err = result.LastInsertId()
	if err != nil {
		return errRecyclePending
	}
	if err = tx.Commit(); err != nil {
		return err
	}
	entry.State, entry.parentIdentity, entry.identity = "moving", parentID, payloadID
	// 请求断开后仍须写入文件系统操作结果，避免正常完成的删除被误判为失败。
	opCtx := context.WithoutCancel(ctx)
	if err = recycleRename(parentFile, name, binFile, entry.token); err != nil {
		a.logger.Warn("媒体移入系统回收站失败", "itemId", id, "error", err)
		if a.reconcileRecycle(opCtx, entry) != nil {
			return errRecyclePending
		}
		return errRecycleStorage
	}
	if err = a.reconcileRecycle(opCtx, entry); err != nil {
		return errRecyclePending
	}
	a.logger.Info("媒体已移入系统回收站", "itemId", id, "entryId", entry.ID, "userId", actor, "expiresAt", entry.expiresMS)
	return nil
}

// openRecycleParent 打开原父目录两种句柄并核对路径未被替换。
func openRecycleParent(source string) (*os.Root, *os.File, string, error) {
	path := filepath.Dir(source)
	root, err := os.OpenRoot(path)
	if err != nil {
		return nil, nil, "", err
	}
	file, info, identity, err := openRecycleObject(root, ".", true)
	current, statErr := os.Lstat(path)
	canonical, pathErr := filepath.EvalSymlinks(path)
	if err != nil || statErr != nil || pathErr != nil || downloadPathKey(path) != downloadPathKey(canonical) ||
		isSnapshotReparsePoint(current) || !os.SameFile(info, current) {
		root.Close()
		if file != nil {
			file.Close()
		}
		return nil, nil, "", errRecycleUnsafe
	}
	return root, file, identity, nil
}

// recycleMatches 判断指定根内对象是否为原身份，区分不存在和已被替换。
func recycleMatches(root *os.Root, name string, entry recycleEntry) (bool, bool, error) {
	if _, err := root.Lstat(name); errors.Is(err, os.ErrNotExist) {
		return false, false, nil
	} else if err != nil {
		return false, false, err
	}
	file, _, id, err := openRecycleObject(root, name, entry.directory)
	if errors.Is(err, errRecycleUnsafe) {
		return false, true, nil
	}
	if err != nil {
		return false, true, err
	}
	file.Close()
	return id == entry.identity, true, nil
}

// reconcileRecycle 根据持久化身份核对中断的移动或恢复；不重复执行来历不明的移动。
func (a *App) reconcileRecycle(ctx context.Context, entry recycleEntry) error {
	source, mounts, err := a.recycleLocation(ctx, entry)
	if err != nil {
		return err
	}
	parent, original, parentID, err := openRecycleParent(source)
	if err != nil {
		return err
	}
	defer parent.Close()
	defer original.Close()
	if entry.parentIdentity != parentID || !validRecycleToken(entry.token) {
		return errRecycleUnsafe
	}
	bin, binFile, err := openStoredRecycleBin(parent, mounts, entry)
	if err != nil {
		return err
	}
	defer bin.Close()
	defer binFile.Close()
	inBin, binExists, err := recycleMatches(bin, entry.token, entry)
	if err != nil {
		return err
	}
	// 移入后允许有新文件出现在原路径，已回收的身份仍以回收目录为准。
	if entry.State == "moving" && inBin {
		if _, err = validateRecyclePayload(bin, entry, false); err != nil {
			return err
		}
		if err = errors.Join(recycleSyncDirectory(original), recycleSyncDirectory(binFile)); err != nil {
			return err
		}
		return a.recycleUpdate(ctx, entry.ID, "ready", "")
	}
	inSource, _, err := recycleMatches(parent, filepath.Base(source), entry)
	if err != nil {
		return err
	}
	if !binExists && inSource {
		// 对账也核对完整页清单，避免中断期间内容变化后直接恢复索引可见性。
		originalEntry := entry
		originalEntry.token = filepath.Base(source)
		if _, err = validateRecyclePayload(parent, originalEntry, false); err != nil {
			return err
		}
		if err = errors.Join(recycleSyncDirectory(original), recycleSyncDirectory(binFile)); err != nil {
			return err
		}
		return a.finishRecycleRemove(ctx, entry, false)
	}
	if entry.State == "restoring" && inBin && !inSource {
		if _, err = validateRecyclePayload(bin, entry, false); err != nil {
			return err
		}
		return a.recycleUpdate(ctx, entry.ID, "ready", "")
	}
	return errRecyclePending
}

// validRecycleToken 只接受随机服务端文件名，避免记录异常时访问任意路径。
func validRecycleToken(token string) bool {
	if len(token) != 32 {
		return false
	}
	_, err := hex.DecodeString(token)
	return err == nil
}
