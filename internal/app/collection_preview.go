package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"io/fs"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"nas-content-manager/internal/collectioncontract"
)

// collectionLocalDirectory 将来源根编号映射到已授权本地只读目录。
func (a *App) collectionLocalDirectory(s CollectionSource, child string) (string, error) {
	if !strings.HasPrefix(s.RootID, "media-") {
		return "", collectionProblem(400, "该来源未选择主服务授权的本地目录")
	}
	index, err := strconv.Atoi(strings.TrimPrefix(s.RootID, "media-"))
	if err != nil || index < 0 || index >= len(a.config.MediaRoots) {
		return "", collectionProblem(400, "本地来源根已失效，请重新选择")
	}
	sub, err := collectionRelative(child)
	if err != nil {
		return "", err
	}
	combined := filepath.Join(a.config.MediaRoots[index], filepath.FromSlash(s.Path), filepath.FromSlash(sub))
	canonical, err := a.readableDirectory(combined)
	if err != nil {
		return "", collectionProblem(400, "来源目录不可读或未通过媒体边界检查")
	}
	if !within(a.config.MediaRoots[index], canonical) {
		return "", collectionProblem(400, "来源目录越过所选根")
	}
	return canonical, nil
}

// collectionLocalPreview 有界扫描常规媒体文件，不修改原文件和标签。
func (a *App) collectionLocalPreview(ctx context.Context, root string) ([]CollectionFile, int64, []string, error) {
	files := []CollectionFile{}
	warnings := []string{}
	gate, err := a.loadDownloadGate(ctx)
	if err != nil {
		return nil, 0, nil, err
	}
	var total int64
	visited := 0
	unsupported := 0
	err = filepath.WalkDir(root, func(p string, entry fs.DirEntry, walkErr error) error {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		if walkErr != nil {
			return collectionProblem(400, "预览目录中存在无法读取的文件")
		}
		visited++
		if visited > 20000 {
			return collectionProblem(413, "目录预览超过 20000 个条目，请选择更小的子目录")
		}
		if entry.Type()&os.ModeSymlink != 0 {
			return collectionProblem(400, "目录包含链接，请选择不含链接的媒体目录")
		}
		if entry.IsDir() {
			allowed, e := gate.allow(p, true)
			if e != nil {
				return e
			}
			if !allowed {
				return filepath.SkipDir
			}
			return nil
		}
		info, e := entry.Info()
		if e != nil || !info.Mode().IsRegular() {
			return collectionProblem(400, "目录包含无法读取的非常规文件")
		}
		allowed, e := gate.allow(p, false)
		if e != nil {
			return e
		}
		if !allowed {
			return nil
		}
		supported := false
		for _, kind := range []string{"video", "music", "image", "comic", "novel"} {
			if matchesType(kind, p) {
				supported = true
				break
			}
		}
		if !supported {
			unsupported++
			return nil
		}
		relative, e := filepath.Rel(root, p)
		if e != nil {
			return e
		}
		relative = filepath.ToSlash(relative)
		if _, e = collectionRelative(relative); e != nil {
			return e
		}
		if len(files) >= a.config.Collection.MaxFiles || info.Size() > a.config.Collection.MaxBytes-total {
			return collectionProblem(413, "目录超过收集文件数量或总字节预算")
		}
		total += info.Size()
		files = append(files, CollectionFile{Path: relative, Size: info.Size(), ModTime: info.ModTime().UnixNano()})
		return nil
	})
	if unsupported > 0 {
		warnings = append(warnings, fmt.Sprintf("已跳过 %d 个不支持的文件；原文件保持不变", unsupported))
	}
	if len(files) == 0 && err == nil {
		err = collectionProblem(422, "该目录没有可登记的受支持媒体文件")
	}
	return files, total, warnings, err
}

