package servicelog

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"net/http"
)

// traceContextKey 用私有类型隔离请求追踪，避免与业务上下文键冲突。
type traceContextKey struct{}

// ValidTraceID 只接受32位小写十六进制且非全零的关联标识。
func ValidTraceID(id string) bool {
	if len(id) != 32 || id == "00000000000000000000000000000000" {
		return false
	}
	for _, current := range id {
		if current < '0' || current > '9' && current < 'a' || current > 'f' {
			return false
		}
	}
	return true
}

// NewTraceID 以系统安全随机源生成请求关联标识，不从时间或用户凭据派生。
func NewTraceID() string {
	var data [16]byte
	if _, err := rand.Read(data[:]); err != nil {
		panic("请求追踪随机源不可用")
	}
	id := hex.EncodeToString(data[:])
	if !ValidTraceID(id) {
		return NewTraceID()
	}
	return id
}

// TraceID 读取当前请求的规范追踪标识，独立后台工作返回空值。
func TraceID(ctx context.Context) string {
	if ctx == nil {
		return ""
	}
	id, _ := ctx.Value(traceContextKey{}).(string)
	if !ValidTraceID(id) {
		return ""
	}
	return id
}

// WithTrace 仅复制安全关联标识，不改变请求取消、身份或业务幂等语义。
func WithTrace(ctx context.Context, id string) context.Context {
	if !ValidTraceID(id) {
		id = ""
	}
	return context.WithValue(ctx, traceContextKey{}, id)
}

// Propagate 仅供调用方明确选择的固定受信任服务调用，第三方请求不应调用此方法。
func Propagate(request *http.Request) {
	if request == nil {
		return
	}
	if request.Header == nil {
		request.Header = make(http.Header)
	}
	if id := TraceID(request.Context()); id != "" {
		request.Header.Set(TraceHeader, id)
	}
}
