package servicelog

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

const (
	journalName = "service.jsonl"   // 本服务固定的当前安全日志文件名。
	rotatedName = "service.jsonl.1" // 唯一允许访问的上一轮安全日志文件名。
)

// Store 只持有一个服务的固定有界安全日志，不接收用户指定文件。
type Store struct {
	mu       sync.Mutex     // 串行保护环形记录与固定文件，绝不跨网络使用。
	source   string         // 当前受控服务身份。
	entries  []Entry        // 最多2000条的环形槽位。
	next     int            // 环形下一次覆盖的位置。
	full     bool           // 环形槽位是否已经完整填充。
	root     *os.Root       // 已核验并固定的专用日志目录句柄。
	file     *os.File       // 当前普通追加文件，不是原stdout日志目的地。
	size     int64          // 当前安全日志文件的字节数。
	message  string         // 不包含原始错误和路径的安全来源提示。
	closing  bool           // 已关闭请求计数入口，等待外层HTTP完成日志写入。
	closed   bool           // 已完成关闭，后续只保留原logger输出。
	requests sync.WaitGroup // 覆盖外层HTTP中间件直到完成日志写入的生命周期。
}

// New 在已存在的数据根下打开固定日志目录；失败降级内存，原日志输出始终保留。
func New(source string, directory string, logger *slog.Logger) (*Store, *slog.Logger) {
	if logger == nil {
		logger = slog.Default()
	}
	store := &Store{source: source, entries: make([]Entry, 0, retainedLimit)}
	if !validSource(source) {
		store.source = "nas"
		store.message = "日志来源配置无效，仅保留当前进程内存窗口"
	} else if err := store.open(directory); err != nil {
		store.disableJournal("安全日志文件不可用，仅保留当前进程最多2000条记录；重启后内存记录不保留")
	}
	return store, slog.New(&teeHandler{base: logger.Handler(), store: store})
}

// open 只创建已存在且无链接数据根下的service-logs，不创建数据根本身。
func (store *Store) open(directory string) error {
	if !filepath.IsAbs(directory) || filepath.Base(filepath.Clean(directory)) != "service-logs" {
		return fmt.Errorf("安全日志目录配置无效")
	}
	parentPath := filepath.Dir(filepath.Clean(directory))
	parentInfo, err := os.Lstat(parentPath)
	if err != nil || !parentInfo.IsDir() || journalReparsePoint(parentInfo) {
		return fmt.Errorf("安全日志数据根无效")
	}
	canonical, err := filepath.EvalSymlinks(parentPath)
	if err != nil || !samePath(canonical, parentPath) {
		return fmt.Errorf("安全日志数据根不能包含链接")
	}
	parent, err := os.OpenRoot(parentPath)
	if err != nil {
		return err
	}
	defer parent.Close()
	openedParent, err := parent.Stat(".")
	if err != nil || !os.SameFile(parentInfo, openedParent) {
		return fmt.Errorf("安全日志数据根身份已变化")
	}
	if err = parent.Mkdir("service-logs", 0700); err != nil && !errors.Is(err, os.ErrExist) {
		return err
	}
	info, err := parent.Lstat("service-logs")
	if err != nil || !info.IsDir() || journalReparsePoint(info) {
		return fmt.Errorf("安全日志目录不能是链接")
	}
	root, err := parent.OpenRoot("service-logs")
	if err != nil {
		return err
	}
	store.root = root
	opened, err := root.Stat(".")
	if err != nil || !os.SameFile(info, opened) {
		return fmt.Errorf("安全日志目录身份已变化")
	}
	// 固定目录句柄已建立，权限收紧不影响调用方原stdout或桌面轮转文件。
	directoryFile, err := root.Open(".")
	if err != nil {
		return err
	}
	err = directoryFile.Chmod(0700)
	closeErr := directoryFile.Close()
	if err != nil || closeErr != nil {
		return fmt.Errorf("安全日志目录权限不可用")
	}
	for _, name := range []string{rotatedName, journalName} {
		if err = store.restore(name); err != nil {
			return err
		}
	}
	return store.openCurrent()
}

// samePath 判断平台规范路径是否一致，不把链接别名视作同一目录配置。
func samePath(left string, right string) bool {
	if runtime.GOOS == "windows" {
		return strings.EqualFold(filepath.Clean(left), filepath.Clean(right))
	}
	return filepath.Clean(left) == filepath.Clean(right)
}

