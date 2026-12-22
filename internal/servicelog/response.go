package servicelog

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
)

// MarshalJSON 只为顶层JSON对象增加本次响应追踪值，保留数组形状及整数精度。
func MarshalJSON(w http.ResponseWriter, value any) ([]byte, error) {
	var buffer bytes.Buffer
	encoder := json.NewEncoder(&buffer)
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(value); err != nil {
		return nil, err
	}
	data := bytes.TrimSpace(buffer.Bytes())
	id := w.Header().Get(TraceHeader)
	if len(data) == 0 || data[0] != '{' || !ValidTraceID(id) {
		return append(data, '\n'), nil
	}
	var object map[string]json.RawMessage
	if err := json.Unmarshal(data, &object); err != nil {
		return nil, err
	}
	trace, _ := json.Marshal(id)
	object["traceId"] = trace
	buffer.Reset()
	encoder = json.NewEncoder(&buffer)
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(object); err != nil {
		return nil, err
	}
	return buffer.Bytes(), nil
}

// WriteJSON 在提交响应头之前编码追踪元数据，不对媒体或文件正文进行拦截缓存。
func WriteJSON(w http.ResponseWriter, status int, value any) {
	data, err := MarshalJSON(w, value)
	if err != nil {
		status = http.StatusInternalServerError
		data, _ = MarshalJSON(w, map[string]string{"error": "响应内容暂时不可用"})
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_, _ = w.Write(data)
}

// StripTraceJSON 只校验并移除顶层追踪扩展，保留其余字段让原严格DTO继续验证。
func StripTraceJSON(data []byte) ([]byte, error) {
	trimmed := bytes.TrimSpace(data)
	if len(trimmed) == 0 || trimmed[0] != '{' {
		if !json.Valid(trimmed) {
			return nil, fmt.Errorf("服务JSON响应格式无效")
		}
		return data, nil
	}
	decoder := json.NewDecoder(bytes.NewReader(trimmed))
	if _, err := decoder.Token(); err != nil {
		return nil, fmt.Errorf("服务JSON响应格式无效")
	}
	object := make(map[string]json.RawMessage)
	for decoder.More() {
		token, err := decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok {
			return nil, fmt.Errorf("服务JSON响应格式无效")
		}
		if _, exists := object[key]; exists {
			return nil, fmt.Errorf("服务JSON响应包含重复字段")
		}
		var value json.RawMessage
		if err = decoder.Decode(&value); err != nil {
			return nil, fmt.Errorf("服务JSON响应格式无效")
		}
		object[key] = value
	}
	if _, err := decoder.Token(); err != nil {
		return nil, fmt.Errorf("服务JSON响应格式无效")
	}
	if _, err := decoder.Token(); err != io.EOF {
		return nil, fmt.Errorf("服务JSON响应包含多余内容")
	}
	if raw, exists := object["traceId"]; exists {
		var id string
		if json.Unmarshal(raw, &id) != nil || !ValidTraceID(id) {
			return nil, fmt.Errorf("服务响应追踪编号无效")
		}
		delete(object, "traceId")
	}
	return json.Marshal(object)
}
