package app

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"math"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// maxMediaAlbumsPerUser 限制每个账号的合集总数，确保管理列表有界。
const maxMediaAlbumsPerUser = 200

// MediaAlbum 公开当前账号的合集资料，统计及封面仅来自实时可访问的成员。
type MediaAlbum struct {
	ID           int64  `json:"id"`           // 合集编号，不具有独立授权含义。
	Name         string `json:"name"`         // 去除首尾空白后的中文或其他纯文本名称。
	Type         string `json:"type"`         // 固定为漫画、视频或图片之一，创建后不可修改。
	Revision     int64  `json:"revision"`     // 名称的乐观并发修订。
	ItemCount    int64  `json:"itemCount"`    // 过滤回收状态和实时库授权后的成员数量。
	CoverURL     string `json:"coverUrl"`     // 已授权成员的封面入口，空合集为空字符串。
	ContainsItem bool   `json:"containsItem"` // 当前查询指定的已授权媒体是否属于本合集。
	CreatedAt    string `json:"createdAt"`    // UTC 创建时间。
	UpdatedAt    string `json:"updatedAt"`    // UTC 最近名称或成员变更时间。
}

// 合集错误只暴露固定业务语义，不向客户端返回底层SQL或路径。
var (
	errMediaAlbumMissing  = errors.New("合集不存在或无权访问")
	errMediaAlbumItem     = errors.New("内容不存在或无权访问")
	errMediaAlbumType     = errors.New("只能加入与合集类型相同的内容")
	errMediaAlbumConflict = errors.New("合集已被修改，请刷新后重试")
	errMediaAlbumLimit    = errors.New("每个账号最多创建200个合集")
)

// validMediaAlbumType 限定合集支持的三种媒体类型，资源收集来源不属于此模型。
func validMediaAlbumType(kind string) bool {
	return kind == "video" || kind == "image" || kind == "comic"
}

// cleanMediaAlbumName 裁剪首尾空白并拒绝空名称、超长和控制字符。
func cleanMediaAlbumName(value string) (string, bool) {
	value = strings.TrimSpace(value)
	if !utf8.ValidString(value) || utf8.RuneCountInString(value) < 1 || utf8.RuneCountInString(value) > 80 {
		return "", false
	}
	for _, char := range value {
		if unicode.IsControl(char) {
			return "", false
		}
	}
	return value, true
}

// mediaAlbumVisibleMembers 固定合集成员的类型、回收状态与实时库授权条件。
func mediaAlbumVisibleMembers() string {
	return " FROM media_album_items m JOIN items i ON i.id=m.item_id WHERE m.album_id=a.id AND i.type=a.type AND " + activeRecycleItem("i") + " AND " + libraryAccessCondition("i.library_id")
}

// mediaAlbumListQuery 先选定本人合集，每个合集只扫描一次可见成员以计算数量、封面及归属。
func mediaAlbumListQuery(userID int64, kind string, itemID int64) (string, []any) {
	owned := "SELECT id,name,type,revision,created_at,updated_at FROM media_albums WHERE user_id=?"
	args := []any{userID}
	if kind != "" {
		owned += " AND type=?"
		args = append(args, kind)
	}
	owned += " ORDER BY updated_at DESC,id DESC LIMIT ?"
	args = append(args, maxMediaAlbumsPerUser, itemID, userID)
	// SQLite 的单个 max 让 i.id 来自封面所在行。十六进制保留时间文本的比较次序，
	// 分隔符排在所有十六进制字符之前，再以符号位和定宽编号精确打破时间并列。
	return `WITH owned AS (` + owned + `), summaries AS MATERIALIZED (
	 SELECT a.*, (SELECT json_array(count(*),i.id,count(CASE WHEN i.id=? THEN 1 END)>0)` + mediaAlbumVisibleMembers() + `
	  HAVING max(hex(m.added_at) || '!' || (i.id>=0) || printf('%016X',i.id)) IS NOT NULL) AS stats
	 FROM owned a
	)
	SELECT id,name,type,revision,created_at,updated_at,
	 coalesce(json_extract(stats,'$[0]'),0),coalesce(json_extract(stats,'$[1]'),0),coalesce(json_extract(stats,'$[2]'),0)
	FROM summaries ORDER BY updated_at DESC,id DESC`, args
}

// mediaAlbumSelect 读取事务中单个合集的实时数量、封面及指定内容归属。
func mediaAlbumSelect() string {
	visible := mediaAlbumVisibleMembers()
	return `SELECT a.id,a.name,a.type,a.revision,a.created_at,a.updated_at,
	 (SELECT count(*)` + visible + `),
	 coalesce((SELECT i.id` + visible + ` ORDER BY m.added_at DESC,i.id DESC LIMIT 1),0),
	 EXISTS(SELECT 1` + visible + ` AND i.id=?) FROM media_albums a`
}