// collectionPreviewInput 描述同步与异步预览共享的严格入参。
type collectionPreviewInput struct {
	SourceID    string                `json:"sourceId"`    /* 来源编号。 */
	URL         string                `json:"url"`         /* 单条网页链接。 */
	Path        string                `json:"path"`        /* 来源内相对路径。 */
	Profile     string                `json:"profile"`     /* 网页video/audio输出，固定插件只用其内容规格。 */
	Mode        string                `json:"mode"`        /* register/copy。 */
	AlbumID     string                `json:"albumId"`     /* JMComic 固定漫画编号。 */
	UAVSite     string                `json:"uavSite"`     /* UAV 固定站点标识。 */
	VideoID     string                `json:"videoId"`     /* 所选固定站点的视频编号。 */
	ChapterIDs  []string              `json:"chapterIds"`  /* 漫画显式选章，空表示全本。 */
	Incremental bool                  `json:"incremental"` /* 在指定入库目标中排除已入库或受理的漫画章节。 */
	LibraryID   int64                 `json:"libraryId"`   /* 增量预览的已有漫画库，零表示默认建库目标。 */
	UAVOptions  *collectionUAVOptions `json:"uavOptions"`  /* 不包含秘密字段的固定视频选择。 */
	UAVURL      string                `json:"uavUrl"`      /* 上游固定适配器的单视频入口。 */
}

// collectionCreatePreview 建立有时效且绑定来源版本的服务器预览。
func (a *App) collectionCreatePreview(w http.ResponseWriter, r *http.Request) {
	var input collectionPreviewInput
	if !decodeJSON(w, r, &input) {
		return
	}
	if r.Header.Get("Prefer") == "respond-async" && input.AlbumID != "" {
		a.collectionStartPreview(w, r, input)
		return
	}
	preview, err := a.collectionBuildPreview(r.Context(), input)
	if err != nil {
		collectionFail(w, err)
		return
	}
	respond(w, http.StatusOK, map[string]any{"preview": preview})
}

