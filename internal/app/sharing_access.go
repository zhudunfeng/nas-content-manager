package app

import (
	"database/sql"
	"net/http"
	"strconv"
)

// boundSessionMatches 拒绝共用浏览器旧标签页携带新账号 Cookie 提交请求，不把可选身份头作为认证凭据。
func boundSessionMatches(w http.ResponseWriter, r *http.Request, user *User) bool {
	values := r.Header.Values("X-Qiku-User-ID")
	if len(values) == 0 {
		return true
	}
	if len(values) != 1 || values[0] != strconv.FormatInt(user.ID, 10) {
		fail(w, 401, "登录账号已切换，请重新登录")
		return false
	}
	return true
}

// memberRouteAllowed 仅开放成员浏览与个人状态路由，新注册管理接口默认需要管理员。
func memberRouteAllowed(pattern string) bool {
	switch pattern {
	case "POST /api/logout", "GET /api/libraries", "GET /api/items", "GET /api/items/{id}",
		"POST /api/items/{id}/favorite", "PUT /api/items/{id}/tags", "PUT /api/items/{id}/progress",
		"GET /api/stats", "GET /api/items/{id}/file", "GET /api/items/{id}/cover",
		"GET /api/items/{id}/comic", "GET /api/items/{id}/pages/{index}", "GET /api/items/{id}/text",
		"GET /api/albums", "POST /api/albums", "PATCH /api/albums/{id}", "DELETE /api/albums/{id}",
		"GET /api/comic-entries", "GET /api/comic-series/{id}", "GET /api/comic-series/{id}/chapters/{chapterId}/versions", "GET /api/items/{id}/chapter",
		"GET /api/video-series", "GET /api/video-series/{id}", "GET /api/items/{id}/episode",
		"PUT /api/albums/{id}/items/{itemId}", "DELETE /api/albums/{id}/items/{itemId}":
		return true
	default:
		return false
	}
}

// libraryAccessCondition 生成当前账号的实时库权限条件，列名只允许来自代码中的固定调用点。
func libraryAccessCondition(libraryColumn string) string {
	if libraryColumn != "i.library_id" && libraryColumn != "l.id" {
		panic("媒体库授权列无效")
	}
	return `EXISTS (SELECT 1 FROM users access_user WHERE access_user.id=? AND access_user.disabled=0
		AND (access_user.role='admin' OR EXISTS (SELECT 1 FROM library_grants access_grant
		WHERE access_grant.user_id=access_user.id AND access_grant.library_id=` + libraryColumn + `)))`
}

// personalStateResult 在原子写入未命中权限时返回统一不存在，避免撤权与写入之间出现越权窗口。
func personalStateResult(w http.ResponseWriter, result sql.Result, err error, message string) bool {
	if err != nil {
		fail(w, 500, message)
		return false
	}
	count, err := result.RowsAffected()
	if err != nil {
		fail(w, 500, message)
		return false
	}
	if count != 1 {
		fail(w, 404, "内容不存在或无权访问")
		return false
	}
	return true
}
