package app

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"mime"
	"net/http"
	"reflect"
	"strings"
	"unicode/utf8"
)

// decodeUploadJSON 对小控制请求复用有界读取，并递归拒绝未知、重复、缺失与null字段。
func decodeUploadJSON(w http.ResponseWriter, r *http.Request, target any) bool {
	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		fail(w, 415, "请使用JSON请求")
		return false
	}
	data, err := io.ReadAll(io.LimitReader(r.Body, (64<<10)+1))
	var oversized *http.MaxBytesError
	if errors.As(err, &oversized) || len(data) > 64<<10 {
		fail(w, 413, "上传控制请求超过64KiB")
		return false
	}
	if err != nil || !utf8.Valid(data) || strictControlJSONShape(data, reflect.TypeOf(target).Elem()) != nil || json.Unmarshal(data, target) != nil {
		fail(w, 400, "上传控制请求字段格式不正确")
		return false
	}
	return true
}

// strictControlJSONShape 根据控制请求实体类型检查每一层字段，防止标准JSON默认忽略重复和大小写别名。
func strictControlJSONShape(data []byte, kind reflect.Type) error {
	if bytes.Equal(bytes.TrimSpace(data), []byte("null")) {
		return fmt.Errorf("字段不能为null")
	}
	switch kind.Kind() {
	case reflect.Struct:
		decoder := json.NewDecoder(bytes.NewReader(data))
		token, err := decoder.Token()
		if err != nil || token != json.Delim('{') {
			return fmt.Errorf("需要对象")
		}
		fields := map[string]reflect.Type{}
		required := map[string]bool{}
		for index := 0; index < kind.NumField(); index++ {
			field := kind.Field(index)
			tag := field.Tag.Get("json")
			parts := strings.Split(tag, ",")
			name := parts[0]
			if name == "-" {
				continue
			}
			fields[name] = field.Type
			required[name] = len(parts) < 2 || parts[1] != "omitempty"
		}
		seen := map[string]bool{}
		for decoder.More() {
			token, err = decoder.Token()
			key, ok := token.(string)
			field, exists := fields[key]
			if err != nil || !ok || !exists || seen[key] {
				return fmt.Errorf("字段未知或重复")
			}
			seen[key] = true
			var raw json.RawMessage
			if decoder.Decode(&raw) != nil || strictControlJSONShape(raw, field) != nil {
				return fmt.Errorf("字段格式错误")
			}
		}
		token, err = decoder.Token()
		missingRequired := false
		for name, isRequired := range required {
			if isRequired && !seen[name] {
				missingRequired = true
				break
			}
		}
		if err != nil || token != json.Delim('}') || missingRequired {
			return fmt.Errorf("字段缺失")
		}
		if _, err = decoder.Token(); err != io.EOF {
			return fmt.Errorf("对象后含额外内容")
		}
	case reflect.Slice:
		var values []json.RawMessage
		if json.Unmarshal(data, &values) != nil {
			return fmt.Errorf("需要数组")
		}
		for _, value := range values {
			if strictControlJSONShape(value, kind.Elem()) != nil {
				return fmt.Errorf("数组元素格式错误")
			}
		}
	default:
		value := reflect.New(kind).Interface()
		if json.Unmarshal(data, value) != nil {
			return fmt.Errorf("字段类型错误")
		}
	}
	return nil
}
