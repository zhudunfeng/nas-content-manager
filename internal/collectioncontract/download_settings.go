package collectioncontract

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"strings"
)

// DownloadLimits 保存固定白名单中的整数预算；开关使用0关闭、1启用。
type DownloadLimits map[string]int64

// DownloadLimitField 提供前端和执行端共用的中文参数说明。
type DownloadLimitField struct {
	Key         string `json:"key"`         // 固定参数名，不允许任意命令参数。
	Label       string `json:"label"`       // 中文字段名称。
	Group       string `json:"group"`       // 中文功能分组。
	Description string `json:"description"` // 参数作用和生效方式。
	Unit        string `json:"unit"`        // 数值单位。
	Default     int64  `json:"default"`     // 初次启动默认值。
	Min         int64  `json:"min"`         // 允许的最小值。
	Max         int64  `json:"max"`         // 防止整数溢出和失控分配的最高可调值。
}

// DownloadLimitFields 是资源预算的唯一字段目录，协议和完整性条件不在此表中。
func DownloadLimitFields() []DownloadLimitField {
	return []DownloadLimitField{
		{"maxConcurrent", "同时下载任务", "共享任务", "全执行端共享；减少后停止新准入，现有任务安全切换。", "个", 2, 1, 64},
		{"queryConcurrent", "搜索与预览并发", "共享任务", "搜索和预览共用的请求槽位，满时返回繁忙。", "个", 2, 1, 64},
		{"networkConcurrent", "代理连接并发", "共享网络", "单个授权代理同时处理的请求和隧道数；减少后停止新连接准入。", "个", 24, 1, 1024},
		{"networkHostConcurrent", "同主机连接并发", "共享网络", "原生媒体中继与HTTP代理到同一主机的并发数。", "个", 8, 1, 256},
		{"networkConnectSeconds", "代理连接超时", "共享网络", "包含目标解析和连接等待；与下载器超时共同约束网络请求。", "秒", 12, 1, 3600},
		{"networkTLSSeconds", "代理TLS握手超时", "共享网络", "HTTP中继建立HTTPS连接时的TLS握手等待；证书验证始终开启。", "秒", 15, 1, 3600},
		{"networkHeaderSeconds", "代理响应头超时", "共享网络", "HTTP中继等待目标响应头的最长时间，须同时考虑下载器网络超时。", "秒", 30, 1, 3600},
		{"maxBytes", "单任务总占用", "共享任务", "包含暂存原文件和处理副本；已发布内容沿用原发布预算。", "字节", 20 << 30, 1 << 20, 1 << 40},
		{"maxFiles", "单任务文件数", "共享任务", "普通获取任务文件预算；漫画使用来源选章页数。", "个", 1000, 1, 100000},
		{"directoryEntries", "目录遍历条目", "共享任务", "包含根目录、章节目录和文件，必须足以容纳文件预算。", "个", 20001, 100, 1000000},
		{"stagingEntries", "暂存遍历条目", "共享任务", "临时分片、目录和处理副本的总条目预算。", "个", 40100, 100, 1000000},
		{"minFreeMB", "磁盘保留空间", "共享任务", "低于此余量时停止获取；0表示不额外预留。", "MiB", 512, 0, 1048576},
		{"monitorMS", "资源检查间隔", "共享任务", "检查暂存大小、条目数和磁盘余量的周期。", "毫秒", 500, 50, 60000},
		{"acquireSeconds", "单次获取时限", "共享任务", "含解析、下载、封装和完整解码；更新后安全恢复当前阶段。", "秒", 2700, 1, 604800},
		{"rpcSeconds", "执行端调用时限", "共享任务", "主服务单次请求等待时间，必须大于搜索和预览时限。", "秒", 90, 1, 86400},
		{"previewSeconds", "预览处理时限", "共享任务", "解析预览元数据的最长时间。", "秒", 75, 1, 86300},
		{"previewTTLSeconds", "预览有效期", "共享任务", "新预览可提交的时长；设置变化要求未提交预览重新确认。", "秒", 300, 1, 86400},
		{"maxPreviews", "同时有效预览", "共享任务", "执行端持有的未过期预览数量。", "个", 256, 1, 10000},
		{"maxAttempts", "任务执行次数", "共享任务", "包含首次；运行设置更新导致的自动恢复不消耗次数。", "次", 3, 1, 1000},
		{"maxOperations", "获取任务记录容量", "共享任务", "达到容量后停止接收新任务；降低不删除已有任务或阻断其恢复和读取。", "条", 10000, 1, 1000000},
		{"legacyCatalogueRecovery", "旧漫画目录额外恢复", "共享任务", "允许无任何产物的旧版特定目录失败额外恢复一次；仍须安全校验。", "开关", 1, 0, 1},
		{"batchItems", "前端批次数量", "共享任务", "每批独立任务数量，不是全部历史任务上限。", "个", 10, 1, 1000},
		{"keywordCharacters", "关键词长度", "搜索预算", "按Unicode字符计算，控制字符始终拒绝。", "字符", 120, 1, 2000},
		{"searchPages", "搜索最大页码", "搜索预算", "通用搜索页码限制；黄果还受展开工作量限制。", "页", 1000, 1, 100000},
		{"searchItems", "每页搜索结果", "搜索预算", "单次响应最多条数；不伪造上游不存在的结果。", "条", 100, 1, 1000},
		{"jmSearchSeconds", "漫画搜索时限", "JMComic", "漫画搜索整个桥接调用的最长时间。", "秒", 20, 1, 86300},
		{"jmDefaultPages", "新来源默认选章页数", "JMComic", "仅作为新来源默认值；已有来源保留自己的页数设置。", "页", 1500, 1, 100000},
		{"jmCataloguePages", "整本目录总页数", "JMComic", "完整目录实际页数的上限，选章不能绕过。", "页", 10000, 1, 100000},
		{"jmCatalogueChapters", "整本章节数", "JMComic", "完整漫画目录的章节数预算。", "章", 10000, 1, 100000},
		{"jmPhotoConcurrent", "漫画章节并发", "JMComic", "同一本内并行处理的章节数；完整性校验始终执行。", "个", 1, 1, 32},
		{"jmImageConcurrent", "漫画图片并发", "JMComic", "每章同时下载图片数；与章节并发相乘。", "个", 1, 1, 32},
		{"jmRequestSeconds", "漫画请求超时", "JMComic", "上游API和图片请求的网络等待时间。", "秒", 20, 1, 3600},
		{"jmRequestRetries", "漫画请求重试", "JMComic", "固定客户端单请求额外重试次数。", "次", 1, 0, 100},
		{"jmEmptyChapterAttempts", "空章节尝试次数", "JMComic", "仅对成功响应却无图片的章节切换原候选节点。", "次", 4, 1, 100},
		{"jmImagePixels", "单张漫画像素", "JMComic", "图片宽乘高上限；保留真实栅格和摘要校验。", "像素", 40000000, 1, 400000000},
		{"jmReusePages", "复用已完成漫画页", "JMComic", "只复用原任务通过来源、摘要和图片复核的完整页。", "开关", 1, 0, 1},
		{"jmTags", "漫画结果标签数", "JMComic", "每项搜索结果最多返回的标签数量。", "个", 20, 0, 1000},
		{"jmInputBytes", "漫画桥接输入预算", "JMComic", "固定桥接JSON输入大小，包含章节选择和可信配置。", "字节", 16384, 16384, 1048576},
		{"jmOutputBytes", "漫画桥接输出预算", "JMComic", "元数据响应大小，过大目录需提高此预算。", "字节", 262144, 4096, 16777216},
		{"jmCheckpointBytes", "漫画检查点预算", "JMComic", "逐页摘要凭据文件的最大长度。", "字节", 4194304, 4096, 67108864},
		{"uavSearchSeconds", "视频搜索时限", "UAV/Huangguo", "视频搜索桥接调用最长等待时间。", "秒", 30, 1, 86300},
		{"uavSourcePercent", "原视频占用比例", "UAV/Huangguo", "原文件占总预算百分比，其余留给封装副本；实际总占用仍受总预算限制。", "%", 50, 1, 99},
		{"uavFragmentConcurrent", "视频分片并发", "UAV/Huangguo", "原生HLS下载器同时获取的分片数。", "个", 1, 1, 64},
		{"uavSocketSeconds", "视频网络超时", "UAV/Huangguo", "下载器单次socket等待时间。", "秒", 20, 1, 3600},
		{"uavRetries", "视频传输重试", "UAV/Huangguo", "下载器普通传输失败额外重试次数。", "次", 1, 0, 100},
		{"uavFragmentRetries", "视频分片重试", "UAV/Huangguo", "单个分片失败额外重试次数；绝不跳过缺片。", "次", 1, 0, 100},
		{"uavExtractorRetries", "视频提取重试", "UAV/Huangguo", "固定下载器提取失败额外重试次数。", "次", 1, 0, 100},
		{"uavResume", "黄果分片续传", "UAV/Huangguo", "启用后仍需原任务、相同清单摘要和有效分片账本。", "开关", 1, 0, 1},
		{"uavFullRetries", "续传失败完整重下", "UAV/Huangguo", "已命中续传后允许完整重新获取的次数；0关闭，取消及安全失败不能回退。", "次", 1, 0, 20},
		{"uavLedgerBytes", "分片账本预算", "UAV/Huangguo", "固定下载器续传JSON最大长度。", "字节", 65536, 1024, 1048576},
		{"uavManifestBytes", "HLS清单预算", "UAV/Huangguo", "读取和规范化后的清单字节上限。", "字节", 524288, 1024, 8388608},
		{"uavFragments", "HLS分片数量", "UAV/Huangguo", "有限完整清单的分片数预算，进度与恢复同时采用。", "个", 20000, 1, 200000},
		{"uavManifestDepth", "HLS嵌套层级", "UAV/Huangguo", "主清单到媒体清单最多解析次数。", "层", 4, 1, 32},
		{"uavResources", "HLS不同资源数", "UAV/Huangguo", "片段和密钥等不同URL共同计数。", "个", 20002, 1, 400000},
		{"uavOutputBytes", "视频桥接输出预算", "UAV/Huangguo", "解析结果JSON最大长度，需足够容纳转义后的清单。", "字节", 1048576, 4096, 33554432},
		{"hgPageSize", "黄果逻辑页大小", "黄果搜索", "每页真实单集条数，不能超过单页结果预算。", "集", 100, 1, 1000},
		{"hgListings", "黄果展开列表", "黄果搜索", "每次请求从列表第一页重建时最多读取的列表数。", "页", 10, 1, 1000},
		{"hgSeries", "黄果展开作品", "黄果搜索", "含跳过页在内最多展开的不同作品数量。", "部", 100, 1, 10000},
		{"hgEpisodes", "黄果检查集数", "黄果搜索", "包含跳过页和重复记录的实际展开工作预算。", "集", 5000, 1, 1000000},
		{"hgSeriesEpisodes", "黄果单作品集数", "黄果搜索", "解析一个作品时最多检查的真实剧集数。", "集", 1000, 1, 100000},
		{"hgSearchSeconds", "黄果展开时限", "黄果搜索", "所有列表、作品、重试和等待共享的时间。", "秒", 22, 1, 86200},
		{"hgRequestSeconds", "黄果元数据超时", "黄果搜索", "页面和元数据网络请求最长等待，仍服从剩余展开时间。", "秒", 12, 1, 3600},
		{"hgResponseBytes", "黄果页面响应预算", "黄果搜索", "单个站点元数据响应最大字节数。", "字节", 4194304, 1024, 67108864},
		{"hgPlaybackBytes", "黄果播放元数据", "黄果搜索", "匿名播放JSON响应最大字节数。", "字节", 262144, 1024, 8388608},
		{"hgTransientRetries", "黄果暂时失败重试", "黄果搜索", "页面暂时网络错误的额外重试次数。", "次", 2, 0, 100},
		{"hgRetryAfterSeconds", "黄果重试等待上限", "黄果搜索", "服务器要求等待更久时结束本次请求，不提前重试。", "秒", 10, 0, 3600},
	}
}

