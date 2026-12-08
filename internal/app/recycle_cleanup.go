package app

import (
	"context"
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"time"
)

// recycleRestore 将实体移回原路径，遇到同名文件或原索引未纳管时保留回收结果。
func (a *App) recycleRestore(ctx context.Context, actor int64, id int64) error {
	entry, err := scanRecycleEntry(a.db.QueryRowContext(ctx, "SELECT "+recycleColumns+" FROM recycle_entries WHERE id=?", id))
	if err != nil {
		return err
	}
	if entry.State == "moving" || entry.State == "restoring" {
		return errRecyclePending
	}
	if entry.State == "purging" || entry.expiresMS <= time.Now().UnixMilli() {
		return errRecycleExpired
	}
	var library string
	err = a.db.QueryRowContext(ctx, "SELECT l.path FROM items i JOIN libraries l ON l.id=i.library_id WHERE i.id=? AND l.id=? AND i.relative_path=?",
		entry.itemID, entry.libraryID, entry.RelativePath).Scan(&library)
	if errors.Is(err, sql.ErrNoRows) || err == nil && library != entry.libraryPath {
		return errRecycleUnregistered
	}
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
	parent, original, parentID, err := openRecycleParent(source)
	if err != nil {
		return errRecycleChanged
	}
	defer parent.Close()
	defer original.Close()
	if parentID != entry.parentIdentity {
		return errRecycleUnsafe
	}
	bin, binFile, err := openStoredRecycleBin(parent, mounts, entry)
	if err != nil {
		return errRecycleChanged
	}
	defer bin.Close()
	defer binFile.Close()
	inBin, _, err := recycleMatches(bin, entry.token, entry)
	if err != nil || !inBin {
		return errRecycleChanged
	}
	if _, err = validateRecyclePayload(bin, entry, false); err != nil {
		return err
	}
	name := filepath.Base(source)
	if _, err = parent.Lstat(name); !errors.Is(err, os.ErrNotExist) {
		return errRecycleConflict
	}
	if err = a.recycleUpdate(ctx, entry.ID, "restoring", ""); err != nil {
		return err
	}
	entry.State = "restoring"
	opCtx := context.WithoutCancel(ctx)
	if err = recycleRename(binFile, entry.token, original, name); err != nil {
		a.logger.Warn("媒体恢复到原目录失败", "entryId", id, "error", err)
		if a.reconcileRecycle(opCtx, entry) != nil {
			return errRecyclePending
		}
		if errors.Is(err, os.ErrExist) {
			return errRecycleConflict
		}
		return errRecycleStorage
	}
	if err = a.reconcileRecycle(opCtx, entry); err != nil {
		return errRecyclePending
	}
	a.logger.Info("媒体已从系统回收站恢复", "itemId", entry.itemID, "entryId", id, "userId", actor)
	return nil
}

// recyclePurge 永久清除已隔离且身份一致的实体，不触碰原路径或递归删除未登记目录。
func (a *App) recyclePurge(ctx context.Context, entry recycleEntry) error {
	source, mounts, err := a.recycleLocation(ctx, entry)
	if err != nil {
		return err
	}
	parent, original, id, err := openRecycleParent(source)
	if err != nil {
		return err
	}
	defer parent.Close()
	defer original.Close()
	if id != entry.parentIdentity {
		return errRecycleUnsafe
	}
	bin, binFile, err := openStoredRecycleBin(parent, mounts, entry)
	if err != nil {
		return err
	}
	defer bin.Close()
	defer binFile.Close()
	matches, exists, err := recycleMatches(bin, entry.token, entry)
	if err != nil {
		return err
	}
	if exists && !matches || !exists && entry.State != "purging" {
		return errRecycleUnsafe
	}
	var pages []recyclePage
	var comic *os.Root
	if matches {
		pages, err = validateRecyclePayload(bin, entry, entry.State == "purging")
		if err != nil {
			return err
		}
	}
	if matches && entry.directory {
		comic, err = bin.OpenRoot(entry.token)
		if err != nil {
			return err
		}
		defer comic.Close()
		comicDir, _, comicID, checkErr := openRecycleObject(comic, ".", true)
		if checkErr != nil {
			return checkErr
		}
		comicDir.Close()
		if comicID != entry.identity {
			return errRecycleUnsafe
		}
	}
	if err = a.recycleUpdate(ctx, entry.ID, "purging", ""); err != nil {
		return err
	}
	// 校验目录只含直属图片后逐个删除，避免递归进入新出现的挂载、链接或子目录。
	for _, expected := range pages {
		if !entry.directory {
			break
		}
		if ctx.Err() != nil {
			return ctx.Err()
		}
		page, info, identity, openErr := openRecycleObject(comic, expected.Name, false)
		if openErr != nil {
			return openErr
		}
		page.Close()
		if !recyclePageMatches(expected, identity, info) {
			return errRecycleChanged
		}
		if err = comic.Remove(expected.Name); err != nil {
			return err
		}
	}
	if comic != nil {
		comic.Close()
	}
	if matches {
		stillMatches, _, checkErr := recycleMatches(bin, entry.token, entry)
		if checkErr != nil || !stillMatches {
			return errRecycleUnsafe
		}
		if err = bin.Remove(entry.token); err != nil {
			return err
		}
	}
	if err = recycleSyncDirectory(binFile); err != nil {
		return err
	}
	if err = a.finishRecycleRemove(context.WithoutCancel(ctx), entry, true); err != nil {
		return err
	}
	a.logger.Info("系统回收站文件已永久删除", "entryId", entry.ID, "itemId", entry.itemID)
	return nil
}

