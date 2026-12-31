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
		{"maxConcurrent", "同时下载任务", "共享任务", "控制执行端同时运行的下载任务数。调高可缩短队列等待，但会增加带宽、临时磁盘与处理负载。调低后，达到新上限时先等待空位再启动任务。", "个", 2, 1, 64},
		{"queryConcurrent", "搜索与预览并发", "共享任务", "搜索与预览共享同一组并发名额。名额用完时，新请求会收到繁忙提示。调高可容纳更多同时查询，也会增加上游请求压力。", "个", 2, 1, 64},
		{"networkConcurrent", "代理连接并发", "共享网络", "限制每个授权代理同时处理的 HTTP 请求和隧道数。调高允许更多连接，调低后需等占用中的连接释放名额。", "个", 24, 1, 1024},
		{"networkHostConcurrent", "同主机连接并发", "共享网络", "限制中继和代理发往同一主机的并行连接。调低可减轻单个站点压力，但大量分片或图片可能排队。", "个", 8, 1, 256},
		{"networkConnectSeconds", "代理连接超时", "共享网络", "限制代理解析并连接目标的等待时间。调高可容忍慢连接，调低可更早释放名额。下载器自身超时仍可能先触发。", "秒", 12, 1, 3600},
		{"networkTLSSeconds", "代理TLS握手超时", "共享网络", "限制 HTTPS 握手等待时间。调低会让慢站点更早连接失败，调高会让握手多占用一段连接时间。证书验证始终开启。", "秒", 15, 1, 3600},
		{"networkHeaderSeconds", "代理响应头超时", "共享网络", "连接成功后，限制中继等待响应头的时间。慢站点来不及返回响应头时，本次请求会失败。下载器自身超时仍可能先触发。", "秒", 30, 1, 3600},
		{"maxBytes", "单任务总占用", "共享任务", "限制任务暂存原文件与处理副本的合计大小，超出会停止本次获取。大视频封装可能同时保留两份文件。已发布内容按发布时的预算继续访问。", "字节", 20 << 30, 1 << 20, 1 << 40},
		{"maxFiles", "单任务文件数", "共享任务", "限制普通获取任务可处理的文件数，超出时无法完成获取。漫画按来源的选章页数计算。调高时同时检查「目录遍历条目」。", "个", 1000, 1, 100000},
		{"directoryEntries", "目录遍历条目", "共享任务", "限制检查一棵目录时遍历的条目数，根目录也计入。须大于「单任务文件数」和「整本目录总页数」中的较大值再加「整本章节数」。", "个", 20001, 100, 1000000},
		{"stagingEntries", "暂存遍历条目", "共享任务", "限制暂存扫描可检查的目录、分片和处理副本总数，超出会停止获取。至少应与「目录遍历条目」相同。", "个", 40100, 100, 1000000},
		{"minFreeMB", "磁盘保留空间", "共享任务", "下载盘剩余空间低于此值时会停止获取。调高可给其他服务预留更多空间，但会更早触发停止。设为 0 取消额外预留。", "MiB", 512, 0, 1048576},
		{"monitorMS", "资源检查间隔", "共享任务", "控制暂存占用、条目数和剩余磁盘空间的检查频率。间隔越短越早发现超限，也会更频繁地读取目录。", "毫秒", 500, 50, 60000},
		{"acquireSeconds", "单次获取时限", "共享任务", "限制一次获取阶段的总耗时，覆盖解析、下载、封装及完整解码。大文件或慢源可能在处理完成前超时，单次网络请求仍有各自时限。", "秒", 2700, 1, 604800},
		{"rpcSeconds", "执行端调用时限", "共享任务", "限制主服务等待执行端单次调用的时间。必须大于「预览处理时限」「漫画搜索时限」和「视频搜索时限」，给这些操作留出完成时间。", "秒", 90, 1, 86400},
		{"previewSeconds", "预览处理时限", "共享任务", "限制一次预览生成元数据的时间。大目录或慢源可能需要更长时间。调整后仍须小于「执行端调用时限」。", "秒", 75, 1, 86300},
		{"previewTTLSeconds", "预览有效期", "共享任务", "控制生成的新预览可以提交多久。过期需重新预览。即使仍在有效期内，保存新策略后，未提交的旧预览也需重做。", "秒", 300, 1, 86400},
		{"maxPreviews", "同时有效预览", "共享任务", "限制执行端同时保留的有效预览数。名额用完时会拒绝新的预览。调高可容纳更多同时选章或选集的请求，也会保留更多元数据。", "个", 256, 1, 10000},
		{"maxAttempts", "任务执行次数", "共享任务", "包含首次执行。达到次数上限后，失败任务无法继续按普通重试流程执行。保存运行设置触发的安全恢复不计次数。", "次", 3, 1, 1000},
		{"maxOperations", "获取任务记录容量", "共享任务", "限制执行端可保留的获取任务记录数。达到容量会拒绝新任务。调低后仍可读取和恢复符合恢复条件的现有任务。", "条", 10000, 1, 1000000},
		{"legacyCatalogueRecovery", "旧漫画目录额外恢复", "共享任务", "开启后，特定旧版漫画目录错误且没有任何产物的任务可额外尝试一次，仍须通过安全校验。关闭后适用普通重试规则。", "开关", 1, 0, 1},
		{"batchItems", "前端批次数量", "共享任务", "限制前端一次批量提交可包含的独立任务数。超过时需分批提交。执行端仍按「同时下载任务」安排每个任务。", "个", 10, 1, 1000},
		{"keywordCharacters", "关键词长度", "搜索预算", "按 Unicode 字符限制漫画和视频搜索词的长度。降到搜索词长度以下时需缩短关键词，控制字符始终被拒绝。", "字符", 120, 1, 2000},
		{"searchPages", "搜索最大页码", "搜索预算", "限制漫画和视频搜索允许请求的最大页码。调高可以请求更靠后的页，黄果仍可能先达到列表、作品或集数的展开上限。", "页", 1000, 1, 100000},
		{"searchItems", "每页搜索结果", "搜索预算", "限制一次搜索响应最多返回的条数。调低时单页可见结果更少。「黄果逻辑页大小」不能超过此值。", "条", 100, 1, 1000},
		{"jmSearchSeconds", "漫画搜索时限", "JMComic", "限制整次 JMComic 搜索，含桥接调用与上游等待。较短时慢源可能提前超时，须小于「执行端调用时限」。", "秒", 20, 1, 86300},
		{"jmDefaultPages", "新来源默认选章页数", "JMComic", "设定新建 JMComic 来源时预填的选章页数上限。已建来源仍使用各自保存的限额。此值不能超过「整本目录总页数」。", "页", 1500, 1, 100000},
		{"jmCataloguePages", "整本目录总页数", "JMComic", "限制预览时读取的整本漫画总页数。即使只选一章，整本目录超限仍会拒绝。调高时检查目录条目和漫画桥接输出预算。", "页", 10000, 1, 100000},
		{"jmCatalogueChapters", "整本章节数", "JMComic", "限制整本漫画目录可解析的章节数。选中少量章节也需先通过目录校验。调高时检查目录条目和漫画桥接输出预算。", "章", 10000, 1, 100000},
		{"jmPhotoConcurrent", "漫画章节并发", "JMComic", "限制一本漫画可并行处理的章节数。与「漫画图片并发」叠加，例如同时处理 2 章、每章 3 张时，最多并行下载 6 张。", "个", 1, 1, 32},
		{"jmImageConcurrent", "漫画图片并发", "JMComic", "限制每个处理中章节的并行图片请求数。调高可能加快下载，也会增加网络占用和触发上游限流的机会。", "个", 1, 1, 32},
		{"jmRequestSeconds", "漫画请求超时", "JMComic", "限制漫画上游单次 API 或图片请求的等待时间。调低能更快结束慢请求，但在不稳定网络上更容易触发重试。", "秒", 20, 1, 3600},
		{"jmRequestRetries", "漫画请求重试", "JMComic", "设置漫画一次网络请求失败后的额外尝试次数。0 表示只请求一次，调高可能改善偶发失败，也会延长故障时的等待。", "次", 1, 0, 100},
		{"jmEmptyChapterAttempts", "空章节尝试次数", "JMComic", "仅处理上游返回成功却没有图片的章节，在原有候选节点中继续尝试。达到次数后仍无图时，无法按完整章节处理。", "次", 4, 1, 100},
		{"jmImagePixels", "单张漫画像素", "JMComic", "按宽 × 高限制每张漫画图片。超限图片无法通过校验。调高允许更大的原图，也可能增加解码内存占用。", "像素", 40000000, 1, 400000000},
		{"jmReusePages", "复用已完成漫画页", "JMComic", "开启后，同一任务恢复时可复用通过来源、摘要和图片校验的完整页。关闭后，恢复下载时会重新获取这些页面。", "开关", 1, 0, 1},
		{"jmTags", "漫画结果标签数", "JMComic", "限制每条漫画搜索结果展示的标签数。设为 0 时不返回标签。此值只影响搜索结果的标签。", "个", 20, 0, 1000},
		{"jmInputBytes", "漫画桥接输入预算", "JMComic", "限制传给漫画桥接程序的配置与选章 JSON 大小。一次选择很多章节且超限时会被拒绝，可减少单次选择或调高此值。", "字节", 16384, 16384, 1048576},
		{"jmOutputBytes", "漫画桥接输出预算", "JMComic", "限制漫画桥接程序返回的元数据大小。整本目录或搜索结果较大时，即使页数或条数合规，超出此值也会失败。", "字节", 262144, 4096, 16777216},
		{"jmCheckpointBytes", "漫画检查点预算", "JMComic", "限制漫画续传记录可以读取和写入的大小。记录每个已完成页面的校验信息，预算过小可能无法保存长篇漫画的检查点。", "字节", 4194304, 4096, 67108864},
		{"uavSearchSeconds", "视频搜索时限", "UAV/Huangguo", "限制整个 UAV 视频搜索桥接的时间。必须大于「黄果展开时限」，并小于「执行端调用时限」。", "秒", 30, 1, 86300},
		{"uavSourcePercent", "原视频占用比例", "UAV/Huangguo", "决定「单任务总占用」中最多给原视频多少空间。比例调高可容纳更大的原文件，但会缩小留给封装副本的余量。", "%", 50, 1, 99},
		{"uavFragmentConcurrent", "视频分片并发", "UAV/Huangguo", "限制原生 HLS 下载时同时获取的分片数。调高可能加快下载，也会增加带宽和连接压力，实际速度还受代理和站点限制。", "个", 1, 1, 64},
		{"uavSocketSeconds", "视频网络超时", "UAV/Huangguo", "限制视频下载器单次等待以及一个HLS资源正文的总获取时长。持续缓慢传输也会在到时后终止并按分片策略重试。调低可更早释放卡住的分片，调高可容忍慢连接。", "秒", 20, 1, 3600},
		{"uavRetries", "视频传输重试", "UAV/Huangguo", "限制直接视频HTTP传输失败后的额外尝试次数。有限HLS只保留一次HTTP续传以恢复部分分片，其他重试由「视频分片重试」管理，避免等待次数相乘。", "次", 1, 0, 100},
		{"uavFragmentRetries", "视频分片重试", "UAV/Huangguo", "限制同一个视频分片失败后的额外尝试次数。重试后仍缺片时，任务无法产出完整视频。", "次", 1, 0, 100},
		{"uavExtractorRetries", "视频提取重试", "UAV/Huangguo", "限制下载器未能解析出视频信息时可额外尝试的次数。达到上限后仍无法提取时，本次获取失败。", "次", 1, 0, 100},
		{"uavResume", "黄果分片续传", "UAV/Huangguo", "开启后，黄果仅在任务相同、清单摘要一致、分片账本有效时续传。关闭或条件不满足时，从头获取视频。", "开关", 1, 0, 1},
		{"uavFullRetries", "续传失败完整重下", "UAV/Huangguo", "已经命中黄果续传、但续传遇到普通传输或内容校验失败时，可从头重新下载的次数。0 关闭此回退。取消或安全校验失败时不会触发。", "次", 1, 0, 20},
		{"uavLedgerBytes", "分片账本预算", "UAV/Huangguo", "限制续传分片账本的大小。账本超限时无法作为续传依据，任务会重新获取完整视频。", "字节", 65536, 1024, 1048576},
		{"uavManifestBytes", "HLS清单预算", "UAV/Huangguo", "限制原始和规范化 HLS 清单的字节数。调高后，「视频桥接输出预算」至少要达到此值的两倍。", "字节", 524288, 1024, 8388608},
		{"uavFragments", "HLS分片数量", "UAV/Huangguo", "限制一个完整 HLS 清单可包含的分片数，进度和恢复也使用此预算。调高后，「HLS不同资源数」不能低于此值。", "个", 20000, 1, 200000},
		{"uavManifestDepth", "HLS嵌套层级", "UAV/Huangguo", "限制从 HLS 主清单向媒体清单逐层解析的次数。较复杂的嵌套清单超过此值时，无法继续解析。", "层", 4, 1, 32},
		{"uavResources", "HLS不同资源数", "UAV/Huangguo", "限制 HLS 清单中不同资源 URL 的数量，分片和密钥地址都占预算。须至少等于「HLS分片数量」。", "个", 20002, 1, 400000},
		{"uavOutputBytes", "视频桥接输出预算", "UAV/Huangguo", "限制视频桥接返回的解析 JSON 大小，须至少达到「HLS清单预算」的两倍。复杂清单超出后，解析结果无法交给下载器。", "字节", 1048576, 4096, 33554432},
		{"hgPageSize", "黄果逻辑页大小", "黄果搜索", "设定黄果每页最多展示多少真实单集。调高通常要展开更多作品才能填满一页，且不能超过「每页搜索结果」。", "集", 100, 1, 1000},
		{"hgListings", "黄果展开列表", "黄果搜索", "限制为生成所请求页而从头读取的上游列表页数。调低后，靠后的页面可能无法重建。调高会允许更多列表请求。", "页", 10, 1, 1000},
		{"hgSeries", "黄果展开作品", "黄果搜索", "限制一次黄果搜索可展开的不同作品数，跳过的前页也计入。超过上限会结束搜索，缩小关键词范围可减少展开量。", "部", 100, 1, 10000},
		{"hgEpisodes", "黄果检查集数", "黄果搜索", "限制一次黄果搜索实际检查的总集数，跳过页和重复记录也计入。调高可能查到更深的结果页，同时增加展开工作量。", "集", 5000, 1, 1000000},
		{"hgSeriesEpisodes", "黄果单作品集数", "黄果搜索", "限制一个黄果作品可检查的真实集数。过长的作品可能无法完成展开。此值不能大于「黄果检查集数」。", "集", 1000, 1, 100000},
		{"hgSearchSeconds", "黄果展开时限", "黄果搜索", "限制一次黄果搜索从列表、作品到重试的总耗时。调高可容许更复杂的展开，仍须小于「视频搜索时限」。", "秒", 22, 1, 86200},
		{"hgRequestSeconds", "黄果元数据超时", "黄果搜索", "限制单次黄果页面或元数据请求的等待时间。「黄果展开时限」剩余时间较短时，会更早停止等待。", "秒", 12, 1, 3600},
		{"hgResponseBytes", "黄果页面响应预算", "黄果搜索", "限制单个黄果站点元数据响应大小。超限时无法解析该响应。调高可容纳较大的页面，也会增加单次读取量。", "字节", 4194304, 1024, 67108864},
		{"hgPlaybackBytes", "黄果播放元数据", "黄果搜索", "限制用于解析黄果播放地址的匿名 JSON 响应大小。响应超限时，本次播放元数据解析失败。", "字节", 262144, 1024, 8388608},
		{"hgTransientRetries", "黄果暂时失败重试", "黄果搜索", "设置黄果页面遇到暂时网络错误时的额外请求次数。0 表示不重试。每次尝试都消耗同一搜索的展开时间。", "次", 2, 0, 100},
		{"hgRetryAfterSeconds", "黄果重试等待上限", "黄果搜索", "限制遇到服务器要求稍后重试时可接受的等待时间。要求等待更久时结束本次请求，仍受剩余展开时间限制。", "秒", 10, 0, 3600},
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
