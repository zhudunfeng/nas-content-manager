package app

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
)

// monitorDirectory 将已配置路径和独立空间预留关联，容量结果仍按目录单独展示。
type monitorDirectory struct {
	view    monitorStorage // 固定目录身份、用途与读取后的容量。
	reserve uint64         // 当前用途要求的可用空间下限，零表示没有额外预留门禁。
}

// monitorStorage 只读有限配置目录所在文件系统，不遍历媒体内容，也不相加共享卷容量。
func (a *App) monitorStorage(ctx context.Context) ([]monitorStorage, []string) {
	directories, warnings := a.monitorDirectories(ctx)
	result := make([]monitorStorage, 0, len(directories))
	for _, directory := range directories {
		if ctx.Err() != nil {
			break
		}
		view := directory.view
		view.State, view.Message = "unknown", "目录不存在、不可访问或当前平台无法读取容量；未回退到父目录"
		// 只打开目标目录验证可读性，不列举文件，更不扫描或创建缺失目录。
		folder, err := os.Open(view.Path)
		if err == nil {
			info, statErr := folder.Stat()
			closeErr := folder.Close()
			if statErr == nil && closeErr == nil && info.IsDir() {
				total, free, available, diskErr := readMonitorDisk(view.Path)
				if diskErr == nil {
					view = monitorDiskView(view, total, free, available, directory.reserve)
				}
			}
		}
		result = append(result, view)
	}
	return result, warnings
}

// monitorDirectories 在数据库游标关闭后才采集磁盘，避免单连接数据库被系统调用长期占用。
func (a *App) monitorDirectories(ctx context.Context) ([]monitorDirectory, []string) {
	directories := []monitorDirectory{}
	warnings := []string{}
	seen := make(map[string]int)
	truncated := false
	// 规范化和去重仅作用于服务端已有配置，接口不接受浏览器传入路径。
	add := func(id string, label string, path string, kind string, reserve uint64) {
		if path == "" {
			return
		}
		canonical := filepath.Clean(path)
		if resolved, err := filepath.EvalSymlinks(canonical); err == nil {
			canonical = filepath.Clean(resolved)
		}
		key := canonical
		if runtime.GOOS == "windows" {
			key = strings.ToLower(key)
		}
		if index, exists := seen[key]; exists {
			directories[index].reserve = max(directories[index].reserve, reserve)
			return
		}
		if len(directories) >= monitorStorageLimit {
			truncated = true
			return
		}
		seen[key] = len(directories)
		directories = append(directories, monitorDirectory{view: monitorStorage{ID: id, Label: label, Path: canonical, Kind: kind}, reserve: reserve})
	}
	add("data", "应用数据目录", a.config.DataDir, "data", a.config.MinFreeBytes)
	if a.downloads != nil && a.downloads.connectionStatus().Enabled || a.config.Downloads.Mode == "managed" {
		add("download", "下载目录", a.config.Downloads.Root, "download", a.config.Downloads.MinFreeBytes)
	}
	if a.uploads != nil && (a.uploads.enabled.Load() || a.uploads.ready.Load()) {
		add("upload", "本地上传目录", a.config.Uploads.Root, "upload", a.config.Uploads.MinFreeBytes)
	}
	for index, root := range a.config.MediaRoots {
		if index >= monitorStorageLimit {
			truncated = true
			break
		}
		add("media-root-"+strconv.Itoa(index+1), "授权媒体根 "+strconv.Itoa(index+1), root, "media-root", 0)
	}
	queryCtx, cancel := context.WithTimeout(ctx, monitorDatabaseTimeout)
	defer cancel()
	if a.db == nil {
		warnings = append(warnings, "媒体库目录暂时无法读取，仍展示已配置的存储路径")
	} else {
		rows, err := a.db.QueryContext(queryCtx, "SELECT id,name,path FROM libraries ORDER BY id LIMIT ?", monitorStorageLimit+1)
		if err != nil {
			warnings = append(warnings, "媒体库目录暂时无法读取，仍展示已配置的存储路径")
		} else {
			libraries := []monitorDirectory{}
			for rows.Next() {
				var id int64
				var name, path string
				if err = rows.Scan(&id, &name, &path); err != nil {
					break
				}
				if len(libraries) >= monitorStorageLimit {
					truncated = true
					break
				}
				libraries = append(libraries, monitorDirectory{view: monitorStorage{ID: "library-" + strconv.FormatInt(id, 10), Label: "媒体库 · " + name, Path: path, Kind: "library"}})
			}
			readErr := rows.Err()
			closeErr := rows.Close()
			if err != nil || readErr != nil || closeErr != nil {
				warnings = append(warnings, "部分媒体库目录读取失败，当前存储列表可能不完整")
			}
			// 必须先关闭游标，再执行规范化可能触发的文件系统访问。
			for _, library := range libraries {
				add(library.view.ID, library.view.Label, library.view.Path, library.view.Kind, 0)
			}
		}
	}
	if truncated {
		warnings = append(warnings, fmt.Sprintf("本轮最多展示 %d 处不同目录，部分配置路径已省略", monitorStorageLimit))
	}
	return directories, warnings
}

// monitorDiskView 保留真实已用和调用者可用的不同含义，拒绝矛盾或不可表达的容量。
func monitorDiskView(view monitorStorage, total uint64, free uint64, available uint64, reserve uint64) monitorStorage {
	if total == 0 || free > total || available > free {
		return view
	}
	used := total - free
	percent := float64(used) / float64(total) * 100
	view.TotalBytes, view.UsedBytes, view.AvailableBytes, view.UsedPercent = &total, &used, &available, &percent
	view.State, view.Message = "healthy", "显示目录所在文件系统容量；已用不含未占用的保留块，同卷目录不能相加"
	if percent >= monitorWarningPercent || available == 0 || available < reserve {
		view.State, view.Message = "warning", "文件系统使用率较高或可用空间低于此用途预留，请关注容量；同卷目录不能相加"
	}
	return view
}
