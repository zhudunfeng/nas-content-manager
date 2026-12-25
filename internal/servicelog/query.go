package servicelog

import (
	"encoding/json"
	"fmt"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// ParseQuery 严格解析固定筛选参数，拒绝重复、未知和无界输入。
func ParseQuery(values url.Values) (Query, error) {
	query := Query{Source: "all", Level: "all", Limit: 100}
	for key, items := range values {
		if len(items) != 1 {
			return Query{}, fmt.Errorf("日志筛选参数不能重复")
		}
		value := items[0]
		switch key {
		case "source":
			if value != "all" && !validSource(value) {
				return Query{}, fmt.Errorf("日志来源无效")
			}
			query.Source = value
		case "level":
			if value != "all" && !validLevel(value) {
				return Query{}, fmt.Errorf("日志级别无效")
			}
			query.Level = value
		case "q":
			if !utf8.ValidString(value) || len(value) > 200 || strings.IndexFunc(value, unicode.IsControl) >= 0 {
				return Query{}, fmt.Errorf("日志关键词过长或包含无效字符")
			}
			query.Keyword = strings.TrimSpace(value)
		case "traceId":
			if value != "" && !ValidTraceID(value) {
				return Query{}, fmt.Errorf("追踪编号需要为32位小写十六进制且不能全零")
			}
			query.TraceID = value
		case "since", "until":
			if value == "" {
				return Query{}, fmt.Errorf("日志时间格式无效")
			}
			parsed, err := time.Parse(time.RFC3339Nano, value)
			if err != nil {
				return Query{}, fmt.Errorf("日志时间需要为完整RFC3339格式")
			}
			if key == "since" {
				query.Since = parsed
			} else {
				query.Until = parsed
			}
		case "limit":
			limit, err := strconv.Atoi(value)
			if err != nil || limit < 1 || limit > MaxQueryLimit || strconv.Itoa(limit) != value {
				return Query{}, fmt.Errorf("日志条数需要为1至200的整数")
			}
			query.Limit = limit
		default:
			return Query{}, fmt.Errorf("日志筛选包含未知参数")
		}
	}
	if !query.Since.IsZero() && !query.Until.IsZero() && query.Since.After(query.Until) {
		return Query{}, fmt.Errorf("日志开始时间不能晚于结束时间")
	}
	return query, nil
}

// Values 编码已经验证的筛选条件，用于固定受信任服务之间查询。
func (query Query) Values() url.Values {
	values := url.Values{}
	if query.Source != "" {
		values.Set("source", query.Source)
	}
	if query.Level != "" {
		values.Set("level", query.Level)
	}
	if query.Keyword != "" {
		values.Set("q", query.Keyword)
	}
	if query.TraceID != "" {
		values.Set("traceId", query.TraceID)
	}
	if !query.Since.IsZero() {
		values.Set("since", query.Since.UTC().Format(time.RFC3339Nano))
	}
	if !query.Until.IsZero() {
		values.Set("until", query.Until.UTC().Format(time.RFC3339Nano))
	}
	if query.Limit > 0 {
		values.Set("limit", strconv.Itoa(query.Limit))
	}
	return values
}

// Merge 对多个已验证来源的有界快照再次筛选、稳定排序并截取最新记录。
func Merge(query Query, results ...Result) Result {
	result := Result{Entries: []Entry{}, Sources: []Source{}, CollectedAt: time.Now().UTC().Format(time.RFC3339Nano)}
	sources := make(map[string]bool)
	identities := make(map[string]bool)
	for _, current := range results {
		result.Truncated = result.Truncated || current.Truncated
		for _, source := range current.Sources {
			if !sources[source.ID] {
				sources[source.ID] = true
				result.Sources = append(result.Sources, source)
			}
		}
		for _, entry := range current.Entries {
			key := entry.Source + ":" + entry.ID
			if !identities[key] && matches(query, entry) {
				identities[key] = true
				result.Entries = append(result.Entries, entry)
			}
		}
	}
	sort.Slice(result.Entries, func(left int, right int) bool {
		a, b := result.Entries[left], result.Entries[right]
		ta, _ := time.Parse(time.RFC3339Nano, a.Time)
		tb, _ := time.Parse(time.RFC3339Nano, b.Time)
		if !ta.Equal(tb) {
			return ta.After(tb)
		}
		if a.Source != b.Source {
			return a.Source < b.Source
		}
		return a.ID > b.ID
	})
	limit := query.Limit
	if limit < 1 || limit > MaxQueryLimit {
		limit = 100
	}
	if len(result.Entries) > limit {
		result.Truncated = true
		result.Entries = result.Entries[:limit]
	}
	return result
}

// matches 按脱敏后的日志精确应用来源、级别、追踪与包含端点的时间筛选。
func matches(query Query, entry Entry) bool {
	if query.Source != "" && query.Source != "all" && query.Source != entry.Source || query.Level != "" && query.Level != "all" && query.Level != entry.Level || query.TraceID != "" && query.TraceID != entry.TraceID {
		return false
	}
	if query.TraceID == "" && query.RequestPolicy.suppressesEntry(entry) {
		return false
	}
	when, err := time.Parse(time.RFC3339Nano, entry.Time)
	if err != nil || !query.Since.IsZero() && when.Before(query.Since) || !query.Until.IsZero() && when.After(query.Until) {
		return false
	}
	keyword := strings.ToLower(query.Keyword)
	if keyword == "" || strings.Contains(strings.ToLower(entry.Message), keyword) {
		return true
	}
	for key, value := range entry.Fields {
		if strings.Contains(strings.ToLower(key+" "+value), keyword) {
			return true
		}
	}
	return false
}

// SanitizeResult 严格核验整个远端结果并再次脱敏，任何不合法条目都使该来源失败。
func SanitizeResult(result Result, expectedSource string) (Result, error) {
	invalid := fmt.Errorf("日志来源响应无效或超过安全预算")
	if !validSource(expectedSource) || result.Entries == nil || len(result.Entries) > MaxQueryLimit || len(result.Sources) != 1 || result.Sources[0].ID != expectedSource {
		return Result{}, invalid
	}
	if len(result.CollectedAt) > 64 {
		return Result{}, invalid
	}
	if _, err := time.Parse(time.RFC3339Nano, result.CollectedAt); err != nil {
		return Result{}, invalid
	}
	source := result.Sources[0]
	if source.State != "ready" && source.State != "memory-only" || source.Retained < 0 || source.Retained > retainedLimit || len(source.Name) > 128 || len(source.Message) > messageLimit || len(source.OldestAt) > 64 {
		return Result{}, invalid
	}
	if source.OldestAt != "" {
		if _, err := time.Parse(time.RFC3339Nano, source.OldestAt); err != nil {
			return Result{}, invalid
		}
	}
	if source.Retained == 0 && source.OldestAt != "" || source.Retained > 0 && source.OldestAt == "" || len(result.Entries) > source.Retained {
		return Result{}, invalid
	}
	source.Name = sourceName(expectedSource)
	source.Message = cleanText(source.Message, messageLimit)
	result.Sources[0] = source
	identities := make(map[string]bool)
	for index, entry := range result.Entries {
		if entry.Source != expectedSource || !ValidTraceID(entry.ID) || identities[entry.ID] || !validLevel(entry.Level) || entry.TraceID != "" && !ValidTraceID(entry.TraceID) || entry.Message == "" || len(entry.Message) > messageLimit || entry.Fields == nil || len(entry.Fields) > fieldLimit || !utf8.ValidString(entry.Message) {
			return Result{}, invalid
		}
		if _, err := time.Parse(time.RFC3339Nano, entry.Time); err != nil {
			return Result{}, invalid
		}
		for key, value := range entry.Fields {
			if key == "" || len(key) > 80 || len(value) > fieldValueLimit || !utf8.ValidString(key) || !utf8.ValidString(value) {
				return Result{}, invalid
			}
		}
		data, err := json.Marshal(entry)
		if err != nil || len(data) > entryLimit {
			return Result{}, invalid
		}
		identities[entry.ID] = true
		result.Entries[index] = sanitizeEntry(entry)
	}
	return result, nil
}