// checkedFile 打开前后核验普通文件身份，并将文件权限限定为服务用户可读写。
func (store *Store) checkedFile(name string, flags int) (*os.File, error) {
	before, err := store.root.Lstat(name)
	if errors.Is(err, os.ErrNotExist) && flags&os.O_CREATE != 0 {
		return store.root.OpenFile(name, flags|os.O_EXCL, 0600)
	}
	if err != nil {
		return nil, err
	}
	if !before.Mode().IsRegular() || journalReparsePoint(before) || before.Size() > journalLimit {
		return nil, fmt.Errorf("安全日志不是有界普通文件")
	}
	file, err := store.root.OpenFile(name, flags&^os.O_CREATE, 0600)
	if err != nil {
		return nil, err
	}
	after, err := file.Stat()
	if err != nil || !after.Mode().IsRegular() || journalReparsePoint(after) || !os.SameFile(before, after) || after.Size() > journalLimit {
		file.Close()
		return nil, fmt.Errorf("安全日志文件身份变化")
	}
	if err = file.Chmod(0600); err != nil {
		file.Close()
		return nil, err
	}
	return file, nil
}

// restore 有界恢复两个固定文件中的有效日志，损坏行不被当作可信原文显示。
func (store *Store) restore(name string) error {
	file, err := store.checkedFile(name, os.O_RDONLY)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	defer file.Close()
	scanner := bufio.NewScanner(io.LimitReader(file, journalLimit+1))
	scanner.Buffer(make([]byte, entryLimit+1), entryLimit+1)
	for scanner.Scan() {
		data := scanner.Bytes()
		if len(data) == 0 {
			continue
		}
		entry, ok := decodeJournalEntry(data, store.source)
		if !ok {
			store.message = "已跳过不可用的历史日志行；仅查询安全格式的有限留存记录"
			continue
		}
		if _, err = time.Parse(time.RFC3339Nano, entry.Time); err != nil {
			store.message = "已跳过时间无效的历史日志行；仅查询安全格式的有限留存记录"
			continue
		}
		store.appendMemory(sanitizeEntry(entry))
	}
	if scanner.Err() != nil {
		return fmt.Errorf("安全日志行超过恢复预算")
	}
	return nil
}

// decodeJournalEntry 让日志恢复与清理共用有限行长、来源和记录标识校验。
func decodeJournalEntry(data []byte, source string) (Entry, bool) {
	var entry Entry
	valid := len(data) <= entryLimit && json.Unmarshal(data, &entry) == nil && entry.Source == source &&
		ValidTraceID(entry.ID) && validLevel(entry.Level) && (entry.TraceID == "" || ValidTraceID(entry.TraceID))
	return entry, valid
}

// openCurrent 打开固定追加文件并隔离上次异常退出留下的不完整末行。
func (store *Store) openCurrent() error {
	file, err := store.checkedFile(journalName, os.O_CREATE|os.O_APPEND|os.O_RDWR)
	if err != nil {
		return err
	}
	store.file = file
	info, err := file.Stat()
	if err != nil {
		return err
	}
	store.size = info.Size()
	if store.size > 0 {
		last := []byte{0}
		if _, err = file.ReadAt(last, store.size-1); err != nil {
			return err
		}
		if last[0] != '\n' {
			if store.size == journalLimit {
				return store.rotate()
			}
			if _, err = file.Write([]byte{'\n'}); err != nil {
				return err
			}
			store.size++
		}
	}
	return nil
}

// appendMemory 使用固定环形槽位替换最早日志，内存不会随进程寿命增长。
func (store *Store) appendMemory(entry Entry) {
	if len(store.entries) < retainedLimit {
		store.entries = append(store.entries, entry)
		if len(store.entries) == retainedLimit {
			store.full = true
			store.next = 0
		}
		return
	}
	store.entries[store.next] = entry
	store.next = (store.next + 1) % retainedLimit
}