// DefaultDownloadLimits 生成互不共享可变映射的完整默认策略。
func DefaultDownloadLimits() DownloadLimits {
	values := DownloadLimits{}
	for _, field := range DownloadLimitFields() {
		values[field.Key] = field.Default
	}
	return values
}

// Clone 复制策略，禁止读者修改执行中的原子快照。
func (values DownloadLimits) Clone() DownloadLimits {
	copy := DownloadLimits{}
	for key, value := range values {
		copy[key] = value
	}
	return copy
}

// Value 为历史记录和独立工具探测提供与新策略一致的缺省值。
func (values DownloadLimits) Value(key string) int64 {
	if value, ok := values[key]; ok {
		return value
	}
	for _, field := range DownloadLimitFields() {
		if field.Key == key {
			return field.Default
		}
	}
	panic("未知下载设置参数: " + key)
}

// ValidateDownloadLimits 拒绝遗漏、未知字段、范围错误及互相冲突的预算。
func ValidateDownloadLimits(values DownloadLimits) error {
	fields := DownloadLimitFields()
	if len(values) != len(fields) {
		return fmt.Errorf("下载设置字段不完整或包含未知参数")
	}
	for _, field := range fields {
		value, ok := values[field.Key]
		if !ok || value < field.Min || value > field.Max {
			return fmt.Errorf("%s必须在%d至%d之间", field.Label, field.Min, field.Max)
		}
	}
	if values["jmDefaultPages"] > values["jmCataloguePages"] || values["hgPageSize"] > values["searchItems"] || values["hgSeriesEpisodes"] > values["hgEpisodes"] {
		return fmt.Errorf("默认页数、逻辑页或单作品预算不能大于对应总预算")
	}
	if values["rpcSeconds"] <= max(values["previewSeconds"], values["jmSearchSeconds"], values["uavSearchSeconds"]) || values["hgSearchSeconds"] >= values["uavSearchSeconds"] {
		return fmt.Errorf("执行端调用时限须大于预览和搜索时限，视频搜索时限须大于黄果展开时限")
	}
	if values["directoryEntries"] <= max(values["maxFiles"], values["jmCataloguePages"])+values["jmCatalogueChapters"] || values["stagingEntries"] < values["directoryEntries"] {
		return fmt.Errorf("目录条目预算须覆盖文件与章节目录，暂存预算不能更小")
	}
	if values["uavResources"] < values["uavFragments"] || values["uavOutputBytes"] < values["uavManifestBytes"]*2 {
		return fmt.Errorf("HLS资源数或桥接输出预算不足以容纳清单")
	}
	return nil
}

