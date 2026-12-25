package servicelog

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
)

// DecodeResultJSON 严格校验远端日志完整结构，兼容合法追踪扩展并再次执行安全来源校验。
func DecodeResultJSON(data []byte, expectedSource string) (Result, error) {
	invalid := fmt.Errorf("日志来源响应格式无效或超过安全预算")
	if len(data) > 1<<20 {
		return Result{}, invalid
	}
	stripped, err := StripTraceJSON(data)
	if err != nil {
		return Result{}, invalid
	}
	object, err := requiredObject(stripped, []string{"entries", "sources", "truncated", "collectedAt"}, 4)
	if err != nil {
		return Result{}, invalid
	}
	var entries []json.RawMessage
	var sources []json.RawMessage
	if json.Unmarshal(object["entries"], &entries) != nil || entries == nil || len(entries) > MaxQueryLimit || json.Unmarshal(object["sources"], &sources) != nil || len(sources) != 1 {
		return Result{}, invalid
	}
	for _, raw := range sources {
		if _, err = requiredObject(raw, []string{"id", "name", "state", "message", "retained", "oldestAt"}, 6); err != nil {
			return Result{}, invalid
		}
	}
	for _, raw := range entries {
		entry, entryErr := requiredObject(raw, []string{"id", "time", "source", "level", "message", "traceId", "fields"}, 7)
		if entryErr != nil {
			return Result{}, invalid
		}
		if _, err = requiredObject(entry["fields"], nil, fieldLimit); err != nil {
			return Result{}, invalid
		}
	}
	// 键和空值已在原始边界完整核验，标准类型解码继续拒绝错误布尔、整数和字符串。
	var result Result
	if json.Unmarshal(stripped, &result) != nil {
		return Result{}, invalid
	}
	return SanitizeResult(result, expectedSource)
}

// requiredObject 拒绝重复、缺失、大小写别名、未知和空值字段，nil键表仅用于有限字符串属性。
func requiredObject(data []byte, required []string, limit int) (map[string]json.RawMessage, error) {
	invalid := fmt.Errorf("日志对象结构无效")
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return nil, invalid
	}
	allowed := make(map[string]bool, len(required))
	for _, key := range required {
		allowed[key] = true
	}
	object := make(map[string]json.RawMessage)
	for decoder.More() {
		token, err = decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok || len(object) >= limit || required != nil && !allowed[key] {
			return nil, invalid
		}
		if _, exists := object[key]; exists {
			return nil, invalid
		}
		var value json.RawMessage
		if decoder.Decode(&value) != nil || bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			return nil, invalid
		}
		object[key] = value
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		return nil, invalid
	}
	if _, err = decoder.Token(); err != io.EOF || required != nil && len(object) != len(required) {
		return nil, invalid
	}
	return object, nil
}
