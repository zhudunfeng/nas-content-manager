package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"unicode/utf8"

	"nas-content-manager/internal/collectioncontract"
)

// collectionHistoricalRoots 在查询关闭后返回历史发布根，保留停用后的只读媒体可用性。
func (a *App) collectionHistoricalRoots(ctx context.Context) ([]string, error) {
	rows, err := a.db.QueryContext(ctx, "SELECT DISTINCT local_root FROM collection_tasks WHERE local_root<>'' AND kind<>'bt' LIMIT 256")
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := []string{}
	for rows.Next() {
		var root string
		if err = rows.Scan(&root); err != nil {
			return nil, err
		}
		if filepath.IsAbs(root) {
			out = append(out, root)
		}
	}
	return out, rows.Err()
}

// addCollectionGate 登记全部收集产物的门禁路径，按调用范围决定是否预读清单。
func (a *App) addCollectionGate(ctx context.Context, gate *downloadGate, roots map[string]bool, lazy bool) error {
	if a.config.Collection.ReadRoot != "" {
		roots[a.config.Collection.ReadRoot] = true
	}
	columns := "id,local_root,final_path,ready,kind,content_type,title"
	if !lazy {
		columns += ",files,plan"
	}
	rows, err := a.db.QueryContext(ctx, "SELECT "+columns+" FROM collection_tasks WHERE local_root<>'' AND kind<>'bt'")
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var id, root, final, body, kind, contentType, title, plan string
		var ready bool
		values := []any{&id, &root, &final, &ready, &kind, &contentType, &title}
		if !lazy {
			values = append(values, &body, &plan)
		}
		if err = rows.Scan(values...); err != nil {
			return err
		}
		if !filepath.IsAbs(root) || final != filepath.Join(root, "complete", id) || !validDownloadUUID(id) {
			return fmt.Errorf("收集发布路径记录异常")
		}
		p := &downloadPublication{root: root, final: final, staging: filepath.Join(root, "staging", id), ready: ready, ctx: ctx, app: a, id: "collection-" + id, collection: id}
		p.sourceTitle = collectionAcquiredTitle(kind, contentType, title)
		p.titleType = contentType
		if !lazy {
			if err = p.setCollectionFiles(body, kind, plan); err != nil {
				return err
			}
		}
		roots[root] = true
		gate.tasks[p.id] = p
		gate.finals[downloadPathKey(final)] = p
	}
	return rows.Err()
}

// loadCollectionFiles 在首次命中时读取该任务的当前发布清单，冻结、移除或迁移后的任务不能提供旧清单。
func (p *downloadPublication) loadCollectionFiles() error {
	var body, kind, plan string
	err := p.app.db.QueryRowContext(p.ctx, "SELECT files,kind,plan FROM collection_tasks WHERE id=? AND local_root=? AND final_path=? AND kind<>'bt' AND ready=1", p.collection, p.root, p.final).Scan(&body, &kind, &plan)
	if errors.Is(err, sql.ErrNoRows) {
		// 目录事实读取后又被撤销时，拒绝当前任务，允许导航继续核对其他候选。
		p.ready = false
		p.loaded = true
		return nil
	}
	if err != nil {
		return publicationReadError(err, "无法读取收集发布清单")
	}
	return p.setCollectionFiles(body, kind, plan)
}

