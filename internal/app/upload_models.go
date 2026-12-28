package app

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// Upload 是不含服务器路径的持久上传事实。
type Upload struct {
	ID             string  `json:"id"`             // 服务端会话编号。
	ContentType    string  `json:"contentType"`    // 媒体类型。
	Title          string  `json:"title"`          // 用户展示名称。
	TargetID       string  `json:"targetId"`       // 目标编号。
	LibraryID      int64   `json:"libraryId"`      // 冻结媒体库编号。
	State          string  `json:"state"`          // 传输状态。
	Stage          string  `json:"stage"`          // 后台阶段。
	ImportState    string  `json:"importState"`    // 实际入库状态。
	Revision       int64   `json:"revision"`       // 控制操作版本。
	FileCount      int     `json:"fileCount"`      // 声明文件总数。
	TotalBytes     int64   `json:"totalBytes"`     // 声明字节总量。
	ConfirmedBytes int64   `json:"confirmedBytes"` // 持久确认字节。
	ChunkBytes     int64   `json:"chunkBytes"`     // 冻结分片大小。
	ExpiresAt      string  `json:"expiresAt"`      // 未发布保留截止时间。
	Error          string  `json:"error"`          // 安全中文错误。
	ItemIDs        []int64 `json:"itemIds"`        // 最多100个已覆盖条目，其余通过items分页读取。
	ItemCount      int     `json:"itemCount"`      // 实际覆盖条目总量。
	CreatedAt      string  `json:"createdAt"`      // 创建时间。
	UpdatedAt      string  `json:"updatedAt"`      // 更新时间。
	owner          int64   // 真实上传者。
	root           string  // 私有冻结根。
	rootIdentity   string  // 冻结根目录身份。
	requestID      string  // 幂等创建编号。
	intent         string  // 不可变创建意图。
	manifestHash   string  // 封存清单摘要。
	reserved       int64   // 未来空间预约。
}

// UploadFile 是分页文件清单与验证事实。
type UploadFile struct {
	ID                 string `json:"id"`                           // 服务端文件编号。
	ClientFileID       string `json:"clientFileId"`                 // 客户端稳定编号。
	RelativePath       string `json:"relativePath"`                 // 规范相对路径。
	PublishedPath      string `json:"publishedPath,omitempty"`      // AVI转码后的MP4发布相对路径。
	SizeBytes          int64  `json:"sizeBytes"`                    // 文件字节数。
	PublishedSizeBytes int64  `json:"publishedSizeBytes,omitempty"` // AVI转码后MP4的文件字节数。
	LastModifiedMs     int64  `json:"lastModifiedMs"`               // 本地修改时间提示。
	PartCount          int64  `json:"partCount"`                    // 分片总数。
	ConfirmedBytes     int64  `json:"confirmedBytes"`               // 持久确认量。
	SHA256             string `json:"sha256"`                       // 合并后摘要。
	modTime            int64  // 已发布纳秒版本。
	tempPath           string // AVI转码时由服务端生成的暂存相对路径。
	publishedSHA256    string // MP4完整文件摘要。
	publishedModTime   int64  // MP4发布纳秒版本。
}

// uploadTarget 是不暴露绝对路径的受管上传库。
type uploadTarget struct {
	ID          string `json:"id"`          // 目标编号。
	ContentType string `json:"contentType"` // 媒体类型。
	LibraryID   int64  `json:"libraryId"`   // 受管媒体库编号。
	DisplayName string `json:"displayName"` // 展示名称。
}

// uploadPart 是服务端已确认的独立分片。
type uploadPart struct {
	Index     int64  `json:"index"`     // 零起始序号。
	SizeBytes int64  `json:"sizeBytes"` // 精确字节数。
	SHA256    string `json:"sha256"`    // 校验摘要。
}