// recycleBatch 在关闭 SQLite 游标后进行文件操作，避免单连接数据库嵌套占用。
func (a *App) recycleBatch(ctx context.Context, after int64, before int64, cutoff int64, all bool) ([]recycleEntry, error) {
	rows, err := a.db.QueryContext(ctx, "SELECT "+recycleColumns+` FROM recycle_entries
		WHERE id>? AND id<=? AND (? OR state<>'ready' OR expires_ms<=?) ORDER BY id LIMIT ?`, after, before, all, cutoff, recycleBatchSize)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var entries []recycleEntry
	for rows.Next() {
		entry, scanErr := scanRecycleEntry(rows)
		if scanErr != nil {
			return nil, scanErr
		}
		entries = append(entries, entry)
	}
	return entries, rows.Err()
}

// recycleSweep 清理快照范围内的记录；未能处理的条目保留，可再次重试。
func (a *App) recycleSweep(ctx context.Context, all bool) (int, int, error) {
	var before int64
	if err := a.db.QueryRowContext(ctx, "SELECT coalesce(max(id),0) FROM recycle_entries").Scan(&before); err != nil {
		return 0, 0, err
	}
	var after int64
	removed, failed := 0, 0
	cutoff := time.Now().UnixMilli()
	for after < before {
		entries, err := a.recycleBatch(ctx, after, before, cutoff, all)
		if err != nil || len(entries) == 0 {
			return removed, failed, err
		}
		for _, entry := range entries {
			after = entry.ID
			if err := ctx.Err(); err != nil {
				return removed, failed, err
			}
			a.recycleMu.Lock()
			purged, entryErr := a.sweepRecycleEntry(ctx, entry.ID, cutoff, all)
			a.recycleMu.Unlock()
			if entryErr != nil {
				failed++
			} else if purged {
				removed++
			}
		}
	}
	return removed, failed, nil
}

// sweepRecycleEntry 在锁内重读事实，避免清空使用已被恢复或并发更新的旧凭据。
func (a *App) sweepRecycleEntry(ctx context.Context, id int64, cutoff int64, all bool) (bool, error) {
	entry, err := scanRecycleEntry(a.db.QueryRowContext(ctx, "SELECT "+recycleColumns+" FROM recycle_entries WHERE id=?", id))
	if errors.Is(err, sql.ErrNoRows) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if entry.State == "moving" || entry.State == "restoring" {
		if err = a.reconcileRecycle(ctx, entry); err != nil {
			a.recycleFailure(ctx, entry, err)
			return false, err
		}
		entry, err = scanRecycleEntry(a.db.QueryRowContext(ctx, "SELECT "+recycleColumns+" FROM recycle_entries WHERE id=?", id))
		if errors.Is(err, sql.ErrNoRows) {
			return false, nil
		}
		if err != nil {
			return false, err
		}
	}
	if entry.State != "purging" && !all && entry.expiresMS > cutoff {
		return false, nil
	}
	if err = a.recyclePurge(ctx, entry); err != nil {
		// 持久化清除意图后即使中途失败，也不能再次允许恢复部分删除的目录。
		if current, readErr := scanRecycleEntry(a.db.QueryRowContext(ctx, "SELECT "+recycleColumns+" FROM recycle_entries WHERE id=?", id)); readErr == nil {
			a.recycleFailure(ctx, current, err)
		}
	}
	return err == nil, err
}

// startRecycleCleanup 随服务启动核对中断操作，此后每小时处理到期记录。
func (a *App) startRecycleCleanup() {
	a.wg.Add(1)
	go func() {
		defer a.wg.Done()
		ticker := time.NewTicker(recycleTick)
		defer ticker.Stop()
		for {
			removed, _, err := a.recycleSweep(a.ctx, false)
			if err != nil && a.ctx.Err() == nil {
				a.logger.Warn("系统回收站定期清理未完成", "error", err)
			}
			if removed > 0 {
				a.logger.Info("系统回收站到期清理完成", "removed", removed)
			}
			select {
			case <-a.ctx.Done():
				return
			case <-ticker.C:
			}
		}
	}()
}