// setCollectionFiles 校验采集预算和文件相对路径，生成精确的文件与祖先目录索引。
func (p *downloadPublication) setCollectionFiles(body string, kind string, plan string) error {
	var files []CollectionFile
	if json.Unmarshal([]byte(body), &files) != nil {
		return fmt.Errorf("收集发布清单异常")
	}
	maxFiles := 10000
	if (kind == "jmcomic" || kind == "uav") && len(files) > 0 {
		var frozen collectionPlan
		if json.Unmarshal([]byte(plan), &frozen) != nil {
			return fmt.Errorf("收集发布计划异常")
		}
		if frozen.ExecutionBudget != nil {
			if !collectionValidExecutionBudget(frozen.ExecutionBudget, collectioncontract.OperationRequest{Kind: kind, MaxFiles: 100000}) {
				return fmt.Errorf("收集发布实际预算异常")
			}
			maxFiles = frozen.ExecutionBudget.MaxFiles
		}
	}
	if len(files) > maxFiles {
		return fmt.Errorf("收集发布清单异常")
	}
	p.files = make(map[string]downloadGateFile, len(files))
	p.dirs = make(map[string]bool)
	for _, file := range files {
		if file.Removed {
			continue
		}
		if _, err := collectionRelative(file.Path); err != nil || file.Path == "" {
			return fmt.Errorf("收集发布文件路径异常")
		}
		relative := filepath.FromSlash(file.Path)
		p.files[downloadPathKey(relative)] = downloadGateFile{size: file.Size, modTime: file.ModTime}
		for dir := filepath.Dir(relative); dir != "."; dir = filepath.Dir(dir) {
			p.dirs[downloadPathKey(dir)] = true
		}
	}
	// 全部产物已回收时不再授权成品根，避免同名重建目录沿用旧发布权限。
	if len(p.files) > 0 {
		p.dirs[downloadPathKey(".")] = true
	}
	p.loaded = true
	return nil
}

// collectionAcquiredTitle 保留固定插件获取时的有效主标题，异常历史记录回退到原有文件命名。
func collectionAcquiredTitle(kind string, contentType string, title string) string {
	limit := 512
	if kind == "uav" && contentType == "video" {
		limit = 1200
	} else if kind != "jmcomic" || contentType != "comic" {
		return ""
	}
	if !utf8.ValidString(title) || len(title) > limit || strings.TrimSpace(title) == "" || strings.Contains(title, "://") {
		return ""
	}
	for _, character := range title {
		if character < 32 || character == 127 {
			return ""
		}
	}
	return title
}

// syncCollectionTitles 仅修正已验证发布清单实际覆盖的插件作品名称，保留条目和用户状态。
func (a *App) syncCollectionTitles(ctx context.Context, task collectionTaskRecord) error {
	title := collectionAcquiredTitle(task.Kind, task.ContentType, task.Title)
	if title == "" || !task.Ready || task.LibraryID <= 0 || task.FinalPath != filepath.Join(task.LocalRoot, "complete", task.ID) {
		return nil
	}
	a.recycleMu.RLock()
	defer a.recycleMu.RUnlock()
	library, err := a.libraryByID(task.LibraryID)
	if err != nil || library.Type != task.ContentType || !within(library.Path, task.FinalPath) {
		return nil
	}
	targets := collectionImportTargets(task, library)
	versions := map[string]int64{}
	for _, file := range task.Files {
		if file.Removed {
			continue
		}
		if task.ContentType == "comic" && !isImage(file.Path) || task.ContentType == "video" && !matchesType("video", file.Path) {
			continue
		}
		relative, pathErr := filepath.Rel(library.Path, filepath.Join(task.FinalPath, filepath.FromSlash(file.Path)))
		if pathErr != nil {
			return pathErr
		}
		if task.ContentType == "comic" {
			relative = filepath.Dir(relative)
		}
		relative = filepath.ToSlash(relative)
		if file.ModTime > versions[relative] {
			versions[relative] = file.ModTime
		}
	}
	_, covered, err := a.collectionCovered(ctx, library.ID, targets, versions)
	if err != nil || !covered {
		return err
	}
	// 只在短事务内改标题；路径、版本和回收状态再次匹配，防止旧快照覆盖新事实。
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var changed int64
	for relative, size := range targets {
		result, updateErr := tx.ExecContext(ctx, `UPDATE items SET title=?,updated_at=? WHERE library_id=? AND relative_path=? AND size=? AND mod_time=? AND type=? AND is_dir=? AND missing=0 AND title<>? AND `+activeRecycleItem("items")+` AND EXISTS(SELECT 1 FROM collection_tasks WHERE id=? AND revision=? AND ready=1 AND library_id=? AND title=? AND kind=? AND content_type=? AND final_path=? AND local_root=?)`, title, now(), library.ID, relative, size, versions[relative], task.ContentType, task.ContentType == "comic", title, task.ID, task.Revision, library.ID, title, task.Kind, task.ContentType, task.FinalPath, task.LocalRoot)
		if updateErr != nil {
			return updateErr
		}
		count, countErr := result.RowsAffected()
		if countErr != nil {
			return countErr
		}
		changed += count
	}
	if err = tx.Commit(); err != nil {
		return err
	}
	if changed > 0 {
		a.logger.InfoContext(ctx, "收集入库名称已按获取标题同步", "task", task.ID, "kind", task.Kind, "libraryId", library.ID, "count", changed)
	}
	return nil
}

