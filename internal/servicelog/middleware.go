package servicelog

import (
	"bufio"
	"io"
	"log/slog"
	"net"
	"net/http"
	"strings"
	"time"
)

// responseState 记录首个最终状态与字节数，不缓存或改写任何流式正文。
type responseState struct {
	writer http.ResponseWriter // 原响应对象，供ResponseController继续向下解包。
	status int                 // 第一个最终状态，零表示尚未提交。
	bytes  int64               // 已由原响应对象接受的字节数。
}

// Header 直接访问原响应头，保持媒体Content-Length及Range行为。
func (state *responseState) Header() http.Header { return state.writer.Header() }

// Unwrap 让ResponseController继续支持原连接的截止时间和完整双工能力。
func (state *responseState) Unwrap() http.ResponseWriter { return state.writer }

// WriteHeader 只记录首次最终状态，100/103等临时响应不覆盖完成状态。
func (state *responseState) WriteHeader(status int) {
	if state.status != 0 {
		return
	}
	if status >= 100 && status < 200 && status != http.StatusSwitchingProtocols {
		state.writer.WriteHeader(status)
		return
	}
	state.status = status
	state.writer.WriteHeader(status)
}

// Write 直接转发有界调用块，记录实际成功写入的字节数。
func (state *responseState) Write(data []byte) (int, error) {
	if state.status == 0 {
		state.WriteHeader(http.StatusOK)
	}
	written, err := state.writer.Write(data)
	state.bytes += int64(written)
	return written, err
}

// flushProxy 仅在原响应支持Flusher时组合进入外层响应类型。
type flushProxy struct{ state *responseState }

// Flush 保持原生流式刷新，并记录隐式的200状态。
func (proxy flushProxy) Flush() {
	if proxy.state.status == 0 {
		proxy.state.WriteHeader(http.StatusOK)
	}
	proxy.state.writer.(http.Flusher).Flush()
}

// hijackProxy 仅在原响应支持Hijacker时组合进入外层响应类型。
type hijackProxy struct{ state *responseState }

// Hijack 直接移交原连接，不在日志中读取或保存网络内容。
func (proxy hijackProxy) Hijack() (net.Conn, *bufio.ReadWriter, error) {
	return proxy.state.writer.(http.Hijacker).Hijack()
}

// pushProxy 仅在原响应支持HTTP2推送时组合进入外层响应类型。
type pushProxy struct{ state *responseState }

// Push 保持原HTTP2推送选项，不复制请求头到日志。
func (proxy pushProxy) Push(target string, options *http.PushOptions) error {
	return proxy.state.writer.(http.Pusher).Push(target, options)
}

// readFromProxy 仅在原响应支持ReaderFrom时保留原生高效流式路径。
type readFromProxy struct{ state *responseState }

// ReadFrom 转发原ReaderFrom并记录准确字节数，不分配媒体大小的缓冲。
func (proxy readFromProxy) ReadFrom(reader io.Reader) (int64, error) {
	if proxy.state.status == 0 {
		proxy.state.WriteHeader(http.StatusOK)
	}
	written, err := proxy.state.writer.(io.ReaderFrom).ReadFrom(reader)
	proxy.state.bytes += written
	return written, err
}