// scanMediaAlbum 读取稳定公开模型，封面沿用原鉴权媒体端点。
func scanMediaAlbum(row rowScanner) (MediaAlbum, error) {
	var album MediaAlbum
	var coverID int64
	err := row.Scan(&album.ID, &album.Name, &album.Type, &album.Revision, &album.CreatedAt, &album.UpdatedAt, &album.ItemCount, &coverID, &album.ContainsItem)
	if err == nil && coverID > 0 {
		album.CoverURL = fmt.Sprintf("/api/items/%d/cover", coverID)
	}
	return album, err
}

// readMediaAlbum 在当前连接或事务中读取本人合集，统计条件不继承其他用户权限。
func readMediaAlbum(ctx context.Context, reader recycleSchemaReader, userID int64, albumID int64) (MediaAlbum, error) {
	album, err := scanMediaAlbum(reader.QueryRowContext(ctx, mediaAlbumSelect()+" WHERE a.user_id=? AND a.id=?", userID, userID, userID, 0, userID, albumID))
	if errors.Is(err, sql.ErrNoRows) {
		err = errMediaAlbumMissing
	}
	return album, err
}

// mutateMediaAlbum 在短事务中再次确认真实会话、所有权和实时媒体权限，成功后返回最新合集。
func mutateMediaAlbum(ctx context.Context, db *sql.DB, actor accountMutationActor, action string, albumID int64, itemID int64, name string, kind string, revision int64) (MediaAlbum, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return MediaAlbum{}, err
	}
	defer tx.Rollback()
	session, err := validateAccountMutation(ctx, tx, actor, time.Now())
	if err != nil {
		return MediaAlbum{}, err
	}
	userID := session.account.user.ID
	timestamp := now()
	if action == "create" {
		var count int
		if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM media_albums WHERE user_id=?", userID).Scan(&count); err != nil {
			return MediaAlbum{}, err
		}
		if count >= maxMediaAlbumsPerUser {
			return MediaAlbum{}, errMediaAlbumLimit
		}
		result, createErr := tx.ExecContext(ctx, "INSERT INTO media_albums(user_id,name,type,revision,created_at,updated_at) VALUES(?,?,?,1,?,?)", userID, name, kind, timestamp, timestamp)
		if createErr != nil {
			return MediaAlbum{}, createErr
		}
		if albumID, err = result.LastInsertId(); err != nil {
			return MediaAlbum{}, err
		}
	} else {
		var actualKind string
		var actualRevision int64
		err = tx.QueryRowContext(ctx, "SELECT type,revision FROM media_albums WHERE id=? AND user_id=?", albumID, userID).Scan(&actualKind, &actualRevision)
		if errors.Is(err, sql.ErrNoRows) {
			return MediaAlbum{}, errMediaAlbumMissing
		}
		if err != nil {
			return MediaAlbum{}, err
		}
		switch action {
		case "rename":
			if actualRevision != revision || actualRevision == math.MaxInt64 {
				return MediaAlbum{}, errMediaAlbumConflict
			}
			_, err = tx.ExecContext(ctx, "UPDATE media_albums SET name=?,revision=revision+1,updated_at=? WHERE id=? AND user_id=? AND revision=?", name, timestamp, albumID, userID, revision)
		case "delete":
			// 仅删除合集和级联成员关系，绝不删除items或原始媒体。
			_, err = tx.ExecContext(ctx, "DELETE FROM media_albums WHERE id=? AND user_id=?", albumID, userID)
		case "add", "remove":
			var itemKind string
			err = tx.QueryRowContext(ctx, "SELECT i.type FROM items i WHERE i.id=? AND "+activeRecycleItem("i")+" AND "+libraryAccessCondition("i.library_id"), itemID, userID).Scan(&itemKind)
			if errors.Is(err, sql.ErrNoRows) {
				return MediaAlbum{}, errMediaAlbumItem
			}
			if err != nil {
				return MediaAlbum{}, err
			}
			if itemKind != actualKind {
				return MediaAlbum{}, errMediaAlbumType
			}
			var result sql.Result
			if action == "add" {
				result, err = tx.ExecContext(ctx, "INSERT INTO media_album_items(album_id,item_id,added_at) VALUES(?,?,?) ON CONFLICT(album_id,item_id) DO NOTHING", albumID, itemID, timestamp)
			} else {
				result, err = tx.ExecContext(ctx, "DELETE FROM media_album_items WHERE album_id=? AND item_id=?", albumID, itemID)
			}
			if err == nil {
				var changed int64
				changed, err = result.RowsAffected()
				if err == nil && changed > 0 {
					_, err = tx.ExecContext(ctx, "UPDATE media_albums SET updated_at=? WHERE id=? AND user_id=?", timestamp, albumID, userID)
				}
			}
		default:
			return MediaAlbum{}, errors.New("合集内部操作无效")
		}
		if err != nil {
			return MediaAlbum{}, err
		}
	}
	var album MediaAlbum
	if action != "delete" {
		album, err = readMediaAlbum(ctx, tx, userID, albumID)
		if err != nil {
			return MediaAlbum{}, err
		}
	}
	if err = validateAccountCommit(ctx, session, time.Now()); err != nil {
		return MediaAlbum{}, err
	}
	if err = tx.Commit(); err != nil {
		return MediaAlbum{}, err
	}
	return album, nil
}