// ensureCollectionLibrary 仅使用已授权目标，已删除的绑定库不能静默重建。
func (a *App) ensureCollectionLibrary(ctx context.Context, t *collectionTaskRecord) (Library, error) {
	a.recycleMu.Lock()
	defer a.recycleMu.Unlock()
	if t.LibraryID > 0 {
		library, err := a.libraryByID(t.LibraryID)
		if err != nil || library.Type != t.ContentType || !within(library.Path, t.FinalPath) {
			return Library{}, fmt.Errorf("目标媒体库已删除或目录、类型不匹配，请登记原路径后重试")
		}
		return library, nil
	}
	if !t.CreateLibrary {
		return Library{}, fmt.Errorf("未授权创建目标媒体库")
	}
	path := t.FinalPath
	if t.Kind != "register" {
		path = filepath.Join(t.LocalRoot, "complete")
	}
	if _, err := a.readableDirectory(path); err != nil {
		return Library{}, fmt.Errorf("目标目录未通过只读媒体边界检查")
	}
	// 建库与持久绑定在同一短事务中完成，后续扫描失败不会产生另一份库。
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return Library{}, err
	}
	defer tx.Rollback()
	id, err := importMappingBoundTarget(ctx, tx, *t)
	if err != nil {
		return Library{}, err
	}
	if id > 0 {
		var kind, registered string
		if tx.QueryRowContext(ctx, "SELECT type,path FROM libraries WHERE id=?", id).Scan(&kind, &registered) != nil || kind != t.ContentType || !within(registered, path) {
			return Library{}, fmt.Errorf("自动入库已绑定目标被删除或不兼容，请重新确认映射")
		}
	} else {
		if _, err = tx.ExecContext(ctx, "INSERT OR IGNORE INTO libraries(name,type,path) VALUES(?,?,?)", "收集 · "+map[string]string{"video": "视频", "music": "音乐", "image": "图片", "comic": "漫画", "novel": "小说"}[t.ContentType], t.ContentType, path); err != nil {
			return Library{}, err
		}
		if err = tx.QueryRowContext(ctx, "SELECT id FROM libraries WHERE type=? AND path=?", t.ContentType, path).Scan(&id); err != nil {
			return Library{}, err
		}
	}
	result, err := tx.ExecContext(ctx, "UPDATE collection_tasks SET library_id=?,revision=revision+1,updated_at=? WHERE id=? AND revision=? AND library_id=0", id, now(), t.ID, t.Revision)
	if err != nil {
		return Library{}, err
	}
	n, _ := result.RowsAffected()
	if n != 1 {
		return Library{}, fmt.Errorf("目标库绑定发生冲突")
	}
	if err = bindImportMappingLibrary(ctx, tx, *t, id); err != nil {
		return Library{}, err
	}
	boundTask := *t
	boundTask.LibraryID = id
	if err = bindRememberedCollectionTarget(ctx, tx, boundTask); err != nil {
		return Library{}, err
	}
	if err = tx.Commit(); err != nil {
		return Library{}, err
	}
	t.LibraryID = id
	t.Revision++
	return a.libraryByID(id)
}

