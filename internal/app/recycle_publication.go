package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"path/filepath"
	"strings"
)

// recyclePublication 将媒体路径及绑定挂载别名映射到精确的成品任务。
func (g *downloadGate) recyclePublication(source string) (*downloadPublication, string) {
	// find 仅沿任务成品祖先查找，不扩展目录授权范围。
	find := func(path string) *downloadPublication {
		// 只接受任务成品本身及后代，不能放行 complete、staging 或受管根目录。
		for current := path; ; current = filepath.Dir(current) {
			if publication := g.finals[downloadPathKey(current)]; publication != nil {
				return publication
			}
			if filepath.Dir(current) == current {
				return nil
			}
		}
	}
	if publication := find(source); publication != nil {
		return publication, source
	}
	device, physical := downloadPhysicalPath(g.mounts, source)
	for _, root := range g.roots {
		otherDevice, otherPhysical := downloadPhysicalPath(g.mounts, root)
		if device != "" && device == otherDevice && within(otherPhysical, physical) {
			relative, _ := filepath.Rel(otherPhysical, physical)
			logical := filepath.Join(root, relative)
			if publication := find(logical); publication != nil {
				return publication, logical
			}
		}
	}
	if parent, alias := g.resolveAlias(filepath.Dir(source)); alias {
		logical := filepath.Join(parent, filepath.Base(source))
		return find(logical), logical
	}
	return nil, source
}

// recyclePublishedFiles 将回收时核验的文件版本映射为任务成品内的精确相对路径。
func recyclePublishedFiles(entry recycleEntry, source string, publication *downloadPublication) (map[string]recyclePage, error) {
	relative, err := filepath.Rel(publication.final, source)
	if err != nil || !filepath.IsLocal(relative) {
		return nil, errRecycleUnsafe
	}
	files := make(map[string]recyclePage, len(entry.manifest))
	for _, page := range entry.manifest {
		name := relative
		if entry.directory {
			name = filepath.Join(relative, page.Name)
		}
		files[downloadPathKey(name)] = page
	}
	return files, nil
}

// updateRecyclePublication 在回收意图的同一事务中更新文件处置账本，保留冻结的下载选集。
func (a *App) updateRecyclePublication(ctx context.Context, tx *sql.Tx, entry recycleEntry, removed bool) error {
	source := filepath.Join(entry.libraryPath, filepath.FromSlash(entry.RelativePath))
	// 此时事务已占用唯一 SQLite 连接，只从先前路径中定位任务，不能重新加载门禁。
	rows, err := tx.QueryContext(ctx, "SELECT id,local_root,final_path FROM downloads UNION ALL SELECT 'collection-'||id,local_root,final_path FROM collection_tasks WHERE kind<>'bt' AND local_root<>''")
	if err != nil {
		return err
	}
	gate := &downloadGate{finals: map[string]*downloadPublication{}, aliases: map[string]string{}}
	for rows.Next() {
		publication := &downloadPublication{}
		if err = rows.Scan(&publication.id, &publication.root, &publication.final); err != nil {
			break
		}
		gate.finals[downloadPathKey(publication.final)] = publication
		gate.roots = append(gate.roots, publication.root)
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return err
	}
	gate.mounts, err = loadDownloadMounts()
	if err != nil {
		return err
	}
	publication, logical := gate.recyclePublication(source)
	if publication == nil {
		return nil // 普通媒体和本地上传沿用原回收流程，没有下载或采集处置记录。
	}
	files, err := recyclePublishedFiles(entry, logical, publication)
	if err != nil {
		return err
	}
	if strings.HasPrefix(publication.id, "collection-") {
		id := strings.TrimPrefix(publication.id, "collection-")
		task, readErr := scanCollectionTask(tx.QueryRowContext(ctx, collectionSelect+" WHERE id=?", id))
		if readErr != nil {
			return errRecycleManaged
		}
		if removed && !task.Ready {
			return errRecycleManaged
		}
		matched := 0
		for index, file := range task.Files {
			page, exists := files[downloadPathKey(filepath.FromSlash(file.Path))]
			if !exists {
				continue
			}
			if file.Size != page.Size || file.ModTime != page.ModTime {
				return errRecycleChanged
			}
			task.Files[index].Removed = removed
			matched++
		}
		if matched != len(files) {
			return errRecycleManaged
		}
		_, err = tx.ExecContext(ctx, "UPDATE collection_tasks SET files=?,revision=revision+1,updated_at=? WHERE id=? AND revision=?", collectionJSON(task.Files), now(), id, task.Revision)
		return err
	}
	download, err := scanDownload(tx.QueryRowContext(ctx, downloadSelect+" WHERE id=?", publication.id))
	if err != nil {
		return errRecycleManaged
	}
	if removed && !download.Ready {
		return errRecycleManaged
	}
	rows, err = tx.QueryContext(ctx, "SELECT file_index,relative_path,size_bytes,mod_time FROM download_files WHERE download_id=? AND version=? AND selected=1", download.ID, download.ManifestVersion)
	if err != nil {
		return err
	}
	indices := []int{}
	for rows.Next() {
		var index int
		var relative string
		var size, modTime int64
		if err = rows.Scan(&index, &relative, &size, &modTime); err != nil {
			break
		}
		if page, exists := files[downloadPathKey(filepath.FromSlash(relative))]; exists {
			if page.Size != size || page.ModTime != modTime {
				err = errRecycleChanged
				break
			}
			indices = append(indices, index)
		}
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return err
	}
	if len(indices) != len(files) {
		return errRecycleManaged
	}
	for _, index := range indices {
		key := fmt.Sprintf("media-remove:%s:%d:%d", download.ID, download.ManifestVersion, index)
		if removed {
			payload, marshalErr := json.Marshal(struct {
				Version int `json:"version"` // 冻结的下载清单版本。
				Index   int `json:"index"`   // 引擎文件编号。
			}{download.ManifestVersion, index})
			if marshalErr != nil {
				return marshalErr
			}
			_, err = tx.ExecContext(ctx, "INSERT OR IGNORE INTO download_operations(request_id,download_id,revision,kind,payload,status,created_at,updated_at) VALUES(?,?,?,'media_remove',?,'completed',?,?)", key, download.ID, download.Revision, string(payload), now(), now())
		} else {
			_, err = tx.ExecContext(ctx, "DELETE FROM download_operations WHERE request_id=? AND kind='media_remove' AND status='completed'", key)
		}
		if err != nil {
			return err
		}
	}
	_, err = tx.ExecContext(ctx, "UPDATE downloads SET revision=revision+1,updated_at=? WHERE id=? AND revision=?", now(), download.ID, download.Revision)
	return err
}
