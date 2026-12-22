package app

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"

	"nas-content-manager/internal/servicelog"
)

// uploadControlResponseBytes 约束全部上传控制响应的实际编码字节数。
const uploadControlResponseBytes = 64 << 10

// encodeUploadResponse 使用JSON正文编码，避免合法路径中的&被HTML转义成六倍长度。
func encodeUploadResponse(value any) ([]byte, error) {
	var buffer bytes.Buffer
	encoder := json.NewEncoder(&buffer)
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(value); err != nil {
		return nil, err
	}
	return buffer.Bytes(), nil
}

// respondUpload 在写响应头之前检查控制响应预算，禁止部分或无界JSON成功响应。
func respondUpload(w http.ResponseWriter, status int, value any) {
	// 顶层追踪字段也计入实际响应预算，分页项估算继续保持原实体形状。
	data, err := servicelog.MarshalJSON(w, value)
	if err != nil || len(data) > uploadControlResponseBytes {
		fail(w, 500, "上传响应超过安全预算，请缩小分页后重试")
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_, _ = w.Write(data)
}

// uploadResponsePage 按实际JSON编码截取前缀，预留游标与外层字段预算且保持顺序。
func uploadResponsePage[T any](values []T) ([]T, error) {
	size := 1024 // 预留数组、外层字段、逗号和后续游标的编码空间。
	for index, value := range values {
		data, err := encodeUploadResponse(value)
		if err != nil {
			return nil, err
		}
		if size+len(data) > uploadControlResponseBytes {
			if index == 0 {
				return nil, fmt.Errorf("单项上传事实超过响应预算")
			}
			return values[:index], nil
		}
		size += len(data) + 1
	}
	return values, nil
}
