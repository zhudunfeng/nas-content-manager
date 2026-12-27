package servicelog

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"runtime"
	"time"
)

// pruneName 是同目录中唯一留给日志清理的临时文件名，供进程中断后安全重试。
const pruneName = ".service-log-prune.tmp"

// PruneBefore 清理本机NAS日志中早于截止时刻的有效条目，按日志标识合并内存与文件的移除计数。
// 返回错误时仍可能清理了部分位置，未能替换的文件保留原记录。
func (store *Store) PruneBefore(cutoff time.Time) (int64, error) {
	store.mu.Lock()
	defer store.mu.Unlock()
	if store.source != "nas" || store.closing || store.closed || cutoff.IsZero() {
		return 0, errors.New("NAS日志清理当前不可用")
	}
	removed := make(map[string]struct{})
	store.pruneMemory(cutoff, removed)
	if store.file == nil || store.root == nil {
		return int64(len(removed)), errors.New("仅完成内存日志清理，持久日志当前不可用")
	}
	if info, err := store.root.Lstat(pruneName); err == nil {
		if !info.Mode().IsRegular() || journalReparsePoint(info) || info.Size() > journalLimit {
			return int64(len(removed)), errors.New("上次清理的临时日志文件状态异常")
		}
		if err = store.root.Remove(pruneName); err != nil {
			return int64(len(removed)), fmt.Errorf("上次清理的临时日志文件无法移除：%w", err)
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return int64(len(removed)), fmt.Errorf("临时日志文件无法核对：%w", err)
	}
	var result error
	for _, name := range []string{rotatedName, journalName} {
		if err := store.pruneJournal(name, cutoff, removed); err != nil {
			result = errors.Join(result, fmt.Errorf("固定日志文件 %s 清理未完成：%w", name, err))
		}
	}
	return int64(len(removed)), result
}

// pruneMemory 按原追加顺序压缩环形窗口，避免下次追加覆盖较新的记录。
func (store *Store) pruneMemory(cutoff time.Time, removed map[string]struct{}) {
	kept := make([]Entry, 0, retainedLimit)
	for index := range store.entries {
		entry := store.entries[(store.next+index)%len(store.entries)]
		when, err := time.Parse(time.RFC3339Nano, entry.Time)
		if err == nil && when.Before(cutoff) {
			removed[entry.ID] = struct{}{}
			continue
		}
		kept = append(kept, entry)
	}
	store.entries = kept
	store.full = len(kept) == retainedLimit
	store.next = 0
}

// pruneJournal 有界读取固定文件，只移除可验证时间与来源的过期日志行。
func (store *Store) pruneJournal(name string, cutoff time.Time, removed map[string]struct{}) error {
	file, err := store.checkedFile(name, os.O_RDONLY)
	if name == rotatedName && errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	before, statErr := file.Stat()
	data, readErr := io.ReadAll(io.LimitReader(file, journalLimit+1))
	after, afterErr := file.Stat()
	if err = errors.Join(statErr, readErr, afterErr, file.Close()); err != nil {
		return err
	}
	if len(data) > journalLimit || int64(len(data)) != before.Size() || !samePruneFile(before, after) {
		return errors.New("原日志文件大小或身份变化")
	}
	if name == journalName && len(data) != 0 && data[len(data)-1] != '\n' {
		return errors.New("当前日志文件存在未完成行")
	}
	// 原地压缩已处理的字节，保留其余行原文和行尾，包括时间无法核对的行。
	kept := data[:0]
	var expired []string
	for remaining := data; len(remaining) > 0; {
		line, rest, hasNewline := bytes.Cut(remaining, []byte{'\n'})
		remaining = rest
		if entry, ok := decodeJournalEntry(bytes.TrimSuffix(line, []byte{'\r'}), store.source); ok {
			if when, timeErr := time.Parse(time.RFC3339Nano, entry.Time); timeErr == nil && when.Before(cutoff) {
				expired = append(expired, entry.ID)
				continue
			}
		}
		kept = append(kept, line...)
		if hasNewline {
			kept = append(kept, '\n')
		}
	}
	if len(expired) == 0 {
		return nil
	}
	replaced, err := store.replacePrunedJournal(name, before, kept)
	if replaced {
		for _, id := range expired {
			removed[id] = struct{}{}
		}
	}
	return err
}

// samePruneFile 比较普通文件的身份及读到的版本，拒绝清理期间变更的路径。
func samePruneFile(expected os.FileInfo, actual os.FileInfo) bool {
	return actual.Mode().IsRegular() && !journalReparsePoint(actual) && os.SameFile(expected, actual) &&
		expected.Size() == actual.Size() && expected.ModTime().Equal(actual.ModTime())
}

// replacePrunedJournal 同步同目录私有临时文件后替换，重新绑定当前日志的追加句柄。
func (store *Store) replacePrunedJournal(name string, original os.FileInfo, data []byte) (bool, error) {
	root := store.root
	file, err := root.OpenFile(pruneName, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return false, err
	}
	defer root.Remove(pruneName)
	written, writeErr := file.Write(data)
	if writeErr == nil && written != len(data) {
		writeErr = io.ErrShortWrite
	}
	if writeErr == nil {
		writeErr = file.Sync()
	}
	replacement, statErr := file.Stat()
	if err = errors.Join(writeErr, statErr, file.Close()); err != nil {
		return false, err
	}
	// Windows 最后写入时间可能在关闭句柄时更新，临时文件用身份和确切内容长度核对。
	if found, checkErr := root.Lstat(pruneName); checkErr != nil || !found.Mode().IsRegular() ||
		journalReparsePoint(found) || !os.SameFile(replacement, found) || found.Size() != int64(len(data)) {
		return false, errors.New("临时日志文件身份变化")
	}
	if found, checkErr := root.Lstat(name); checkErr != nil || !samePruneFile(original, found) {
		return false, errors.New("原日志文件身份变化")
	}
	if name == journalName {
		// Windows 的活动追加句柄可能阻止替换，释放后必须重新绑定核对过的文件。
		if opened, openErr := store.file.Stat(); openErr != nil || !samePruneFile(original, opened) {
			return false, errors.New("当前日志追加句柄身份变化")
		}
		err = store.file.Close()
		store.file = nil
	}
	if err == nil {
		err = root.Rename(pruneName, name)
	}
	replaced := err == nil
	var syncErr error
	if replaced && runtime.GOOS != "windows" {
		directory, openErr := root.Open(".")
		if openErr == nil {
			syncErr = errors.Join(directory.Sync(), directory.Close())
		} else {
			syncErr = openErr
		}
	}
	if name == journalName {
		if replaced {
			original = replacement
		}
		if reopenErr := store.reopenPrunedJournal(original); reopenErr != nil {
			store.message = "当前日志追加未恢复，后续仅保留当前进程内存窗口"
			return replaced, errors.Join(err, syncErr, reopenErr)
		}
	}
	return replaced, errors.Join(err, syncErr)
}

// reopenPrunedJournal 只重新打开已核验的当前文件，不创建替代日志或触发轮转。
func (store *Store) reopenPrunedJournal(expected os.FileInfo) error {
	file, err := store.checkedFile(journalName, os.O_APPEND|os.O_RDWR)
	if err != nil {
		return err
	}
	info, err := file.Stat()
	if err != nil || !os.SameFile(expected, info) || expected.Size() != info.Size() {
		return errors.Join(errors.New("清理后当前日志身份变化"), file.Close())
	}
	store.file = file
	store.size = info.Size()
	return nil
}