// collectionImportTargets 形成实际扫描覆盖清单，目录漫画按直接图片合并。
func collectionImportTargets(t collectionTaskRecord, library Library) map[string]int64 {
	targets := map[string]int64{}
	for _, file := range t.Files {
		if file.Removed {
			continue
		}
		absolute := filepath.Join(t.FinalPath, filepath.FromSlash(file.Path))
		relative, err := filepath.Rel(library.Path, absolute)
		if err != nil || !within(library.Path, absolute) {
			continue
		}
		relative = filepath.ToSlash(relative)
		if t.ContentType == "comic" && isImage(file.Path) {
			parent := filepath.ToSlash(filepath.Dir(relative))
			targets[parent] += file.Size
		} else if matchesType(t.ContentType, file.Path) {
			targets[relative] = file.Size
		}
	}
	return targets
}

// collectionScanDirectories 将实际覆盖目标映射为需要扫描的最小目录集合。
func collectionScanDirectories(targets map[string]int64, contentType string, libraryPath string) ([]string, error) {
	unique := make(map[string]struct{}, len(targets))
	directories := make([]string, 0, len(targets))
	for relativePath := range targets {
		directory := relativePath
		if contentType != "comic" {
			directory = filepath.ToSlash(filepath.Dir(filepath.FromSlash(relativePath)))
		} else {
			// 目录漫画以目录本身为目标，CBZ 漫画则扫描归档所在目录。
			info, err := os.Lstat(filepath.Join(libraryPath, filepath.FromSlash(relativePath)))
			if err != nil {
				return nil, fmt.Errorf("读取采集漫画目标失败: %w", err)
			}
			if !info.IsDir() {
				directory = filepath.ToSlash(filepath.Dir(filepath.FromSlash(relativePath)))
			}
		}
		if directory == "" {
			directory = "."
		}
		if _, exists := unique[directory]; exists {
			continue
		}
		unique[directory] = struct{}{}
		directories = append(directories, directory)
	}
	sort.Strings(directories)
	minimal := make([]string, 0, len(directories))
	for _, directory := range directories {
		covered := false
		for _, parent := range minimal {
			if parent == "." || strings.HasPrefix(directory, parent+"/") {
				covered = true
				break
			}
		}
		if !covered {
			minimal = append(minimal, directory)
		}
	}
	return minimal, nil
}

// collectionCovered 核对每个预期条目及版本，不能把无关扫描完成当作入库成功。
func (a *App) collectionCovered(ctx context.Context, library int64, targets map[string]int64, versions ...map[string]int64) ([]int64, bool, error) {
	ids := []int64{}
	if len(targets) == 0 {
		return ids, false, nil
	}
	for path, size := range targets {
		var id, actual, modTime int64
		err := a.db.QueryRowContext(ctx, "SELECT id,size,mod_time FROM items WHERE library_id=? AND relative_path=? AND missing=0 AND "+activeRecycleItem("items"), library, path).Scan(&id, &actual, &modTime)
		if err == sql.ErrNoRows || err == nil && (actual != size || len(versions) > 0 && modTime != versions[0][path]) {
			return ids, false, nil
		}
		if err != nil {
			return ids, false, err
		}
		ids = append(ids, id)
	}
	return ids, true, nil
}