// schemaV11 增量加入上传领域，所有根记录独立保留防止删除账号后丢失门禁。
const schemaV11 = `
CREATE TABLE upload_targets(id TEXT PRIMARY KEY,content_type TEXT NOT NULL,library_id INTEGER NOT NULL,root TEXT NOT NULL,root_identity TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(root,content_type)) STRICT;
CREATE TABLE uploads(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,request_id TEXT NOT NULL,intent TEXT NOT NULL,target_id TEXT NOT NULL,library_id INTEGER NOT NULL,content_type TEXT NOT NULL,title TEXT NOT NULL,root TEXT NOT NULL,root_identity TEXT NOT NULL,state TEXT NOT NULL,stage TEXT NOT NULL DEFAULT '',import_state TEXT NOT NULL DEFAULT 'pending',revision INTEGER NOT NULL DEFAULT 1,file_count INTEGER NOT NULL,total_bytes INTEGER NOT NULL,confirmed_bytes INTEGER NOT NULL DEFAULT 0,chunk_bytes INTEGER NOT NULL,expires_at TEXT NOT NULL,error TEXT NOT NULL DEFAULT '',item_ids TEXT NOT NULL DEFAULT '[]',manifest_hash TEXT NOT NULL DEFAULT '',reserved_bytes INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(owner_id,request_id)) STRICT;
CREATE INDEX idx_upload_state ON uploads(state,updated_at);
CREATE TABLE upload_manifest_pages(upload_id TEXT NOT NULL REFERENCES uploads(id),page INTEGER NOT NULL,hash TEXT NOT NULL,PRIMARY KEY(upload_id,page)) STRICT;
CREATE TABLE upload_files(id TEXT PRIMARY KEY,upload_id TEXT NOT NULL REFERENCES uploads(id),client_file_id TEXT NOT NULL,relative_path TEXT NOT NULL,path_key TEXT NOT NULL,size_bytes INTEGER NOT NULL,last_modified_ms INTEGER NOT NULL,part_count INTEGER NOT NULL,sha256 TEXT NOT NULL DEFAULT '',mod_time INTEGER NOT NULL DEFAULT 0,UNIQUE(upload_id,client_file_id),UNIQUE(upload_id,path_key)) STRICT;
CREATE INDEX idx_upload_file_page ON upload_files(upload_id,id);
CREATE TABLE upload_parts(file_id TEXT NOT NULL REFERENCES upload_files(id),part_index INTEGER NOT NULL,size_bytes INTEGER NOT NULL,sha256 TEXT NOT NULL,PRIMARY KEY(file_id,part_index)) STRICT;
`

// migrateUploadSchema 原子建立上传表，任何冲突均回滚而不接管。
func migrateUploadSchema(ctx context.Context, db *sql.DB) error {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, schemaV11); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "PRAGMA user_version=11"); err != nil {
		return err
	}
	return tx.Commit()
}

// checkUploadSchemaStructure 核对快照及离线维护的严格上传表和完整字段。
func checkUploadSchemaStructure(ctx context.Context, reader recycleSchemaReader) error {
	tables := map[string]string{
		"upload_targets":        "id:TEXT content_type:TEXT library_id:INTEGER root:TEXT root_identity:TEXT created_at:TEXT",
		"uploads":               "id:TEXT owner_id:INTEGER request_id:TEXT intent:TEXT target_id:TEXT library_id:INTEGER content_type:TEXT title:TEXT root:TEXT root_identity:TEXT state:TEXT stage:TEXT import_state:TEXT revision:INTEGER file_count:INTEGER total_bytes:INTEGER confirmed_bytes:INTEGER chunk_bytes:INTEGER expires_at:TEXT error:TEXT item_ids:TEXT manifest_hash:TEXT reserved_bytes:INTEGER created_at:TEXT updated_at:TEXT",
		"upload_manifest_pages": "upload_id:TEXT page:INTEGER hash:TEXT",
		"upload_files":          "id:TEXT upload_id:TEXT client_file_id:TEXT relative_path:TEXT path_key:TEXT size_bytes:INTEGER last_modified_ms:INTEGER part_count:INTEGER sha256:TEXT mod_time:INTEGER",
		"upload_parts":          "file_id:TEXT part_index:INTEGER size_bytes:INTEGER sha256:TEXT",
	}
	for table, fields := range tables {
		var strict int
		if reader.QueryRowContext(ctx, "SELECT strict FROM pragma_table_list WHERE schema='main' AND type='table' AND name=?", table).Scan(&strict) != nil || strict != 1 {
			return errors.New("上传严格表结构不受支持")
		}
		expected := map[string]string{}
		for _, f := range strings.Fields(fields) {
			p := strings.SplitN(f, ":", 2)
			expected[p[0]] = p[1]
		}
		rows, err := reader.QueryContext(ctx, "SELECT name,type,hidden FROM pragma_table_xinfo(?)", table)
		if err != nil {
			return err
		}
		count, valid := 0, true
		for rows.Next() {
			var name, kind string
			var hidden int
			if rows.Scan(&name, &kind, &hidden) != nil || hidden != 0 || expected[name] != kind {
				valid = false
			}
			count++
		}
		err = errors.Join(rows.Err(), rows.Close())
		if err != nil || !valid || count != len(expected) {
			return errors.New("上传字段结构不受支持")
		}
	}
	return nil
}
