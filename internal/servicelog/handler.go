package servicelog

import (
	"context"
	"log/slog"
	"strconv"
	"strings"
	"time"
)

// boundAttr 绑定属性声明时的分组路径，避免后续WithGroup改变旧字段的归属。
type boundAttr struct {
	groups []string  // 属性声明时的固定分组。
	attr   slog.Attr // 调用方提供的结构化字段。
}

// teeHandler 独立采集安全DTO，同时保留原handler目的地、级别和结构。
type teeHandler struct {
	base   slog.Handler // 调用方原handler，不替换stdout或托管控制流。
	store  *Store       // 所有派生logger共享的有限服务日志。
	attrs  []boundAttr  // 有界的已绑定属性。
	groups []string     // 当前后续字段的分组路径。
}

// Enabled 让查询采集DEBUG及以上，同时不绕过原handler自己的输出级别。
func (handler *teeHandler) Enabled(ctx context.Context, level slog.Level) bool {
	return level >= slog.LevelDebug || handler.base.Enabled(ctx, level)
}

// Handle 采集安全快照，并为原输出补充请求上下文中的规范追踪字段。
func (handler *teeHandler) Handle(ctx context.Context, record slog.Record) error {
	if record.Level >= slog.LevelDebug {
		when := record.Time
		if when.IsZero() {
			when = time.Now()
		}
		entry := Entry{ID: NewTraceID(), Time: when.UTC().Format(time.RFC3339Nano), Source: handler.store.source, Level: logLevel(record.Level), Message: record.Message, TraceID: TraceID(ctx), Fields: map[string]string{}}
		for _, bound := range handler.attrs {
			collectAttr(entry.Fields, bound.groups, bound.attr, 0)
		}
		record.Attrs(func(attr slog.Attr) bool {
			collectAttr(entry.Fields, handler.groups, attr, 0)
			return len(entry.Fields) < fieldLimit*2
		})
		handler.store.add(sanitizeEntry(entry))
	}
	if handler.base.Enabled(ctx, record.Level) {
		if id := TraceID(ctx); id != "" {
			found := false
			record.Attrs(func(attr slog.Attr) bool {
				found = attr.Key == "traceId" && attr.Value.Kind() == slog.KindString && attr.Value.String() == id
				return !found
			})
			if !found {
				record = record.Clone()
				record.AddAttrs(slog.String("traceId", id))
			}
		}
		return handler.base.Handle(ctx, record)
	}
	return nil
}

// WithAttrs 为派生handler复制有限字段，不共享可变切片且不提前写入日志。
func (handler *teeHandler) WithAttrs(attrs []slog.Attr) slog.Handler {
	copyHandler := *handler
	copyHandler.base = handler.base.WithAttrs(attrs)
	copyHandler.attrs = append([]boundAttr{}, handler.attrs...)
	for _, attr := range attrs {
		if len(copyHandler.attrs) >= fieldLimit*2 {
			break
		}
		copyHandler.attrs = append(copyHandler.attrs, boundAttr{groups: append([]string{}, handler.groups...), attr: attr})
	}
	return &copyHandler
}

// WithGroup 为之后的属性复制分组，原handler仍收到相同分组调用。
func (handler *teeHandler) WithGroup(name string) slog.Handler {
	if name == "" {
		return handler
	}
	copyHandler := *handler
	copyHandler.base = handler.base.WithGroup(name)
	copyHandler.groups = append([]string{}, handler.groups...)
	if len(copyHandler.groups) < 3 {
		copyHandler.groups = append(copyHandler.groups, truncateText(name, 40))
	}
	return &copyHandler
}

// logLevel 将自定义slog数值归入四个稳定查询级别。
func logLevel(level slog.Level) string {
	switch {
	case level >= slog.LevelError:
		return "error"
	case level >= slog.LevelWarn:
		return "warn"
	case level >= slog.LevelInfo:
		return "info"
	default:
		return "debug"
	}
}

// collectAttr 只提取有限标量，不调用未知对象的String或Marshal方法导出隐私。
func collectAttr(fields map[string]string, groups []string, attr slog.Attr, depth int) {
	if len(fields) >= fieldLimit*2 || depth > 3 || attr.Key == "" && attr.Value.Kind() == slog.KindAny && attr.Value.Any() == nil {
		return
	}
	if attr.Value.Kind() == slog.KindGroup {
		next := append([]string{}, groups...)
		if attr.Key != "" {
			next = append(next, truncateText(attr.Key, 40))
		}
		for _, child := range attr.Value.Group() {
			collectAttr(fields, next, child, depth+1)
			if len(fields) >= fieldLimit*2 {
				break
			}
		}
		return
	}
	key := strings.Join(append(append([]string{}, groups...), attr.Key), ".")
	if key == "" {
		return
	}
	value := "[复杂字段已隐藏]"
	switch attr.Value.Kind() {
	case slog.KindString:
		value = truncateText(attr.Value.String(), fieldValueLimit*4)
	case slog.KindInt64:
		value = strconv.FormatInt(attr.Value.Int64(), 10)
	case slog.KindUint64:
		value = strconv.FormatUint(attr.Value.Uint64(), 10)
	case slog.KindFloat64:
		value = strconv.FormatFloat(attr.Value.Float64(), 'g', -1, 64)
	case slog.KindBool:
		value = strconv.FormatBool(attr.Value.Bool())
	case slog.KindDuration:
		value = attr.Value.Duration().String()
	case slog.KindTime:
		value = attr.Value.Time().UTC().Format(time.RFC3339Nano)
	}
	fields[truncateText(key, 80)] = value
}
