package app

import (
	"fmt"
	"path/filepath"
	"strconv"
)

const defaultUploadMaxImagePixels int64 = 80_000_000 // 本地上传图片默认像素预算。
const minUploadMaxImagePixels int64 = 1_000_000      // 管理员可设置的最低图片像素预算。
const maxUploadMaxImagePixels int64 = 400_000_000    // 本地上传图片允许配置的最高像素预算。

// validUploadMaxImagePixels 检查管理员设置的图片预算范围和百万像素步进。
func validUploadMaxImagePixels(pixels int64) bool {
	return pixels >= minUploadMaxImagePixels && pixels <= maxUploadMaxImagePixels && pixels%minUploadMaxImagePixels == 0
}

// UploadConfig 固定上传写入边界，所有大小在加载时转成字节。
type UploadConfig struct {
	Enabled          bool   // NAS_UPLOAD_ENABLED，默认启用，作为前端尚未保存时的初始值。
	Root             string // NAS_UPLOAD_ROOT，专属可写卷绝对路径；省略时使用数据根相邻的独立目录。
	AutomaticRoot    bool   // 是否使用默认上传目录，仅默认目录允许在运行时安全创建。
	EnabledExplicit  bool   // 是否显式提供启用参数，用于前端说明初始配置来源。
	ChunkBytes       int64  // NAS_UPLOAD_CHUNK_MIB，默认8 MiB，允许1–16。
	MaxFileBytes     int64  // NAS_UPLOAD_MAX_FILE_GIB，单文件默认100 GiB。
	MaxBatchBytes    int64  // NAS_UPLOAD_MAX_BATCH_GIB，单批默认200 GiB。
	MaxFiles         int    // NAS_UPLOAD_MAX_FILES，默认10000个文件。
	MinFreeBytes     uint64 // NAS_UPLOAD_MIN_FREE_GIB，保底空间默认2 GiB。
	IdleHours        int    // NAS_UPLOAD_IDLE_HOURS，无确认进展默认24小时过期。
	MaxAgeDays       int    // NAS_UPLOAD_MAX_AGE_DAYS，未发布最长7天。
	MaxReceivers     int    // NAS_UPLOAD_MAX_RECEIVERS，服务端全局默认4个接收请求。
	MaxActivePerUser int    // NAS_UPLOAD_MAX_ACTIVE_PER_USER，每账号默认3个占用会话。
	MaxActive        int    // NAS_UPLOAD_MAX_ACTIVE，全局默认12个占用会话。
}

// loadUploadConfig 只解析参数，关闭时不探测或创建卷目录。
func loadUploadConfig(source configSource) (UploadConfig, error) {
	var c UploadConfig
	var err error
	c.EnabledExplicit = source.lookup("NAS_UPLOAD_ENABLED") != ""
	c.Enabled, err = strconv.ParseBool(source.value("NAS_UPLOAD_ENABLED", "true"))
	if err != nil {
		return c, fmt.Errorf("NAS_UPLOAD_ENABLED 必须为 true 或 false")
	}
	c.Root = source.lookup("NAS_UPLOAD_ROOT")
	if c.Root != "" {
		if !filepath.IsAbs(c.Root) {
			return c, fmt.Errorf("NAS_UPLOAD_ROOT 必须为绝对路径")
		}
		c.Root = filepath.Clean(c.Root)
	}
	values := []struct {
		key                string // 环境配置键。
		fallback, min, max int    // 默认值和允许边界。
		out                *int   // 已验证参数的写入位置。
	}{
		{"NAS_UPLOAD_MAX_FILES", 10000, 1, 10000, &c.MaxFiles}, {"NAS_UPLOAD_IDLE_HOURS", 24, 1, 168, &c.IdleHours}, {"NAS_UPLOAD_MAX_AGE_DAYS", 7, 1, 30, &c.MaxAgeDays}, {"NAS_UPLOAD_MAX_RECEIVERS", 4, 1, 16, &c.MaxReceivers}, {"NAS_UPLOAD_MAX_ACTIVE_PER_USER", 3, 1, 20, &c.MaxActivePerUser}, {"NAS_UPLOAD_MAX_ACTIVE", 12, 1, 100, &c.MaxActive}}
	for _, v := range values {
		*v.out, err = source.integer(v.key, v.fallback, v.min, v.max)
		if err != nil {
			return c, err
		}
	}
	chunk, err := source.integer("NAS_UPLOAD_CHUNK_MIB", 8, 1, 16)
	if err != nil {
		return c, err
	}
	c.ChunkBytes = int64(chunk) << 20
	file, err := source.integer("NAS_UPLOAD_MAX_FILE_GIB", 100, 1, 1024)
	if err != nil {
		return c, err
	}
	c.MaxFileBytes = int64(file) << 30
	batch, err := source.integer("NAS_UPLOAD_MAX_BATCH_GIB", 200, 1, 4096)
	if err != nil {
		return c, err
	}
	c.MaxBatchBytes = int64(batch) << 30
	reserve, err := source.integer("NAS_UPLOAD_MIN_FREE_GIB", 2, 0, 1024)
	c.MinFreeBytes = uint64(reserve) << 30
	return c, err
}
