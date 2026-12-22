package servicelog

import (
	"encoding/json"
	"regexp"
	"sort"
	"strings"
	"unicode"
	"unicode/utf8"
)

var (
	// ansiPattern 移除日志中的终端转义序列，避免网页外带控制信息。
	ansiPattern = regexp.MustCompile(`\x1b\[[0-?]*[ -/]*[@-~]`)
	// credentialPattern 将明确携带认证值的整段消息隐藏，不依赖未知值的长度。
	credentialPattern = regexp.MustCompile(`(?i)(?:password|passwd|pwd|token|secret|cookie|authorization|api[_-]?key|session|signature|密码|口令|令牌|凭据|密钥|签名)\s*[=:：]|\b(?:bearer|basic)\s+\S+|-----BEGIN`)
	// addressPattern 隐藏远端地址及可能包含用户信息、签名参数的完整URL。
	addressPattern = regexp.MustCompile(`(?i)\b(?:https?|ftp|socks5?|ssh|magnet):\S+`)
	// pathPattern 隐藏绝对文件路径，查询结果无需暴露私有目录。
	pathPattern = regexp.MustCompile(`(?:[A-Za-z]:[\\/]|\\\\|/(?:[^\s/]+/)+)[^\s"<>]*`)
	// opaquePattern 隐藏消息中较长的不透明值，业务标识使用独立安全字段保留。
	opaquePattern = regexp.MustCompile(`[A-Za-z0-9_+/=-]{24,}`)
)

// truncateText 在UTF-8边界截断文本，绝不产生非法编码。
func truncateText(value string, limit int) string {
	if len(value) <= limit {
		return value
	}
	end := limit
	for end > 0 && !utf8.RuneStart(value[end]) {
		end--
	}
	return value[:end]
}

// cleanText 只清理受控服务文本；疑似认证内容整段隐藏，不能用于原始第三方工具输出。
func cleanText(value string, limit int) string {
	// 先限制处理量，防止一个日志属性使正则与编码工作无界增长。
	value = strings.ToValidUTF8(truncateText(value, max(limit*4, 1024)), "�")
	value = ansiPattern.ReplaceAllString(value, "")
	value = strings.Map(func(current rune) rune {
		if unicode.IsControl(current) {
			return ' '
		}
		return current
	}, value)
	if credentialPattern.MatchString(value) {
		return "[疑似凭据内容已隐藏]"
	}
	value = addressPattern.ReplaceAllString(value, "[地址已隐藏]")
	value = pathPattern.ReplaceAllString(value, "[路径已隐藏]")
	value = opaquePattern.ReplaceAllString(value, "[不透明值已隐藏]")
	return truncateText(strings.TrimSpace(value), limit)
}

// sensitiveKey 判断字段名称是否可能保存认证材料，不回显其值。
func sensitiveKey(key string) bool {
	key = strings.ToLower(key)
	for _, marker := range []string{"password", "passwd", "pwd", "token", "secret", "cookie", "authorization", "apikey", "api_key", "api-key", "session", "signature", "credential", "密码", "口令", "令牌", "凭据", "密钥", "签名"} {
		if strings.Contains(key, marker) {
			return true
		}
	}
	return false
}

// safeFieldKey 只保留固定诊断字段名，丢弃自由组名前缀和未知键，防止秘密藏入字段名。
func safeFieldKey(key string) string {
	if index := strings.LastIndexByte(key, '.'); index >= 0 {
		key = key[index+1:]
	}
	key = strings.ToLower(key)
	switch key {
	case "traceid":
		return "traceId"
	case "durationms":
		return "durationMs"
	case "operationid":
		return "operationId"
	case "taskid":
		return "taskId"
	case "requestid":
		return "requestId"
	case "albumid":
		return "albumId"
	case "videoid":
		return "videoId"
	case "maxbytes":
		return "maxBytes"
	case "minfreemb":
		return "minFreeMb"
	case "reusedpages":
		return "reusedPages"
	case "elapsedms":
		return "elapsedMs"
	case "uavsite":
		return "uavSite"
	case "method", "route", "operation", "task", "id", "revision", "status", "bytes", "count", "page", "files", "chapters", "workers", "attempt", "attempts", "selected", "kind", "component", "state", "level", "source", "site", "version", "reason", "message", "error", "插件", "阶段", "原因", "修订", "模式":
		return key
	default:
		return ""
	}
}

// safeFieldValue 仅放行有意义的诊断标量，未知自由文本不默认公开。
func safeFieldValue(key string, value string) string {
	if sensitiveKey(key) {
		return "[已隐藏]"
	}
	base := key
	if index := strings.LastIndexByte(base, '.'); index >= 0 {
		base = base[index+1:]
	}
	switch strings.ToLower(base) {
	case "traceid":
		if ValidTraceID(value) {
			return value
		}
		return "[无效追踪编号]"
	case "method":
		if len(value) <= 16 && regexpMethod(value) {
			return value
		}
		return "[无效方法]"
	case "route":
		// route只允许静态路由模板，调用中间件不会传原始Path或Query。
		if len(value) <= fieldValueLimit && !strings.ContainsAny(value, "?&#=@\\\r\n") {
			return value
		}
		return "[路由已隐藏]"
	case "operation", "operationid", "task", "taskid", "requestid", "id", "albumid", "videoid", "revision":
		if len(value) <= fieldValueLimit && strings.IndexFunc(value, func(current rune) bool {
			return !(unicode.IsLetter(current) || unicode.IsDigit(current) || strings.ContainsRune("-_.", current))
		}) < 0 {
			return value
		}
		return "[编号已隐藏]"
	case "status", "durationms", "bytes", "count", "page", "files", "chapters", "workers", "attempt", "attempts", "maxbytes", "minfreemb", "selected", "reusedpages", "elapsedms":
		if len(value) <= 32 && strings.IndexFunc(value, func(current rune) bool { return !strings.ContainsRune("0123456789.-+eE", current) }) < 0 {
			return value
		}
		return "[数值已隐藏]"
	case "kind", "component", "state", "level", "source", "site", "uavsite", "version", "reason", "message", "error", "插件", "阶段", "原因", "修订", "模式":
		return cleanText(value, fieldValueLimit)
	default:
		return "[字段已隐藏]"
	}
}

// regexpMethod 只接受受控大写HTTP方法，避免方法原文作为自由文本进入日志。
func regexpMethod(value string) bool {
	switch value {
	case "GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "CONNECT", "TRACE":
		return true
	default:
		return false
	}
}

// sanitizeEntry 在内存、磁盘和跨服务响应边界统一约束文本与属性预算。
func sanitizeEntry(entry Entry) Entry {
	entry.Message = cleanText(entry.Message, messageLimit)
	if entry.Message == "" {
		entry.Message = "服务记录了一条空消息"
	}
	fields := make(map[string]string)
	keys := make([]string, 0, min(len(entry.Fields), fieldLimit*2))
	for key := range entry.Fields {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for _, key := range keys {
		if len(fields) >= fieldLimit {
			break
		}
		safeKey := safeFieldKey(key)
		if safeKey != "" {
			fields[safeKey] = safeFieldValue(key, entry.Fields[key])
		}
	}
	entry.Fields = fields
	keys = keys[:0]
	for key := range fields {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for {
		data, err := json.Marshal(entry)
		if err == nil && len(data) <= entryLimit {
			break
		}
		if len(fields) == 0 {
			entry.Message = truncateText(entry.Message, messageLimit/2)
			break
		}
		// 删除最后的属性，保留确定性与固定编码上限。
		last := len(keys) - 1
		delete(fields, keys[last])
		keys = keys[:last]
	}
	return entry
}