// DownloadSettingsUpdate 是严格版本控制的运行设置修改意图。
type DownloadSettingsUpdate struct {
	Revision  string         `json:"revision"`  // 编辑时的worker设置版本。
	RequestID string         `json:"requestId"` // 结果未知时保持原编号。
	Values    DownloadLimits `json:"values"`    // 固定参数完整映射，不接受任意扩展。
}

// DownloadSettingsView 返回真正保存的值和活动任务切换状态。
type DownloadSettingsView struct {
	Revision   string               `json:"revision"`   // 当前持久版本。
	InstanceID string               `json:"instanceId"` // 所属执行端身份。
	Values     DownloadLimits       `json:"values"`     // 当前生效策略。
	Fields     []DownloadLimitField `json:"fields"`     // 中文字段目录。
	Applying   int                  `json:"applying"`   // 尚待旧进程退出并重新调度的任务数。
	Source     string               `json:"source"`     // default、deployment或saved。
}

// ExecutionBudget 把可变资源预算与原内容请求摘要分开保存和核验。
type ExecutionBudget struct {
	Revision       string `json:"revision"`       // 实际获取所用设置版本。
	MaxBytes       int64  `json:"maxBytes"`       // 实际暂存总字节上限。
	MaxFiles       int    `json:"maxFiles"`       // 实际文件或所选漫画页数上限。
	SourceBytes    int64  `json:"sourceBytes"`    // UAV原文件预算。
	Fragments      int    `json:"fragments"`      // UAV片段和进度预算。
	CataloguePages int    `json:"cataloguePages"` // 漫画完整目录预算。
}

