package app

import (
	"context"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
)

// legacyUploadMP4Join 仅匹配旧转换器将库相对路径误写入上传成品的情况。
// 上传账本保留完整摘要，即使任务历史已过期，仍可核对原清单和相同字节的成品。
var legacyUploadMP4Join = ` FROM upload_file_outputs o
	JOIN upload_files f ON f.id=o.file_id
	JOIN uploads u ON u.id=f.upload_id
	JOIN libraries l ON l.id=u.library_id
	JOIN items i ON i.library_id=l.id AND i.relative_path=o.relative_path
	WHERE u.state='published' AND u.content_type='video' AND l.type='video'
	AND ` + videoSQLPath("l.path") + `=` + videoSQLPath("u.root||'/complete/video'") + `
	AND o.temp_path='' AND lower(substr(f.relative_path,-4))='.avi'
	AND o.relative_path=u.id||'/'||substr(f.relative_path,1,length(f.relative_path)-4)||'.mp4'
	AND i.type='video' AND i.is_dir=0 AND i.mime='video/mp4' AND i.size=o.size_bytes AND i.mod_time=o.mod_time
	AND ` + activeRecycleItem("i") + `
	AND NOT EXISTS(SELECT 1 FROM upload_files other LEFT JOIN upload_file_outputs converted ON converted.file_id=other.id
		WHERE other.upload_id=u.id AND other.id<>f.id
		AND ` + videoSQLPath("coalesce(converted.relative_path,other.relative_path)") + `=` + videoSQLPath("substr(o.relative_path,length(u.id)+2)") + `)`

// legacyUploadMP4 保存待回填的原上传和MP4版本，文件校验时释放数据库连接。
type legacyUploadMP4 struct {
	fileID     string // 上传文件编号。
	uploadID   string // 发布批次编号。
	uploadRoot string // 持久上传根。
	sourcePath string // 批次内原AVI路径。
	item       Item   // 相同字节版本的原视频条目。
	digest     string // 发布时记录的MP4完整摘要。
}

// repairLegacyUploadMP4s 分批校验并修复历史发布路径，始终复用原条目及文件。
func (a *App) repairLegacyUploadMP4s() {
	ctx := a.ctx
	var after string
	for ctx.Err() == nil {
		rows, err := a.db.QueryContext(ctx, `SELECT o.file_id,u.id,u.root,f.relative_path,i.id,i.relative_path,i.size,i.mod_time,o.sha256`+
			legacyUploadMP4Join+` AND o.file_id>? ORDER BY o.file_id LIMIT 64`, after)
		if err != nil {
			if ctx.Err() == nil {
				a.logger.Warn("历史上传MP4发布账本暂不可读取")
			}
			return
		}
		var candidates []legacyUploadMP4
		for rows.Next() {
			var c legacyUploadMP4
			if err = rows.Scan(&c.fileID, &c.uploadID, &c.uploadRoot, &c.sourcePath, &c.item.ID, &c.item.RelativePath, &c.item.Size, &c.item.ModTime, &c.digest); err != nil {
				break
			}
			candidates = append(candidates, c)
		}
		if errors.Join(err, rows.Err(), rows.Close()) != nil {
			if ctx.Err() == nil {
				a.logger.Warn("历史上传MP4读取中断")
			}
			return
		}
		if len(candidates) == 0 {
			return
		}
		for _, c := range candidates {
			after = c.fileID
			if ctx.Err() != nil {
				return
			}
			outputPath, valid := c.verify(ctx)
			if valid && a.repairLegacyUploadMP4(ctx, c, outputPath) == nil {
				a.logger.Info("历史上传MP4发布路径已修复", "itemId", c.item.ID)
			} else if ctx.Err() == nil {
				a.logger.Warn("历史上传MP4待核对，未修改发布账本", "itemId", c.item.ID)
			}
		}
	}
}

// verify 核对安全父链、普通文件身份、大小、纳秒修改时间及原成品摘要。
func (c legacyUploadMP4) verify(ctx context.Context) (string, bool) {
	outputPath, err := aviMP4Path(c.sourcePath)
	if err != nil || !filepath.IsAbs(c.uploadRoot) || !validDownloadUUID(c.uploadID) ||
		c.item.RelativePath != c.uploadID+"/"+outputPath || !validUploadFileOutput(outputPath, "", c.item.Size, c.digest, c.item.ModTime) {
		return "", false
	}
	canonical, err := filepath.EvalSymlinks(c.uploadRoot)
	if err != nil || downloadPathKey(canonical) != downloadPathKey(c.uploadRoot) {
		return "", false
	}
	root, err := os.OpenRoot(canonical)
	if err != nil {
		return "", false
	}
	defer root.Close()
	path := filepath.Join("complete", "video", filepath.FromSlash(c.item.RelativePath))
	if uploadCheckParents(root, path) != nil {
		return "", false
	}
	file, before, err := openConversionSource(root, path, c.item)
	if err != nil {
		return "", false
	}
	defer file.Close()
	digest, err := hashSnapshotFile(ctx, file, c.item.Size)
	if err != nil || hex.EncodeToString(digest[:]) != c.digest {
		return "", false
	}
	after, err := root.Lstat(path)
	if err != nil || !os.SameFile(before, after) || after.Size() != c.item.Size || after.ModTime().UnixNano() != c.item.ModTime {
		return "", false
	}
	return outputPath, uploadCheckParents(root, path) == nil
}

// repairLegacyUploadMP4 在同一事务复核旧路径和状态，并恢复原条目的可见性。
func (a *App) repairLegacyUploadMP4(ctx context.Context, c legacyUploadMP4, outputPath string) error {
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	result, err := tx.ExecContext(ctx, `UPDATE upload_file_outputs SET relative_path=? WHERE file_id IN (SELECT o.file_id`+
		legacyUploadMP4Join+` AND o.file_id=? AND o.relative_path=? AND o.sha256=? AND o.size_bytes=? AND o.mod_time=?
		AND i.id=? AND u.root=?)`, outputPath, c.fileID, c.item.RelativePath, c.digest, c.item.Size, c.item.ModTime, c.item.ID, c.uploadRoot)
	if err != nil {
		return err
	}
	if changed, err := result.RowsAffected(); err != nil || changed != 1 {
		return errors.New("历史上传MP4发布事实已变化")
	}
	if _, err := tx.ExecContext(ctx, "UPDATE items SET missing=0 WHERE id=? AND missing=1", c.item.ID); err != nil {
		return err
	}
	return tx.Commit()
}
