package app

import (
	"context"
	"errors"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

// recycleDirectoryName 是在媒体和导入路径中保留、不纳入索引的目录组件。
const recycleDirectoryName = ".qiku-recycle-bin"

// recycleSyncDirectory 在 POSIX 持久化目录项变更；Windows 移动使用写穿参数。
func recycleSyncDirectory(file *os.File) error {
	if runtime.GOOS == "windows" {
		return nil
	}
	return file.Sync()
}

var (
	errRecycleUnsafe   = errors.New("路径不符合回收站安全要求，可能包含链接、挂载点或非受管文件")
	errRecycleManaged  = errors.New("该内容尚未完成发布或不在已确认的媒体清单中，暂不能移入回收站")
	errRecycleOverlap  = errors.New("该内容与其他索引或媒体库重叠，无法单独删除")
	errRecycleConflict = errors.New("原位置已被占用，请移开同名内容后重试")
	errRecycleChanged  = errors.New("原文件已变化或不可访问，请重新扫描后重试")
	errRecycleStorage  = errors.New("无法写入媒体目录，请检查挂载是否可写及应用账号权限")
	errRecyclePending  = errors.New("操作结果待核对，请刷新系统回收站")
)

// recyclePathReserved 在所有平台按大小写不敏感方式识别保留目录组件。
func recyclePathReserved(path string) bool {
	for part := range strings.SplitSeq(filepath.ToSlash(path), "/") {
		if strings.EqualFold(part, recycleDirectoryName) {
			return true
		}
	}
	return false
}

// recycleWithin 比较本机路径，并识别 Linux 绑定挂载中的同设备真实子路径。
func recycleWithin(mounts []downloadMount, root string, path string) bool {
	if within(root, path) {
		return true
	}
	device, physical := downloadPhysicalPath(mounts, root)
	otherDevice, otherPhysical := downloadPhysicalPath(mounts, path)
	return device != "" && device == otherDevice && within(physical, otherPhysical)
}

// recycleMounted 拒绝操作本身就是挂载点或包含独立挂载的路径。
func recycleMounted(mounts []downloadMount, path string) bool {
	for _, mount := range mounts {
		if within(path, mount.point) {
			return true
		}
	}
	return false
}

// recycleLocation 从持久化索引生成本地路径，并拒绝根目录、替换后的路径及受保护目录。
func (a *App) recycleLocation(ctx context.Context, entry recycleEntry) (string, []downloadMount, error) {
	relative := filepath.FromSlash(entry.RelativePath)
	if !filepath.IsAbs(entry.libraryPath) || !filepath.IsLocal(relative) || relative == "." || filepath.Clean(relative) != relative || recyclePathReserved(relative) {
		return "", nil, errRecycleUnsafe
	}
	source := filepath.Join(entry.libraryPath, relative)
	parent := filepath.Dir(source)
	canonical, err := filepath.EvalSymlinks(parent)
	if err != nil || downloadPathKey(canonical) != downloadPathKey(parent) {
		return "", nil, errRecycleUnsafe
	}
	allowed := false
	for _, path := range a.config.MediaRoots {
		root, rootErr := filepath.EvalSymlinks(path)
		if rootErr == nil && within(root, source) && downloadPathKey(root) != downloadPathKey(source) && !recyclePathReserved(root) {
			allowed = true
			break
		}
	}
	uploaded := a.uploadReadPath(ctx, source)
	if !allowed && !uploaded {
		return "", nil, errRecycleUnsafe
	}
	gate, err := a.loadDownloadGate(ctx)
	if err != nil {
		return "", nil, err
	}
	if recycleMounted(gate.mounts, source) {
		return "", nil, errRecycleUnsafe
	}
	if uploaded {
		// 恢复时原文件已在回收目录，只核对发布归属；实体身份由回收凭据另行验证。
		published, gateErr := gate.uploadPublished(source, entry.directory)
		if gateErr != nil || !published {
			return "", nil, errRecycleUnsafe
		}
	}
	publication, _ := gate.recyclePublication(source)
	// 后续引擎状态变化不应阻断持有原身份凭据的恢复或永久清理。
	published := publication != nil && (publication.ready || entry.ID > 0)
	if published && entry.ID == 0 {
		// 首次回收必须通过实际文件门禁；恢复和清理使用原回收凭据校验实体身份。
		var gateErr error
		published, gateErr = gate.allow(source, entry.directory)
		if gateErr != nil {
			return "", nil, gateErr
		}
	}
	for _, root := range []string{a.config.DataDir, a.config.BackupDir} {
		if root != "" && (recycleWithin(gate.mounts, root, source) || recycleWithin(gate.mounts, source, root)) {
			return "", nil, errRecycleUnsafe
		}
	}
	if _, alias := gate.resolveAlias(parent); alias && !uploaded && !published {
		return "", nil, errRecycleManaged
	}
	for _, root := range gate.roots {
		if uploaded && within(filepath.Join(root, "complete"), source) && a.uploadReadPath(ctx, source) {
			continue
		}
		if published && recycleWithin(gate.mounts, root, source) && recycleWithin(gate.mounts, root, publication.root) && recycleWithin(gate.mounts, publication.root, root) {
			continue
		}
		if recycleWithin(gate.mounts, root, source) || recycleWithin(gate.mounts, source, root) {
			return "", nil, errRecycleManaged
		}
	}
	return source, gate.mounts, nil
}

// checkRecycleOverlap 拒绝移动其他目录的注册根、重叠索引或绑定别名。
func (a *App) checkRecycleOverlap(ctx context.Context, entry recycleEntry, source string, mounts []downloadMount) error {
	rows, err := a.db.QueryContext(ctx, "SELECT id,path FROM libraries")
	if err != nil {
		return err
	}
	type libraryPath struct {
		id   int64  // 受管媒体库编号。
		path string // 受管媒体库存储根。
	}
	var candidates []libraryPath
	for rows.Next() {
		var library libraryPath
		if err = rows.Scan(&library.id, &library.path); err != nil {
			break
		}
		if library.id != entry.libraryID && recycleWithin(mounts, source, library.path) {
			err = errRecycleOverlap
			break
		}
		if recycleWithin(mounts, library.path, source) {
			candidates = append(candidates, library)
		}
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return err
	}
	for _, library := range candidates {
		rows, err = a.db.QueryContext(ctx, "SELECT relative_path,is_dir FROM items WHERE library_id=? AND id<>? AND missing=0 AND "+activeRecycleItem("items"), library.id, entry.itemID)
		if err != nil {
			return err
		}
		for rows.Next() {
			var relative string
			var directory bool
			if err = rows.Scan(&relative, &directory); err != nil {
				break
			}
			path := filepath.Join(library.path, filepath.FromSlash(relative))
			if recycleWithin(mounts, source, path) || directory && recycleWithin(mounts, path, source) {
				err = errRecycleOverlap
				break
			}
		}
		err = errors.Join(err, rows.Err(), rows.Close())
		if err != nil {
			return err
		}
	}
	return nil
}

// openRecycleObject 将根内路径和实际打开的身份绑定，且只接受普通文件或普通目录。
func openRecycleObject(root *os.Root, name string, directory bool) (*os.File, os.FileInfo, string, error) {
	before, err := root.Lstat(name)
	if err != nil {
		return nil, nil, "", err
	}
	if isSnapshotReparsePoint(before) || directory && !before.IsDir() || !directory && !before.Mode().IsRegular() {
		return nil, nil, "", errRecycleUnsafe
	}
	file, err := root.Open(name)
	if err != nil {
		return nil, nil, "", err
	}
	opened, err := file.Stat()
	if err != nil || !os.SameFile(before, opened) {
		file.Close()
		return nil, nil, "", errRecycleUnsafe
	}
	identity, err := recycleIdentity(file, !directory)
	if err != nil {
		file.Close()
		return nil, nil, "", err
	}
	return file, opened, identity, nil
}

// recycleBinRoot 打开同卷私有目录，避免跟随链接或进入独立挂载。
func recycleBinRoot(parent *os.Root, mounts []downloadMount, create bool) (*os.Root, *os.File, error) {
	absolute := filepath.Join(parent.Name(), recycleDirectoryName)
	if recycleMounted(mounts, absolute) {
		return nil, nil, errRecycleUnsafe
	}
	if create {
		if err := parent.Mkdir(recycleDirectoryName, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return nil, nil, err
		}
	}
	dir, info, _, err := openRecycleObject(parent, recycleDirectoryName, true)
	if err != nil {
		return nil, nil, err
	}
	if runtime.GOOS != "windows" && info.Mode().Perm()&0077 != 0 {
		dir.Close()
		return nil, nil, errRecycleUnsafe
	}
	root, err := parent.OpenRoot(recycleDirectoryName)
	if err != nil {
		dir.Close()
		return nil, nil, err
	}
	rootInfo, err := root.Stat(".")
	if err != nil || !os.SameFile(info, rootInfo) {
		root.Close()
		dir.Close()
		return nil, nil, errRecycleUnsafe
	}
	return root, dir, nil
}

// openStoredRecycleBin 拒绝替换过的回收目录，防止失联或外部清除被误报为永久删除成功。
func openStoredRecycleBin(parent *os.Root, mounts []downloadMount, entry recycleEntry) (*os.Root, *os.File, error) {
	if !validRecycleToken(entry.token) || recycleMounted(mounts, filepath.Join(parent.Name(), recycleDirectoryName, entry.token)) {
		return nil, nil, errRecycleUnsafe
	}
	root, dir, err := recycleBinRoot(parent, mounts, false)
	if err != nil {
		return nil, nil, err
	}
	id, err := recycleIdentity(dir, false)
	if err != nil || entry.binIdentity != id {
		root.Close()
		dir.Close()
		return nil, nil, errRecycleUnsafe
	}
	return root, dir, nil
}

// recycleComicManifest 列出直属图片及其身份，不递归访问任何未知或已挂载的子项。
func recycleComicManifest(root *os.Root, name string) ([]recyclePage, int64, int64, error) {
	dir, info, _, err := openRecycleObject(root, name, true)
	if err != nil {
		return nil, 0, 0, err
	}
	defer dir.Close()
	pages, err := root.OpenRoot(name)
	if err != nil {
		return nil, 0, 0, err
	}
	defer pages.Close()
	pageRoot, err := pages.Stat(".")
	if err != nil || !os.SameFile(info, pageRoot) {
		return nil, 0, 0, errRecycleUnsafe
	}
	const maxPages = 10000 // 单次回收可处理的图片数量上限，避免无界遍历及内存增长。
	children, err := dir.ReadDir(maxPages + 1)
	if err != nil && !errors.Is(err, io.EOF) || len(children) > maxPages {
		return nil, 0, 0, errRecycleUnsafe
	}
	var manifest []recyclePage
	var size, newest int64
	for _, child := range children {
		if !isImage(child.Name()) {
			return nil, 0, 0, errRecycleUnsafe
		}
		page, pageInfo, identity, pageErr := openRecycleObject(pages, child.Name(), false)
		if pageErr != nil {
			return nil, 0, 0, pageErr
		}
		page.Close()
		manifest = append(manifest, recyclePage{Name: child.Name(), Identity: identity, Size: pageInfo.Size(), ModTime: pageInfo.ModTime().UnixNano()})
		size += pageInfo.Size()
		if newest < pageInfo.ModTime().UnixNano() {
			newest = pageInfo.ModTime().UnixNano()
		}
	}
	return manifest, size, newest, nil
}