// add 保存已经脱敏的记录；安全journal故障只降级查询来源，不影响原业务logger。
func (store *Store) add(entry Entry) {
	store.mu.Lock()
	defer store.mu.Unlock()
	if store.closed {
		return
	}
	store.appendMemory(entry)
	if store.file == nil {
		return
	}
	data, err := json.Marshal(entry)
	if err != nil || len(data) > entryLimit {
		return
	}
	data = append(data, '\n')
	if store.size+int64(len(data)) > journalLimit {
		if err = store.rotate(); err != nil {
			store.disableJournal("安全日志轮转未完成，后续仅保留当前进程内存窗口")
			return
		}
	}
	written, err := store.file.Write(data)
	if err != nil || written != len(data) {
		store.disableJournal("安全日志写入未完成，后续仅保留当前进程内存窗口")
		return
	}
	store.size += int64(written)
}

// rotate 只替换两个固定文件，不执行递归删除或任意目录遍历。
func (store *Store) rotate() error {
	if store.file != nil {
		if err := store.file.Close(); err != nil {
			store.file = nil
			return err
		}
		store.file = nil
	}
	if info, err := store.root.Lstat(rotatedName); err == nil {
		if !info.Mode().IsRegular() || journalReparsePoint(info) {
			return fmt.Errorf("安全日志轮转目标无效")
		}
		if err = store.root.Remove(rotatedName); err != nil {
			return err
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	info, err := store.root.Lstat(journalName)
	if err != nil || !info.Mode().IsRegular() || journalReparsePoint(info) {
		return fmt.Errorf("安全日志轮转源无效")
	}
	if err = store.root.Rename(journalName, rotatedName); err != nil {
		return err
	}
	return store.openCurrent()
}

// disableJournal 不递归记录错误，只关闭安全日志自己的句柄并保留内存查询。
func (store *Store) disableJournal(message string) {
	if store.file != nil {
		_ = store.file.Close()
		store.file = nil
	}
	if store.root != nil {
		_ = store.root.Close()
		store.root = nil
	}
	store.message = message
}

// Query 复制本地固定窗口后筛选，不持有业务锁或跨网络查询。
func (store *Store) Query(query Query) Result {
	store.mu.Lock()
	entries := append([]Entry{}, store.entries...)
	state := "ready"
	message := "仅保留功能接入后的安全日志，最多2000条；固定文件按容量轮转，不包含原始stdout或外部容器历史"
	if store.file == nil {
		state = "memory-only"
	}
	if store.message != "" {
		message = store.message
	}
	source := Source{ID: store.source, Name: sourceName(store.source), State: state, Message: message, Retained: len(entries)}
	store.mu.Unlock()
	for _, entry := range entries {
		if source.OldestAt == "" {
			source.OldestAt = entry.Time
			continue
		}
		oldest, _ := time.Parse(time.RFC3339Nano, source.OldestAt)
		current, _ := time.Parse(time.RFC3339Nano, entry.Time)
		if current.Before(oldest) {
			source.OldestAt = entry.Time
		}
	}
	result := Merge(query, Result{Entries: entries, Sources: []Source{source}})
	// 复制属性map，调用者不能经返回DTO更改共享日志或后续查询。
	for index, entry := range result.Entries {
		fields := make(map[string]string, len(entry.Fields))
		for key, value := range entry.Fields {
			fields[key] = value
		}
		result.Entries[index].Fields = fields
	}
	return result
}

// beginRequest 在关闭入口前登记外层HTTP处理，避免最后一条完成日志晚于日志文件关闭。
func (store *Store) beginRequest() bool {
	store.mu.Lock()
	defer store.mu.Unlock()
	if store.closing || store.closed {
		return false
	}
	store.requests.Add(1)
	return true
}

// endRequest 在HTTP完成日志写入后释放登记，不在等待期间持有日志互斥锁。
func (store *Store) endRequest() {
	store.requests.Done()
}

// Close 等待已登记HTTP完成日志后冲刷文件，不关闭调用方的原logger。
func (store *Store) Close() error {
	store.mu.Lock()
	if store.closed {
		store.mu.Unlock()
		return nil
	}
	store.closing = true
	store.mu.Unlock()
	// 服务自己的处理器等待可能先于外层中间件返回，安全日志独立补齐这段生命周期。
	store.requests.Wait()
	store.mu.Lock()
	defer store.mu.Unlock()
	if store.closed {
		return nil
	}
	store.closed = true
	var result error
	if store.file != nil {
		result = errors.Join(result, store.file.Sync(), store.file.Close())
		store.file = nil
	}
	if store.root != nil {
		result = errors.Join(result, store.root.Close())
		store.root = nil
	}
	return result
}
