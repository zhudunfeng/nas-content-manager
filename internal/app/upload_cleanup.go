package app

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

// stagingOwned 仅确认本协议生成的暂存条目；未知文件和链接需要人工核对，不能递归误删。
func (m *uploadManager) stagingOwned(u Upload) error {
	if _, err := m.root.Lstat("staging/" + u.ID); os.IsNotExist(err) {
		return nil
	}
	if err := m.checkStagingOwner(u); err != nil {
		return err
	}
	files, err := m.allFiles(m.app.ctx, u.ID)
	if err != nil {
		return err
	}
	paths := map[string]bool{}
	parts := map[string]UploadFile{}
	for _, file := range files {
		paths["prepared/"+file.RelativePath] = true
		paths["prepared/"+file.PublishedPath] = file.PublishedPath != ""
		if file.tempPath != "" {
			paths["prepared/"+file.tempPath] = true
		}
		if strings.EqualFold(filepath.Ext(file.RelativePath), ".avi") {
			// AVI转码失败时尚未写入输出账本，仍需识别服务端自有的暂存文件以便安全清理。
			temporary := filepath.ToSlash(filepath.Join(filepath.Dir(filepath.FromSlash(file.RelativePath)), ".qiku-transcode-"+file.ID+".pending"))
			paths["prepared/"+temporary] = true
		}
		parts[file.ID] = file
		for parent := filepath.ToSlash(filepath.Dir(file.RelativePath)); parent != "."; parent = filepath.ToSlash(filepath.Dir(parent)) {
			paths["prepared/"+parent] = true
		}
		for _, published := range []string{file.PublishedPath, file.tempPath} {
			if published == "" {
				continue
			}
			for parent := filepath.ToSlash(filepath.Dir(filepath.FromSlash(published))); parent != "."; parent = filepath.ToSlash(filepath.Dir(parent)) {
				paths["prepared/"+parent] = true
			}
		}
	}
	return m.checkStagingDirectory("staging/"+u.ID, "", paths, parts)
}

// checkStagingDirectory 分页核对冻结命名空间，文件数量不会转成无界目录数组。
func (m *uploadManager) checkStagingDirectory(base, relative string, paths map[string]bool, files map[string]UploadFile) error {
	name := base
	if relative != "" {
		name += "/" + relative
	}
	info, err := m.root.Lstat(name)
	if os.IsNotExist(err) && relative == "" {
		return nil
	}
	if err != nil || !info.IsDir() || isSnapshotReparsePoint(info) {
		return fmt.Errorf("暂存目录含未知链接或特殊条目")
	}
	directory, err := m.root.Open(name)
	if err != nil {
		return err
	}
	defer directory.Close()
	for {
		if m.app.ctx.Err() != nil {
			return m.app.ctx.Err()
		}
		entries, e := directory.ReadDir(256)
		if e != nil && e != io.EOF {
			return e
		}
		for _, entry := range entries {
			child := entry.Name()
			if relative != "" {
				child = relative + "/" + child
			}
			actual, se := m.root.Lstat(base + "/" + child)
			if se != nil || isSnapshotReparsePoint(actual) {
				return fmt.Errorf("暂存目录含未知链接或特殊条目")
			}
			known := false
			if relative == "" && child == uploadSessionMarker && actual.Mode().IsRegular() {
				// 标记正文及所在目录身份已在遍历开始前核对。
				continue
			}
			if actual.IsDir() {
				known = child == "parts" || child == "receiving" || child == "prepared" || paths[child]
				if !known || strings.Count(child, "/") > 17 {
					return fmt.Errorf("暂存目录存在未知子目录")
				}
				if se = m.checkStagingDirectory(base, child, paths, files); se != nil {
					return se
				}
				continue
			}
			if !actual.Mode().IsRegular() {
				return fmt.Errorf("暂存目录存在特殊文件")
			}
			switch relative {
			case "parts":
				name := entry.Name()
				if len(name) > 37 && name[36] == '-' {
					file, exists := files[name[:36]]
					index, pe := strconv.ParseInt(name[37:], 10, 64)
					known = exists && pe == nil && index >= 0 && index < file.PartCount && strconv.FormatInt(index, 10) == name[37:]
				}
			case "receiving":
				receipt := strings.TrimPrefix(entry.Name(), "receipt-")
				known = receipt != entry.Name() && len(receipt) == 26
				for _, c := range receipt {
					if !(c >= 'A' && c <= 'Z' || c >= '2' && c <= '7') {
						known = false
					}
				}
			default:
				known = paths[child]
			}
			if !known {
				return fmt.Errorf("暂存目录存在不属于上传清单的文件")
			}
		}
		if e == io.EOF || len(entries) == 0 {
			return nil
		}
	}
}