// DecodeDownloadSettingsUpdate 拒绝重复键、null、大小写别名及非整数映射。
func DecodeDownloadSettingsUpdate(data []byte) (DownloadSettingsUpdate, error) {
	var input DownloadSettingsUpdate
	decoder := json.NewDecoder(bytes.NewReader(data))
	if token, err := decoder.Token(); err != nil || token != json.Delim('{') {
		return input, fmt.Errorf("下载设置必须为JSON对象")
	}
	seen := map[string]bool{}
	for decoder.More() {
		token, err := decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok || seen[key] {
			return input, fmt.Errorf("下载设置包含重复字段")
		}
		seen[key] = true
		switch key {
		case "revision":
			err = decoder.Decode(&input.Revision)
		case "requestId":
			err = decoder.Decode(&input.RequestID)
		case "values":
			var raw json.RawMessage
			err = decoder.Decode(&raw)
			if err == nil {
				input.Values, err = decodeDownloadValues(raw)
			}
		default:
			return input, fmt.Errorf("下载设置包含未知字段")
		}
		if err != nil {
			return input, fmt.Errorf("下载设置字段类型无效")
		}
	}
	if token, err := decoder.Token(); err != nil || token != json.Delim('}') {
		return input, fmt.Errorf("下载设置格式无效")
	}
	if _, err := decoder.Token(); err != io.EOF || len(seen) != 3 || input.Revision == "" || !validSettingsUUID(input.RequestID) {
		return input, fmt.Errorf("下载设置请求身份或内容无效")
	}
	return input, ValidateDownloadLimits(input.Values)
}