// preserveWriter 按原接口能力组合包装，既不吞掉流式能力也不伪装不支持的能力。
func preserveWriter(state *responseState) http.ResponseWriter {
	mask := 0
	if _, ok := state.writer.(http.Flusher); ok {
		mask |= 1
	}
	if _, ok := state.writer.(http.Hijacker); ok {
		mask |= 2
	}
	if _, ok := state.writer.(http.Pusher); ok {
		mask |= 4
	}
	if _, ok := state.writer.(io.ReaderFrom); ok {
		mask |= 8
	}
	f, h, p, r := flushProxy{state}, hijackProxy{state}, pushProxy{state}, readFromProxy{state}
	switch mask {
	case 1:
		return struct {
			*responseState
			flushProxy
		}{state, f}
	case 2:
		return struct {
			*responseState
			hijackProxy
		}{state, h}
	case 3:
		return struct {
			*responseState
			flushProxy
			hijackProxy
		}{state, f, h}
	case 4:
		return struct {
			*responseState
			pushProxy
		}{state, p}
	case 5:
		return struct {
			*responseState
			flushProxy
			pushProxy
		}{state, f, p}
	case 6:
		return struct {
			*responseState
			hijackProxy
			pushProxy
		}{state, h, p}
	case 7:
		return struct {
			*responseState
			flushProxy
			hijackProxy
			pushProxy
		}{state, f, h, p}
	case 8:
		return struct {
			*responseState
			readFromProxy
		}{state, r}
	case 9:
		return struct {
			*responseState
			flushProxy
			readFromProxy
		}{state, f, r}
	case 10:
		return struct {
			*responseState
			hijackProxy
			readFromProxy
		}{state, h, r}
	case 11:
		return struct {
			*responseState
			flushProxy
			hijackProxy
			readFromProxy
		}{state, f, h, r}
	case 12:
		return struct {
			*responseState
			pushProxy
			readFromProxy
		}{state, p, r}
	case 13:
		return struct {
			*responseState
			flushProxy
			pushProxy
			readFromProxy
		}{state, f, p, r}
	case 14:
		return struct {
			*responseState
			hijackProxy
			pushProxy
			readFromProxy
		}{state, h, p, r}
	case 15:
		return struct {
			*responseState
			flushProxy
			hijackProxy
			pushProxy
			readFromProxy
		}{state, f, h, p, r}
	default:
		return state
	}
}

// Middleware 在所有鉴权和业务处理之外关联请求，记录安全完成日志并保留原媒体流。
func Middleware(logger *slog.Logger, next http.Handler) http.Handler {
	return MiddlewareWithRequestPolicy(logger, next, "", nil)
}

// MiddlewareWithRequestPolicy 在确定匹配路由和最终状态后应用访问日志策略，其他追踪能力不受影响。
func MiddlewareWithRequestPolicy(logger *slog.Logger, next http.Handler, source string, policyFor func(*http.Request, string) RequestLogPolicy) http.Handler {
	if logger == nil {
		logger = slog.Default()
	}
	return http.HandlerFunc(func(w http.ResponseWriter, request *http.Request) {
		if handler, ok := logger.Handler().(*teeHandler); ok && handler.store.beginRequest() {
			defer handler.store.endRequest()
		}
		id := ""
		if values := request.Header.Values(TraceHeader); len(values) == 1 && ValidTraceID(values[0]) {
			id = values[0]
		}
		if id == "" {
			id = NewTraceID()
		}
		if request.Header == nil {
			request.Header = make(http.Header)
		}
		request.Header.Set(TraceHeader, id)
		request = request.WithContext(WithTrace(request.Context(), id))
		w.Header().Set(TraceHeader, id)
		state := &responseState{writer: w}
		writer := preserveWriter(state)
		started := time.Now()
		defer func() {
			failed := recover() != nil
			startedBeforeFailure := state.status != 0
			if failed && state.status == 0 {
				WriteJSON(writer, http.StatusInternalServerError, map[string]string{"error": "服务暂时不可用"})
			}
			status := state.status
			if status == 0 {
				status = http.StatusOK
			}
			if !failed && policyFor != nil && policyFor(request, source).suppressesRequest(source, request.Method, request.Pattern, status) {
				return
			}
			route := request.Pattern
			if route == "" || strings.ContainsAny(route, "?&#=@\\\r\n") || len(route) > fieldValueLimit {
				route = "unmatched"
			}
			level := slog.LevelInfo
			if failed || status >= 500 {
				level = slog.LevelError
			} else if status >= 400 {
				level = slog.LevelWarn
			}
			method := request.Method
			if !regexpMethod(method) {
				method = "[无效方法]"
			}
			// 不记录请求正文、查询串、认证头或异常原文；业务关联仅依赖规范traceId。
			logger.Log(request.Context(), level, requestCompleted, "traceId", id, "method", method, "route", route, "status", status, "durationMs", time.Since(started).Milliseconds(), "bytes", state.bytes)
			if failed && startedBeforeFailure {
				panic(http.ErrAbortHandler)
			}
		}()
		next.ServeHTTP(writer, request)
	})
}
