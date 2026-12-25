package app

import (
	"archive/zip"
	"context"
	"fmt"
	"os"
	"sync"
)

// maxComicPageIndexes 限制每个服务保留的漫画目录或归档索引数量。
const maxComicPageIndexes = 4

// comicPageIndex 保存已经验证过的自然页序，原文件和发布权限仍由每次请求验证。
type comicPageIndex struct {
	itemID       int64              // 原媒体编号。
	libraryPath  string             // 该索引所用的媒体库根路径。
	relativePath string             // 该索引所用的原媒体相对路径。
	indexedSize  int64              // 最近一次扫描记录的原媒体大小。
	indexedTime  int64              // 最近一次扫描记录的原媒体纳秒时间。
	source       os.FileInfo        // 生成索引时打开的源文件或目录身份及元数据。
	names        []string           // 自然顺序排列的目录或归档页名。
	archive      []*zip.File        // 由标准库解析并验证的 ZIP 索引。
	archiveInput *comicArchiveInput // ZIP 读取所用的临时文件句柄集合。
}

// comicPageIndexCache 保存少量最近访问的索引，淘汰后正在使用的索引仍可安全完成读取。
type comicPageIndexCache struct {
	mu      sync.Mutex        // 保护索引列表顺序。
	entries []*comicPageIndex // 最近访问的索引排在前面。
}

// sameComicIndexSource 比对实际打开的文件身份、大小和纳秒时间，旧文件更换后索引立即失效。
func sameComicIndexSource(before os.FileInfo, after os.FileInfo) bool {
	return os.SameFile(before, after) && before.Size() == after.Size() && before.ModTime().Equal(after.ModTime()) && before.Mode().Type() == after.Mode().Type()
}

// matchesItem 验证原媒体身份及扫描版本，避免把不同来源的索引混用。
func (index *comicPageIndex) matchesItem(item Item) bool {
	return index.itemID == item.ID && index.libraryPath == item.LibraryPath && index.relativePath == item.RelativePath && index.indexedSize == item.Size && index.indexedTime == item.ModTime
}

// get 返回当前源文件对应的已验证索引，不持锁读取文件或解析归档。
func (cache *comicPageIndexCache) get(item Item, source os.FileInfo) *comicPageIndex {
	cache.mu.Lock()
	defer cache.mu.Unlock()
	for position, index := range cache.entries {
		if index.matchesItem(item) && sameComicIndexSource(index.source, source) {
			copy(cache.entries[1:position+1], cache.entries[:position])
			cache.entries[0] = index
			return index
		}
	}
	return nil
}

// put 保存本次验证出的索引，替换同一媒体的旧索引并遵守实例容量。
func (cache *comicPageIndexCache) put(index *comicPageIndex) {
	cache.mu.Lock()
	defer cache.mu.Unlock()
	for position, existing := range cache.entries {
		if index.itemID == existing.itemID {
			copy(cache.entries[1:position+1], cache.entries[:position])
			cache.entries[0] = index
			return
		}
	}
	if len(cache.entries) < maxComicPageIndexes {
		cache.entries = append(cache.entries, nil)
	}
	copy(cache.entries[1:], cache.entries)
	cache.entries[0] = index
}

// newComicPageIndex 记录已打开的媒体与用于失效检查的索引版本。
func newComicPageIndex(item Item, source os.FileInfo) *comicPageIndex {
	return &comicPageIndex{itemID: item.ID, libraryPath: item.LibraryPath, relativePath: item.RelativePath, indexedSize: item.Size, indexedTime: item.ModTime, source: source}
}

// comicArchiveInput 让已解析的标准库 ZIP 索引使用当前授权请求的文件句柄，不长期占用原文件句柄。
type comicArchiveInput struct {
	mu    sync.RWMutex // 保护文件句柄引用，防止正在读取时提前关闭。
	files []*os.File   // 当前使用同一原文件版本的已授权请求句柄。
}

// attach 加入本次打开的原文件句柄，可同时服务并发页图读取。
func (input *comicArchiveInput) attach(file *os.File) {
	input.mu.Lock()
	defer input.mu.Unlock()
	input.files = append(input.files, file)
}

// detach 结束本次文件使用，调用方随后可关闭其文件句柄。
func (input *comicArchiveInput) detach(file *os.File) {
	input.mu.Lock()
	defer input.mu.Unlock()
	for position, current := range input.files {
		if current == file {
			last := len(input.files) - 1
			input.files[position] = input.files[last]
			input.files[last] = nil
			input.files = input.files[:last]
			return
		}
	}
}

// ReadAt 从正在使用的同版本文件读取 ZIP 数据，保留标准库解压、校验及越界行为。
func (input *comicArchiveInput) ReadAt(data []byte, offset int64) (int, error) {
	input.mu.RLock()
	defer input.mu.RUnlock()
	if len(input.files) == 0 {
		return 0, os.ErrClosed
	}
	return input.files[0].ReadAt(data, offset)
}

// comicArchiveIndex 复用同一版本的 CBZ 自然页序和标准库归档元数据。
func (a *App) comicArchiveIndex(file *os.File, item Item) (*comicPageIndex, error) {
	info, err := file.Stat()
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() {
		return nil, fmt.Errorf("漫画归档不是普通文件")
	}
	if index := a.comicIndices.get(item, info); index != nil {
		return index, nil
	}
	index := newComicPageIndex(item, info)
	index.archiveInput = &comicArchiveInput{}
	index.archiveInput.attach(file)
	defer index.archiveInput.detach(file)
	index.archive, err = archivePagesAt(index.archiveInput, info.Size())
	if err != nil {
		return nil, err
	}
	latest, err := file.Stat()
	if err != nil {
		return nil, err
	}
	if !sameComicIndexSource(info, latest) {
		return nil, fmt.Errorf("漫画归档已变化，请重新打开")
	}
	index.names = make([]string, 0, len(index.archive))
	for _, page := range index.archive {
		index.names = append(index.names, page.Name)
	}
	a.comicIndices.put(index)
	return index, nil
}

// refreshComicDirectoryIndex 生成当下的完整有界页表，目录变动期间的列表不进入缓存。
func (a *App) refreshComicDirectoryIndex(ctx context.Context, file *os.File, item Item, gate *downloadGate) (*comicPageIndex, error) {
	info, err := file.Stat()
	if err != nil {
		return nil, err
	}
	if !info.IsDir() {
		return nil, fmt.Errorf("原漫画目录已变化")
	}
	index := newComicPageIndex(item, info)
	index.names, _, _, err = comicDirectoryIndexWithGate(ctx, file, item, gate)
	if err != nil {
		return nil, err
	}
	if latest, statErr := file.Stat(); statErr == nil && sameComicIndexSource(info, latest) {
		a.comicIndices.put(index)
	}
	return index, nil
}

// matchedPageName 从服务端验证过的索引中取出名称，页序变化时仍定位列表原来指向的页图。
func (index *comicPageIndex) matchedPageName(position int, name string) (string, bool) {
	if position < len(index.names) && index.names[position] == name {
		return index.names[position], true
	}
	for _, listed := range index.names {
		if listed == name {
			return listed, true
		}
	}
	return "", false
}