// importCollectionTask 复用唯一活动扫描并核对实际条目，最多安排一次补扫。
func (a *App) importCollectionTask(ctx context.Context, t collectionTaskRecord) {
	if !t.Ready {
		return
	}
	root, relative := t.LocalRoot, "complete/"+t.ID
	if t.Kind == "register" {
		root = t.FinalPath
		relative = ""
	}
	if _, err := a.collectionValidateTaskFiles(t, root, relative, t.Files, t.ContentType); err != nil {
		t.Ready = false
		_ = a.collectionSetState(ctx, &t, "reconciliation_required", "failed", "入库前文件版本复核失败，请重新预览或恢复原产物")
		return
	}
	library, err := a.ensureCollectionLibrary(ctx, &t)
	if err != nil {
		_ = a.collectionSetState(ctx, &t, "importing", "failed", "目标媒体库不可用，请检查原目录和绑定后重试入库")
		return
	}
	targets := collectionImportTargets(t, library)
	versions := map[string]int64{}
	for _, file := range t.Files {
		if file.Removed {
			continue
		}
		absolute := filepath.Join(t.FinalPath, filepath.FromSlash(file.Path))
		rel, e := filepath.Rel(library.Path, absolute)
		if e != nil {
			continue
		}
		rel = filepath.ToSlash(rel)
		if t.ContentType == "comic" && isImage(file.Path) {
			rel = filepath.ToSlash(filepath.Dir(rel))
		}
		if file.ModTime > versions[rel] {
			versions[rel] = file.ModTime
		}
	}
	ids, covered, err := a.collectionCovered(ctx, library.ID, targets, versions)
	if err != nil {
		return
	}
	if covered {
		if err = a.syncCollectionTitles(ctx, t); err != nil {
			return
		}
		if err = a.syncCollectionComicChapters(ctx, t); err != nil {
			a.logger.WarnContext(ctx, "漫画章节关联暂未完成", "taskId", t.ID)
			return
		}
		t.ItemIDs = ids
		_ = a.collectionSetState(ctx, &t, "completed", "imported", "获取与媒体入库均已确认完成")
		return
	}
	if len(targets) == 0 {
		// 只有完整清单均有管理员处置事实时，空投影才代表有效的已入库状态。
		allRemoved := len(t.Files) > 0
		for _, file := range t.Files {
			allRemoved = allRemoved && file.Removed
		}
		if allRemoved {
			t.ItemIDs = []int64{}
			_ = a.collectionSetState(ctx, &t, "completed", "imported", "已发布内容已由管理员移入回收站或永久清理")
		} else {
			_ = a.collectionSetState(ctx, &t, "importing", "failed", "该任务没有可扫描的目标媒体条目，文件已保留")
		}
		return
	}
	var plan collectionPlan
	_ = json.Unmarshal([]byte(t.Plan), &plan)
	if t.JobID > 0 {
		var status string
		err = a.db.QueryRowContext(ctx, "SELECT status FROM jobs WHERE id=? AND library_id=?", t.JobID, library.ID).Scan(&status)
		if err != nil && err != sql.ErrNoRows {
			return
		}
		if status == "queued" || status == "running" {
			_ = a.collectionSetState(ctx, &t, "importing", map[bool]string{true: "scanning", false: "queued"}[status == "running"], "等待媒体扫描实际覆盖已发布文件")
			return
		}
		if status == "failed" || status == "cancelled" || plan.ScanAttempts >= 2 {
			_ = a.collectionSetState(ctx, &t, "importing", "failed", "扫描未覆盖全部产物，请检查扫描任务后单独重试入库")
			return
		}
	}
	// 按已发布清单推导目录范围，避免导入任务触发整库遍历。
	directories, err := collectionScanDirectories(targets, t.ContentType, library.Path)
	if err != nil {
		return
	}
	job, err := a.enqueueIncrementalScans(library.ID, directories)
	if err != nil {
		return
	}
	a.logger.InfoContext(ctx, "采集入库已安排目标目录增量扫描", "taskId", t.ID, "libraryId", library.ID, "jobId", job.ID, "directories", len(directories))
	plan.ScanAttempts++
	t.Plan = collectionJSON(plan)
	t.JobID = job.ID
	t.State = "importing"
	t.ImportState = "queued"
	t.Message = "已安排媒体扫描，获取阶段已完成"
	if a.persistCollectionTask(ctx, &t) == nil {
		a.collectionEvent(ctx, t.ID, "importing", t.Message)
	}
}

// collectionSafeMessage 去除来源标题中的控制字符和过长文本。
func collectionSafeMessage(value string) string {
	value = strings.Map(func(r rune) rune {
		if r < 32 || r == 127 {
			return -1
		}
		return r
	}, value)
	if len(value) > 512 {
		value = string([]rune(value)[:min(128, len([]rune(value)))])
	}
	return strings.TrimSpace(value)
}
