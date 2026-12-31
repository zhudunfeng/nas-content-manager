package app

import (
	"container/heap"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// coverCacheCheckInterval 限制有发布活动时两次全量核算之间的时间。
const coverCacheCheckInterval = time.Minute

// coverCacheUsage 保存已发布封面的容量和淘汰顺序，由 cacheMu 保护。
type coverCacheUsage struct {
	usedBytes int64                  // 当前已发布缓存的总字节数。
	checkedAt time.Time              // 最近一次成功核算目录的时刻。
	directory os.FileInfo            // 核算时的缓存目录身份，用于发现整目录替换。
	oldest    coverCacheHeap         // 优先弹出修改时间最早的文件。
	byName    map[string]*cacheEntry // 定位已知文件，补发时可直接移除旧记录。
}

// cacheEntry 保存一个可清理的衍生文件记录。
type cacheEntry struct {
	name     string    // 缓存目录内的文件名。
	size     int64     // 纳入预算的字节数。
	modified time.Time // 修改时间，用于最旧优先淘汰。
	index    int       // 在最小堆中的下标。
}

// coverCacheHeap 按文件修改时间排列可淘汰封面。
type coverCacheHeap []*cacheEntry

// Len 返回堆中可淘汰的封面数。
func (h coverCacheHeap) Len() int { return len(h) }

// Less 让修改时间最早的封面优先出堆，同一时刻按名称排序。
func (h coverCacheHeap) Less(i, j int) bool {
	if h[i].modified.Equal(h[j].modified) {
		return h[i].name < h[j].name
	}
	return h[i].modified.Before(h[j].modified)
}

// Swap 交换记录并同步其堆下标。
func (h coverCacheHeap) Swap(i, j int) {
	h[i], h[j] = h[j], h[i]
	h[i].index, h[j].index = i, j
}

// Push 在堆尾暂存记录供标准库调整顺序。
func (h *coverCacheHeap) Push(value any) {
	entry := value.(*cacheEntry)
	entry.index = len(*h)
	*h = append(*h, entry)
}

// Pop 移出已被标准库移至堆尾的记录。
func (h *coverCacheHeap) Pop() any {
	last := len(*h) - 1
	entry := (*h)[last]
	(*h)[last] = nil
	*h = (*h)[:last]
	entry.index = -1
	return entry
}

// remember 以磁盘元数据登记已成功发布的封面。
func (usage *coverCacheUsage) remember(name string, info os.FileInfo) {
	usage.forget(name)
	entry := &cacheEntry{name: name, size: info.Size(), modified: info.ModTime()}
	heap.Push(&usage.oldest, entry)
	usage.byName[name] = entry
	usage.usedBytes += entry.size
}

// forget 将确认已不存在的旧记录从容量和淘汰顺序中移除。
func (usage *coverCacheUsage) forget(name string) {
	if entry := usage.byName[name]; entry != nil {
		heap.Remove(&usage.oldest, entry.index)
		delete(usage.byName, name)
		usage.usedBytes -= entry.size
	}
}

// checkCoverDiskSpace 查询实时磁盘余量，也可用于生成前的轻量检查。
func (a *App) checkCoverDiskSpace(needed int64) error {
	free, err := freeDiskBytes(a.config.DataDir)
	if err != nil {
		return fmt.Errorf("无法检测缓存剩余空间")
	}
	if free < a.config.MinFreeBytes || free-a.config.MinFreeBytes < uint64(needed) {
		return fmt.Errorf("剩余空间不足，已暂停生成封面")
	}
	return nil
}

// rebuildCoverCache 从磁盘重建容量记录，完成核对此前不采用部分结果。
func (a *App) rebuildCoverCache(dir string) error {
	a.coverCache.checkedAt = time.Time{}
	directory, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer directory.Close()
	info, err := directory.Stat()
	if err != nil {
		return err
	}
	entries, err := directory.ReadDir(-1)
	if err != nil {
		return err
	}
	usage := coverCacheUsage{directory: info, byName: make(map[string]*cacheEntry, len(entries))}
	for _, entry := range entries {
		if entry.IsDir() || strings.HasPrefix(entry.Name(), ".pending-") {
			continue
		}
		file, err := entry.Info()
		if os.IsNotExist(err) {
			continue
		}
		if err != nil {
			return err
		}
		if file.IsDir() {
			continue
		}
		record := &cacheEntry{name: entry.Name(), size: file.Size(), modified: file.ModTime(), index: len(usage.oldest)}
		usage.oldest = append(usage.oldest, record)
		usage.byName[record.name] = record
		usage.usedBytes += record.size
	}
	current, err := os.Stat(dir)
	if err != nil {
		return err
	}
	if !os.SameFile(info, current) {
		return fmt.Errorf("封面缓存目录在核算期间变化")
	}
	heap.Init(&usage.oldest)
	usage.checkedAt = time.Now()
	a.coverCache = usage
	if a.logger != nil {
		a.logger.Info("封面缓存用量已核算", "files", len(usage.oldest), "bytes", usage.usedBytes)
	}
	return nil
}

// trimCoverCache 按最旧优先清理至目标容量，候选变化时通知调用方重新核算。
func (usage *coverCacheUsage) trimCoverCache(dir string, limit int64) (needsRebuild bool) {
	var skipped []*cacheEntry
	defer func() {
		// 删除失败的文件仍占容量，移回堆以便以后重试。
		for _, entry := range skipped {
			heap.Push(&usage.oldest, entry)
		}
	}()
	for usage.usedBytes > limit && len(usage.oldest) > 0 {
		entry := usage.oldest[0]
		path := filepath.Join(dir, entry.name)
		info, err := os.Lstat(path)
		if err == nil {
			if info.IsDir() || info.Size() != entry.size || !info.ModTime().Equal(entry.modified) {
				return true
			}
			err = os.Remove(path)
		}
		if err == nil || os.IsNotExist(err) {
			usage.forget(entry.name)
		} else {
			skipped = append(skipped, heap.Pop(&usage.oldest).(*cacheEntry))
		}
	}
	return false
}

// ensureCacheBudget 在持有缓存锁时检查实时余量，并按实际待发布字节腾出空间。
func (a *App) ensureCacheBudget(needed int64) error {
	if err := a.checkCoverDiskSpace(needed); err != nil {
		return err
	}
	limit := a.config.CacheMaxBytes - needed
	if limit < 0 {
		return fmt.Errorf("封面缓存容量不足")
	}
	dir := filepath.Join(a.config.DataDir, "cache")
	directory, err := os.Stat(dir)
	if err != nil {
		return err
	}
	if time.Since(a.coverCache.checkedAt) >= coverCacheCheckInterval || !os.SameFile(a.coverCache.directory, directory) {
		if err = a.rebuildCoverCache(dir); err != nil {
			return err
		}
	}
	if a.coverCache.usedBytes <= limit {
		return nil
	}
	if a.coverCache.trimCoverCache(dir, limit) {
		// 候选被外部改动时只重建并重试一次，避免在持续改动下占用发布锁。
		if err = a.rebuildCoverCache(dir); err != nil {
			return err
		}
		if a.coverCache.trimCoverCache(dir, limit) {
			a.coverCache.checkedAt = time.Time{}
			return fmt.Errorf("封面缓存目录在核算期间变化")
		}
	}
	if a.coverCache.usedBytes > limit {
		return fmt.Errorf("封面缓存容量不足")
	}
	return nil
}