// collectionBuildPreview 核验来源与目录，并持久化供任务受理使用的预览快照。
func (a *App) collectionBuildPreview(ctx context.Context, input collectionPreviewInput) (CollectionPreview, error) {
	s, err := a.collectionSourceByID(ctx, input.SourceID)
	if err != nil {
		return CollectionPreview{}, collectionProblem(404, "收集来源不存在")
	}
	if !s.Enabled {
		return CollectionPreview{}, collectionProblem(409, "来源已停用")
	}
	if input.LibraryID < 0 || input.LibraryID != 0 && !input.Incremental || input.Incremental && s.Kind != "jmcomic" {
		return CollectionPreview{}, collectionProblem(400, "增量预览的漫画来源或入库目标无效")
	}
	if s.Kind == "jmcomic" {
		if err = collectioncontract.ValidateJMComicChapters(input.ChapterIDs); err != nil {
			return CollectionPreview{}, collectionProblem(400, err.Error())
		}
		if !collectioncontract.ValidJMComicAlbumID(input.AlbumID) || input.URL != "" || input.Path != "" || (input.Profile != "" && input.Profile != "comic") {
			return CollectionPreview{}, collectionProblem(400, "漫画插件只接受正整数漫画编号")
		}
		input.Profile = "comic"
	} else if input.AlbumID != "" || len(input.ChapterIDs) > 0 {
		return CollectionPreview{}, collectionProblem(400, "漫画编号只能用于漫画插件来源")
	}
	var uavOptions *collectioncontract.UAVOptions
	if s.Kind == "uav" {
		input.VideoID, input.UAVURL, err = collectioncontract.NormalizeUAVTarget(input.UAVSite, input.VideoID, input.UAVURL)
		if err != nil || input.URL != "" || input.Path != "" || (input.Profile != "" && input.Profile != "video") {
			return CollectionPreview{}, collectionProblem(400, "视频插件只接受固定站点和有效视频编号")
		}
		input.Profile = "video"
		// 先校验公开选择与来源会话，再发出执行端能力探针，避免无效意图触发任何网络工作。
		uavOptions, err = a.collectionUAVOptionsForSource(ctx, s, input.UAVSite, input.UAVOptions)
		if err != nil {
			return CollectionPreview{}, err
		}
	} else if input.UAVSite != "" || input.VideoID != "" || input.UAVURL != "" || input.UAVOptions != nil {
		return CollectionPreview{}, collectionProblem(400, "视频站点和编号只能用于视频插件来源")
	}
	if _, err = collectionRelative(input.Path); err != nil {
		return CollectionPreview{}, err
	}
	if input.Profile == "" {
		input.Profile = s.OutputProfile
	}
	if input.Profile == "" {
		input.Profile = "video"
	}
	if input.Profile != "video" && input.Profile != "audio" && !(s.Kind == "jmcomic" && input.Profile == "comic") {
		return CollectionPreview{}, collectionProblem(400, "输出规格必须为视频或音频")
	}
	if input.Mode == "" {
		input.Mode = "register"
	}
	if input.Mode != "register" && input.Mode != "copy" {
		return CollectionPreview{}, collectionProblem(400, "导入模式无效")
	}
	id, err := newDownloadUUID()
	if err != nil {
		return CollectionPreview{}, err
	}
	p := CollectionPreview{ID: id, SourceID: s.ID, Title: s.Name, Profile: input.Profile, Files: []CollectionFile{}, Formats: []CollectionFormat{}, Warnings: []string{}, ExpiresAt: collectionFuture(15)}
	private := collectionPrivate{SourceRevision: s.Revision}
	var jmcomicAddressStatus *collectioncontract.JMComicAddressStatus // 只持久至来源的观测快照，不参与预览和任务身份。
	private.TargetMode = input.Mode
	if s.Kind == "web" || s.Kind == "jmcomic" || s.Kind == "uav" {
		private.TargetMode = "acquire"
	}
	if (s.Kind == "local" || s.Kind == "external") && input.Mode == "register" {
		private.LocalPath, err = a.collectionLocalDirectory(s, input.Path)
		if err == nil {
			p.Files, p.TotalBytes, p.Warnings, err = a.collectionLocalPreview(ctx, private.LocalPath)
		}
		p.Kind = "register"
		p.Title = filepath.Base(private.LocalPath)
		private.Identity = collectionDigest("register\x00" + private.LocalPath + "\x00" + collectionJSON(p.Files))
		p.Warnings = append(p.Warnings, "只读登记现有媒体，不复制、不改名、不改写原标签；提交前请确认目录内容已完整")
	} else if s.Kind == "web" || s.Kind == "local" || s.Kind == "remote" || s.Kind == "jmcomic" || s.Kind == "uav" {
		caps, e := a.collectionWorkerReady(ctx)
		if e != nil {
			return CollectionPreview{}, e
		}
		available := false
		for _, c := range caps.Capabilities {
			if c.Kind == s.Kind && c.Available {
				available = true
			}
		}
		if !available {
			return CollectionPreview{}, collectionProblem(503, "执行端未具备该来源的工具或安全执行能力")
		}
		// 预览与后续执行保存相同的双方最小预算，避免执行端规范化后改变意图摘要。
		request := collectioncontract.PreviewRequest{Kind: s.Kind, Profile: input.Profile, SourceID: s.RootID, Path: filepath.ToSlash(filepath.Join(filepath.FromSlash(s.Path), filepath.FromSlash(input.Path))), MaxBytes: min(a.config.Collection.MaxBytes, caps.MaxBytes), MaxFiles: min(a.config.Collection.MaxFiles, caps.MaxFiles)}
		if s.Kind == "jmcomic" || s.Kind == "uav" {
			request.MaxBytes, request.MaxFiles = caps.MaxBytes, caps.MaxFiles
		}
		if s.Kind != "web" && s.Kind != "jmcomic" && s.Kind != "uav" {
			request.Profile = ""
			p.Profile = ""
		}
		if request.Path == "." {
			request.Path = ""
		}
		if s.Kind == "jmcomic" || s.Kind == "uav" {
			// 将来源授权冻结进预览和任务，后续重试保持原始网络意图。
			request.AllowPrivate = s.AllowPrivate
		}
		if s.Kind == "web" {
			if _, e = collectionParseURL(input.URL); e != nil {
				return CollectionPreview{}, e
			}
			request.URL = input.URL
			request.Path = ""
			request.SourceID = ""
		} else if s.Kind == "jmcomic" {
			// 漫画按来源页面预算执行；旧执行端没有独立能力时仍遵守其文件上限。
			workerPages := caps.JMComicMaxPages
			if workerPages == 0 {
				workerPages = caps.MaxFiles
			}
			request.MaxFiles = min(s.JMComicMaxPages, workerPages, 100000)
			request.AlbumID = input.AlbumID
			// 把地址配置与来源修订一起冻结，旧任务重试不读取后来编辑的地址。
			request.JMComicAddresses = s.JMComicAddresses
			request.ChapterIDs = input.ChapterIDs
			request.Path = ""
			request.SourceID = ""
			p.Warnings = append(p.Warnings, "仅下载预览冻结的章节且每章必须完整；获取完成后通过发布校验与漫画扫描才会入库")
		} else if s.Kind == "uav" {
			request.UAVSite = input.UAVSite
			request.VideoID = input.VideoID
			request.UAVURL = input.UAVURL
			request.UAVOptions = uavOptions
			request.Path = ""
			request.SourceID = ""
			p.Warnings = append(p.Warnings, "仅下载所选视频；实际文件通过独立校验和发布后才会扫描入库")
		} else {
			found := false
			for _, root := range caps.Sources {
				if root.ID == s.RootID && root.Kind == s.Kind {
					found = true
				}
			}
			if !found {
				return CollectionPreview{}, collectionProblem(400, "执行端未配置该输入根")
			}
		}
		var preview collectioncontract.Preview
		if s.Kind == "jmcomic" {
			a.logger.InfoContext(ctx, "正在读取漫画预览目录", "albumId", request.AlbumID)
		}
		_, err = a.collectionWorkerCall(ctx, "POST", "/v1/previews", request, &preview)
		if err == nil && input.Incremental {
			err = a.applyJMComicIncrementalPreview(ctx, s.ID, input.LibraryID, &request, &preview, &p, &private)
		}
		if err == nil && s.Kind == "jmcomic" {
			jmcomicAddressStatus = preview.JMComicAddressStatus
			if !collectionValidJMComicMetadataWithLimits(preview.JMComic, request, a.collectionSettings().Values) {
				err = collectionProblem(502, "执行端漫画章节目录无效")
			} else {
				// 老执行端未返回展示预算时，由已冻结请求补足，不改变其请求摘要。
				preview.JMComic.MaxPages = request.MaxFiles
				p.JMComic = preview.JMComic
				if preview.JMComic.ReportedPageCount != 0 {
					cataloguePages := 0
					for _, chapter := range preview.JMComic.Chapters {
						cataloguePages += chapter.PageCount
					}
					// 差异提示由已校验数字生成，不能把来源未列出的页面当作已经获取。
					p.Warnings = append(p.Warnings, fmt.Sprintf("来源标注全本 %d 页，当前章节目录共 %d 页；本次仅采集冻结目录列出的页面，未列出页面的完整性无法确认", preview.JMComic.ReportedPageCount, cataloguePages))
					a.logger.WarnContext(ctx, "漫画预览保留来源标注与章节目录的页数差异", "albumId", request.AlbumID, "reportedPages", preview.JMComic.ReportedPageCount, "cataloguePages", cataloguePages)
				}
				if len(request.ChapterIDs) > 0 {
					request.ChapterIDs = append([]string{}, preview.JMComic.SelectedChapterIDs...)
				}
				if p.JMComicIncremental != nil && p.JMComicIncremental.NoNewChapters {
					// 空差集只用于展示，不能转换成全本执行请求。
					metadata := *preview.JMComic
					metadata.SelectedChapterIDs, metadata.PageCount, metadata.OverBudget = []string{}, 0, false
					p.JMComic = &metadata
				} else if preview.JMComic.OverBudget {
					p.Warnings = append(p.Warnings, "当前选择超过页数预算，请减少章节后重新预览")
				}
			}
		}
		if err == nil {
			titleLimit := 512
			if s.Kind == "uav" {
				// 视频标题沿用搜索契约的UTF-8字节预算，避免合法长中文标题无法预览。
				titleLimit = 1200
			}
			if preview.Identity == "" || preview.ID == "" || collectionExpired(preview.ExpiresAt) || len(preview.Files) > request.MaxFiles || len(preview.Title) > titleLimit {
				err = collectionProblem(502, "执行端预览缺少有效身份或超过限制")
			} else {
				p.Kind = s.Kind
				p.Title = preview.Title
				p.Files = collectionWorkerFiles(preview.Files)
				p.TotalBytes = preview.TotalBytes
				p.ExpiresAt = preview.ExpiresAt
				for _, f := range preview.Formats {
					p.Formats = append(p.Formats, CollectionFormat{ID: f.ID, Label: f.Label, Extension: f.Extension})
				}
				private.Identity = preview.Identity
				private.WorkerInstance = caps.InstanceID
				private.SettingsRevision = caps.SettingsRevision
				private.Request = collectioncontract.OperationRequest{Kind: request.Kind, URL: request.URL, Profile: request.Profile, SourceID: request.SourceID, Path: request.Path, MaxBytes: request.MaxBytes, MaxFiles: request.MaxFiles, PreviewID: preview.ID, AlbumID: request.AlbumID, UAVSite: request.UAVSite, VideoID: request.VideoID, ChapterIDs: request.ChapterIDs, UAVOptions: request.UAVOptions, UAVURL: request.UAVURL, AllowPrivate: request.AllowPrivate, JMComicAddresses: request.JMComicAddresses}
			}
		}
	} else {
		return CollectionPreview{}, collectionProblem(400, "RSS 候选请通过候选确认；外部应用成品请选择只读登记")
	}
	if err != nil {
		return CollectionPreview{}, err
	}
	if s.Kind == "uav" || s.Kind == "jmcomic" {
		current, currentErr := a.collectionSourceByID(ctx, s.ID)
		if currentErr != nil || !current.Enabled || current.Revision != s.Revision {
			return CollectionPreview{}, collectionProblem(409, "插件来源已变化或停用，请重新预览")
		}
	}
	if s.Kind == "jmcomic" {
		if _, err = a.collectionSaveJMComicAddressStatus(ctx, s, jmcomicAddressStatus); err != nil {
			return CollectionPreview{}, err
		}
	}
	if err = a.writeCollectionPrivate(id, private); err != nil {
		return CollectionPreview{}, err
	}
	_, err = a.db.ExecContext(ctx, "INSERT INTO collection_previews(id,source_id,source_revision,body,private_ref,expires_at) VALUES(?,?,?,?,?,?)", id, s.ID, s.Revision, collectionJSON(p), id, p.ExpiresAt)
	if err != nil {
		return CollectionPreview{}, err
	}
	a.logger.InfoContext(ctx, "资源预览已生成", "kind", s.Kind, "sourceId", s.ID)
	return p, nil
}