// decodeDownloadValues 逐项读取固定整数，保留JSON重复键信息。
func decodeDownloadValues(data []byte) (DownloadLimits, error) {
	values := DownloadLimits{}
	decoder := json.NewDecoder(bytes.NewReader(data))
	if token, err := decoder.Token(); err != nil || token != json.Delim('{') {
		return nil, fmt.Errorf("设置参数必须为对象")
	}
	for decoder.More() {
		token, err := decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok {
			return nil, fmt.Errorf("参数名无效")
		}
		if _, exists := values[key]; exists {
			return nil, fmt.Errorf("参数重复")
		}
		var raw json.RawMessage
		if decoder.Decode(&raw) != nil || bytes.Equal(bytes.TrimSpace(raw), []byte("null")) {
			return nil, fmt.Errorf("参数不能为空")
		}
		var value int64
		if json.Unmarshal(raw, &value) != nil {
			return nil, fmt.Errorf("参数必须为整数")
		}
		values[key] = value
	}
	if _, err := decoder.Token(); err != nil {
		return nil, err
	}
	return values, nil
}

// validSettingsUUID 只接受规范小写UUID，不从编号生成路径。
func validSettingsUUID(value string) bool {
	if len(value) != 36 {
		return false
	}
	for index, char := range value {
		if index == 8 || index == 13 || index == 18 || index == 23 {
			if char != '-' {
				return false
			}
		} else if !strings.ContainsRune("0123456789abcdef", char) {
			return false
		}
	}
	return true
}