// collectionCreateTask 将有效预览转换为持久化意图，重试沿用原幂等编号。
func (a *App) collectionCreateTask(w http.ResponseWriter, r *http.Request) {
	var input struct {
		RequestID     string `json:"requestId"`     /* 幂等请求。 */
		PreviewID     string `json:"previewId"`     /* 服务器预览。 */
		ContentType   string `json:"contentType"`   /* 媒体类型。 */
		CreateLibrary bool   `json:"createLibrary"` /* 建库授权。 */
		LibraryID     int64  `json:"libraryId"`     /* 目标库。 */
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	if !validDownloadRequestID(input.RequestID) || !validType(input.ContentType) || input.LibraryID < 0 {
		fail(w, 400, "请求编号、媒体类型或目标库无效")
		return
	}
	var snapshotBody string
	var snapshot CollectionPreview
	if a.db.QueryRowContext(r.Context(), "SELECT body FROM collection_previews WHERE id=?", input.PreviewID).Scan(&snapshotBody) == nil && json.Unmarshal([]byte(snapshotBody), &snapshot) == nil && (snapshot.Kind == "jmcomic" || snapshot.Kind == "uav") {
		// 在写锁外刷新实时设置；原UUID的已受理结果仍在下方优先返回。
		var settings collectioncontract.DownloadSettingsView
		if _, settingsErr := a.collectionWorkerCall(r.Context(), http.MethodGet, "/v1/settings", nil, &settings); settingsErr == nil {
			_ = a.collectionValidateSettingsView(&settings)
		}
	}
	a.collections.mu.Lock()
	defer a.collections.mu.Unlock()
	var body, ref, expires, sourceID string
	var revision int64
	err := a.db.QueryRowContext(r.Context(), "SELECT body,private_ref,expires_at,source_id,source_revision FROM collection_previews WHERE id=?", input.PreviewID).Scan(&body, &ref, &expires, &sourceID, &revision)
	var p CollectionPreview
	if err != nil || json.Unmarshal([]byte(body), &p) != nil {
		fail(w, 404, "预览不存在，请重新预览")
		return
	}
	private, err := a.readCollectionPrivate(ref)
	if err != nil {
		collectionFail(w, err)
		return
	}
	fingerprint := collectionDigest(p.Kind + "\x00" + private.Identity + "\x00" + p.Profile + "\x00" + input.ContentType)
	if p.JMComicIncremental != nil {
		// 相同上游选择允许下载到不同目标，保留旧版指纹与 UUID 重放行为。
		fingerprint = collectionDigest(fingerprint + "\x00" + sourceID + "\x00" + jmcomicTargetKey(private.JMComicTargetPath))
	}
	if old, e := scanCollectionTask(a.db.QueryRowContext(r.Context(), collectionSelect+" WHERE request_id=?", input.RequestID)); e == nil {
		var oldPlan collectionPlan
		_ = json.Unmarshal([]byte(old.Plan), &oldPlan)
		if old.Fingerprint != fingerprint || oldPlan.TargetLibraryID != input.LibraryID || old.CreateLibrary != input.CreateLibrary {
			fail(w, 409, "该请求编号已用于其他计划")
			return
		}
		respond(w, 202, map[string]any{"task": old.CollectionTask})
		return
	} else if e != sql.ErrNoRows {
		collectionFail(w, e)
		return
	}
	s, err := a.collectionSourceByID(r.Context(), sourceID)
	if err != nil || !s.Enabled || s.Revision != revision || collectionExpired(expires) {
		fail(w, 409, "来源已变化、停用或预览已过期，请重新预览")
		return
	}
	if private.SettingsRevision != "" && private.SettingsRevision != a.collectionSettings().Revision {
		fail(w, 409, "下载设置已变化，请按当前预算重新预览")
		return
	}
	if input.LibraryID == 0 && !input.CreateLibrary {
		fail(w, 400, "请选择目标媒体库或允许首次建库")
		return
	}
	if p.JMComicIncremental != nil {
		if err = a.validateJMComicIncrementalTask(r.Context(), p, private, input.LibraryID); err != nil {
			collectionFail(w, err)
			return
		}
	}
	if p.Kind == "jmcomic" && p.JMComic != nil && (p.JMComic.OverBudget || p.JMComic.PageCount > private.Request.MaxFiles) {
		fail(w, 422, "漫画选择超过页数预算，请减少章节后重新预览")
		return
	}
	files := []CollectionFile{}
	for _, file := range p.Files {
		if matchesType(input.ContentType, file.Path) || input.ContentType == "comic" && isImage(file.Path) {
			files = append(files, file)
		}
	}
	if p.Kind != "web" && p.Kind != "jmcomic" && p.Kind != "uav" && len(files) == 0 {
		fail(w, 422, "预览中没有所选内容类型的文件")
		return
	}
	if p.Kind == "register" {
		if _, err = a.collectionValidateFiles(private.LocalPath, "", files, input.ContentType); err != nil {
			fail(w, 409, "预览文件版本已变化或不可读，请重新预览")
			return
		}
	}
	if p.Kind == "web" && ((p.Profile == "audio" && input.ContentType != "music") || (p.Profile == "video" && input.ContentType != "video")) {
		fail(w, 400, "网页输出与目标类型不一致：音频应选择音乐，视频应选择视频")
		return
	}
	if p.Kind == "jmcomic" && input.ContentType != "comic" {
		fail(w, 400, "漫画插件的入库类型必须为漫画")
		return
	}
	if p.Kind == "uav" && (p.Profile != "video" || input.ContentType != "video") {
		fail(w, 400, "视频插件的输出和入库类型必须为视频")
		return
	}
	id, err := newDownloadUUID()
	if err != nil {
		collectionFail(w, err)
		return
	}
	t := collectionTaskRecord{CollectionTask: CollectionTask{ID: id, RequestID: input.RequestID, SourceID: s.ID, Kind: p.Kind, Title: p.Title, ContentType: input.ContentType, LibraryID: input.LibraryID}, Fingerprint: fingerprint, Plan: collectionJSON(collectionPlan{PrivateID: ref, TargetLibraryID: input.LibraryID}), CreateLibrary: input.CreateLibrary, Files: files}
	if p.Kind == "register" {
		t.FinalPath = private.LocalPath
	} else {
		t.LocalRoot = a.config.Collection.ReadRoot
		t.FinalPath = filepath.Join(t.LocalRoot, "complete", id)
	}
	mode := private.TargetMode
	if mode == "" {
		mode = "copy"
		if p.Kind == "register" {
			mode = "register"
		}
		if p.Kind == "web" || p.Kind == "jmcomic" || p.Kind == "uav" {
			mode = "acquire"
		}
	}
	target := targetPreferenceInput{SourceID: s.ID, Mode: mode, ContentType: input.ContentType, CreateLibrary: input.CreateLibrary, LibraryID: input.LibraryID}
	if err = a.validateAcquisitionTarget(r.Context(), target, t.FinalPath); err != nil {
		collectionFail(w, err)
		return
	}
	t, err = a.insertCollectionTask(r.Context(), t)
	if err != nil {
		collectionFail(w, err)
		return
	}
	a.rememberAcceptedTarget(r.Context(), currentUser(r).ID, target, input.RequestID, t.FinalPath)
	respond(w, 202, map[string]any{"task": t.CollectionTask})
}
