package collectionworker

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"regexp"
	"strings"
	"unicode"
	"unicode/utf8"

	contract "nas-content-manager/internal/collectioncontract"
)

// uavHuangguoHTTPDiagnostic 仅允许固定HTTP状态范围及固定说明，不接受额外远端正文。
var uavHuangguoHTTPDiagnostic = regexp.MustCompile(`^(?:黄果站点返回 HTTP [1-5][0-9]{2}（HG-S019），请检查站点访问状态|黄果预览站点返回 HTTP [1-5][0-9]{2}（HG-R037），请检查站点访问状态|黄果媒体清单拒绝访问（HG-R033，HTTP 40[13]），请重新预览并检查站点访问状态)$`)

// uavHuangguoLegacyReasons 将已审核的旧桥接固定文案细化为带阶段编号的诊断。
var uavHuangguoLegacyReasons = map[string]string{
	"黄果站点拒绝访问（HTTP 403），请检查站点访问状态及当前域名会话": "黄果站点拒绝访问（HG-A003），请检查站点访问状态及当前域名会话",
	"保存的视频会话已失效或被站点拒绝，请更新当前域名的会话后重试":      "黄果当前域名的浏览器会话已失效或被拒绝（HG-A001），请更新会话后重试",
	"当前站点或镜像尚未配置有效会话":                     "黄果认证模式缺少当前域名的有效会话（HG-A002），请配置会话后重试",
}

// uavHuangguoBridgeMessages 只允许受信桥接中的固定诊断，新增文案须同步回归验证。
var uavHuangguoBridgeMessages = map[string]bool{
	"黄果单集公开数据缺失或身份不符（HG-R001），请重新搜索后预览":           true,
	"黄果该单集使用未支持的私有播放器（HG-R002），请更换公开播放资源":         true,
	"黄果匿名播放接口拒绝访问（HG-R003），请检查站点访问状态":             true,
	"黄果播放接口数据超过安全上限（HG-R004），请检查站点更新后重试":          true,
	"黄果播放接口返回非JSON内容（HG-R005），请检查站点访问状态":          true,
	"黄果播放接口未授权该单集（HG-R006），请更换单集后重试":              true,
	"黄果播放数据的单集身份或字段不符（HG-R007），请重新搜索后预览":          true,
	"黄果播放接口请求未完成（HG-R008），请检查容器网络后重试":             true,
	"黄果播放数据的CDN开关类型不符（HG-R009），请检查站点更新后重试":        true,
	"黄果该单集没有公开HTTPS播放清单（HG-R010），请更换单集":           true,
	"黄果单集标题字段缺失（HG-R011），请更换单集后重试":                true,
	"黄果CDN访问字段缺失或不符合安全约束（HG-R012），请重新预览或检查站点更新":   true,
	"黄果媒体地址未使用允许的HTTPS来源（HG-R013），请更换资源":          true,
	"黄果作品或集号超过支持范围（HG-R014），请重新搜索后预览":             true,
	"黄果单集解析器未接受当前入口（HG-R015），请重新搜索后预览":            true,
	"黄果播放清单含非HTTPS资源（HG-R020），请更换单集后重试":           true,
	"黄果播放清单未返回可用成功响应（HG-R021），请稍后重新预览":            true,
	"黄果播放清单不是有效HLS内容（HG-R022），请检查站点访问状态或更换单集":     true,
	"黄果清单含未支持的扩展特性（HG-R023），请更换普通完整HLS资源":         true,
	"黄果播放清单需要分离音轨（HG-R024），请更换普通完整HLS资源":          true,
	"黄果清单未结束、无分片或分片数超限（HG-R025），请更换有限完整单集":        true,
	"黄果播放清单有缺片或无效时长（HG-R026），请更换单集后重试":            true,
	"黄果清单加密方式未受支持（HG-R027），请更换普通AES或未加密单集":        true,
	"黄果清单要求非普通AES密钥（HG-R028），请更换单集后重试":            true,
	"黄果清单的AES密钥地址或IV无效（HG-R029），请更换单集后重试":         true,
	"黄果该单集使用fMP4或初始化片段（HG-R030），请更换普通MPEG-TS单集":   true,
	"黄果规范化播放清单超过安全上限（HG-R031），请更换较短单集":            true,
	"黄果播放清单嵌套层级超过上限（HG-R032），请更换直接可用的单集":          true,
	"黄果播放数据文本编码无效（HG-R034），请检查站点更新后重试":            true,
	"黄果预览请求超时（HG-R035），请检查容器网络后重试":                true,
	"黄果预览连接中断（HG-R036），请检查容器网络后重试":                true,
	"黄果预览入口或选项未通过校验（HG-R038），请重新选择实际单集":           true,
	"黄果读取单集数据时遇到未识别结构（HG-R039），请检查站点更新后重试":        true,
	"黄果解析播放清单时遇到未识别结构（HG-R040），请检查站点更新后重试":        true,
	"黄果整理预览字段时遇到未识别结构（HG-R041），请检查站点更新后重试":        true,
	"黄果预览连接暂时不可用（HG-R054），请检查容器网络后重试":             true,
	"黄果搜索列表结构已变化（HG-S001），请检查站点更新后重试":             true,
	"黄果搜索作品数超过安全上限（HG-S002），请细化关键词后重试":            true,
	"黄果单作品超过当前集数预算（HG-S003），请调整下载设置或改用单集链接预览":     true,
	"黄果作品公开数据缺失或剧集身份不一致（HG-S004），请更换作品后重试":        true,
	"黄果作品页没有公开可用单集（HG-S005），请更换作品后重试":             true,
	"黄果页面超过当前元数据预算（HG-S006），请调整下载设置或细化关键词":        true,
	"黄果请求目标不符合公共网络策略（HG-S007），请检查站点入口":            true,
	"黄果域名未解析到可验证的公网地址（HG-S008），请检查容器网络与域名解析":      true,
	"黄果站点证书验证失败（HG-S009），请检查容器时间和证书环境":            true,
	"黄果站点请求未能完成（HG-S010），请检查容器网络后重试":              true,
	"黄果站点要求人工访问验证（HG-S011），请更新当前域名的浏览器会话":         true,
	"黄果页面跳转离开允许的搜索或作品路径（HG-S012），请检查站点入口变化":       true,
	"黄果站点返回了不完整跳转（HG-S013），请稍后重新搜索":               true,
	"黄果站点跳转超过安全次数（HG-S014），请检查站点访问状态":             true,
	"黄果作品链接不符合规范（HG-S015），请重新搜索后预览":               true,
	"黄果搜索展开超时（HG-S016），请细化关键词后重试":                 true,
	"黄果搜索连接中断（HG-S017），请检查容器网络后重试":                true,
	"黄果作品公开数据不是有效JSON（HG-S018），请检查站点访问状态":         true,
	"黄果站点暂时无法连接（HG-S020），请检查容器网络后重试":              true,
	"黄果读取搜索列表时遇到未识别结构（HG-S021），请检查站点更新后重试":        true,
	"黄果展开作品单集时遇到未识别结构（HG-S022），请检查站点更新后重试":        true,
	"黄果核对连续分页链接时失败（HG-S023），请检查站点更新后重试":           true,
	"黄果搜索列表未取得匹配的成功响应（HG-S024），请检查站点跳转后重试":        true,
	"黄果搜索列表跳转至未授权来源（HG-S025），请检查站点入口":             true,
	"黄果搜索页数超过展开预算（HG-S026），请细化关键词后重试":             true,
	"黄果搜索作品过多（HG-S027），请细化关键词后重试":                 true,
	"黄果搜索分集超过展开预算（HG-S028），请细化关键词后重试":             true,
	"黄果搜索列表页超过展开预算（HG-S029），请细化关键词后重试":            true,
	"黄果站点拒绝访问（HG-S030，HTTP 403），请检查站点访问状态及当前域名会话": true,
	"黄果站点会话已失效或被拒绝（HG-S031），请更新当前域名的会话后重试":        true,
}

// uavHuangguoBridgeReason 只返回审核过的固定诊断，任意原始异常都不能进入日志与API。
func uavHuangguoBridgeReason(action string, reason string) error {
	if mapped, ok := uavHuangguoLegacyReasons[reason]; ok {
		return errors.New(mapped)
	}
	if uavHuangguoBridgeMessages[reason] || uavHuangguoHTTPDiagnostic.MatchString(reason) {
		return errors.New(reason)
	}
	return fmt.Errorf("黄果%s的错误诊断未通过安全白名单（HG-P210），请核对执行端版本", uavHuangguoStage(action))
}

// decodeUAVBridgeOutput 严格校验成功协议与黄果错误对象，不将原始工具输出写入诊断。
func decodeUAVBridgeOutput(input uavInput, body []byte, output any) error {
	var failure struct {
		Error string `json:"error"` // 桥接进程提交的私有错误诊断。
	}
	if json.Unmarshal(body, &failure) == nil && failure.Error != "" {
		if input.Site != "huangguo" {
			return errors.New(safeExecutionError(errors.New(failure.Error)))
		}
		// 错误路径也只允许固定对象，不能利用错误字段绕过未知字段检查。
		decoder := json.NewDecoder(bytes.NewReader(body))
		decoder.DisallowUnknownFields()
		if err := decoder.Decode(&failure); err != nil {
			return uavBridgeDecodeError(input, err)
		}
		return uavHuangguoBridgeReason(input.Action, failure.Error)
	}
	decoder := json.NewDecoder(bytes.NewReader(body))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(output); err != nil {
		return uavBridgeDecodeError(input, err)
	}
	var extra any
	if decoder.Decode(&extra) != io.EOF {
		if input.Site == "huangguo" {
			return fmt.Errorf("黄果%s响应含额外JSON或尾随内容（HG-P205），请核对执行端版本", uavHuangguoStage(input.Action))
		}
		return errors.New("视频插件响应包含多余内容")
	}
	return nil
}

// uavBridgeSearchValidationError 将黄果成功响应的独立语义校验失败分解为具体字段原因。
func uavBridgeSearchValidationError(input contract.UAVSearchRequest, output contract.UAVSearchResponse, original error) error {
	if input.Site != "huangguo" {
		return original
	}
	if output.Site != input.Site {
		return errors.New("黄果搜索响应站点身份不匹配（HG-V001），请核对执行端版本")
	}
	if output.Query != input.Query {
		return errors.New("黄果搜索响应关键词未匹配原请求（HG-V002），请重新搜索并核对执行端版本")
	}
	if output.Page != input.Page {
		return errors.New("黄果搜索响应页码未匹配原请求（HG-V003），请重新搜索并核对执行端版本")
	}
	if len(output.Items) > 100 {
		return errors.New("黄果搜索响应超过一百条单集限制（HG-V004），请核对执行端分页版本")
	}
	seen := map[string]bool{}
	for _, item := range output.Items {
		if !contract.ValidUAVVideoID(input.Site, item.VideoID) {
			return errors.New("黄果搜索返回的单集编号不符合规范（HG-V005），请重新搜索并核对站点更新")
		}
		if seen[item.VideoID] {
			return errors.New("黄果搜索响应包含重复单集（HG-V006），请重新搜索并核对执行端分页版本")
		}
		if !utf8.ValidString(item.Title) || !utf8.ValidString(item.Duration) {
			return errors.New("黄果搜索标题或时长不是有效文本（HG-V007），请检查站点页面编码")
		}
		if len(item.Title) > 1200 {
			return errors.New("黄果搜索标题超过文本长度限制（HG-V008），请核对站点结构和执行端版本")
		}
		if len(item.Duration) > 40 {
			return errors.New("黄果搜索时长超过文本长度限制（HG-V009），请核对站点结构和执行端版本")
		}
		for _, character := range item.Title + item.Duration {
			if unicode.IsControl(character) {
				return errors.New("黄果搜索标题或时长包含控制字符（HG-V010），请核对站点结构和执行端版本")
			}
		}
		seen[item.VideoID] = true
	}
	return errors.New("黄果搜索响应未通过独立语义校验（HG-V011），请核对执行端协议版本")
}

// validateHuangguoMedia 分别校验黄果解析的身份、媒体、请求头与有限清单。
func validateHuangguoMedia(id string, media uavMedia) error {
	return validateHuangguoMediaForNetwork(id, media, false)
}

// validateHuangguoMediaForNetwork 保留独立身份与清单校验，仅授权意图接受私网服务端口语法。
func validateHuangguoMediaForNetwork(id string, media uavMedia, allowPrivate bool) error {
	return validateHuangguoMediaWithLimits(id, media, allowPrivate, contract.DefaultDownloadLimits())
}

// validateHuangguoMediaWithLimits 保留身份、网络与有限清单条件，采用本次清单预算。
func validateHuangguoMediaWithLimits(id string, media uavMedia, allowPrivate bool, limits contract.DownloadLimits) error {
	switch {
	case media.Site != "huangguo":
		return errors.New("黄果预览响应站点身份不匹配（HG-V101），请核对执行端版本")
	case media.VideoID != id:
		return errors.New("黄果预览响应单集编号不匹配（HG-V102），请重新预览并核对执行端版本")
	case len(media.Title) > 1200:
		return errors.New("黄果预览标题超过文本长度限制（HG-V103），请检查站点页面结构")
	case int64(len(media.Manifest)) > limits.Value("uavManifestBytes"):
		return errors.New("黄果预览媒体清单超过当前预算（HG-V104），请调整下载设置或更换单集")
	case !validUAVURLForNetwork(media.MediaURL, allowPrivate):
		return errors.New("黄果预览媒体地址不符合网络策略（HG-V105），请检查站点播放来源")
	case len(media.Headers) > 2:
		return errors.New("黄果预览返回过多媒体请求头（HG-V106），请核对执行端版本")
	}
	for key, value := range media.Headers {
		if key != "Referer" && key != "Origin" {
			return errors.New("黄果预览返回未允许的媒体请求头（HG-V107），请核对执行端版本")
		}
		if !validUAVURLForNetwork(value, allowPrivate) {
			return errors.New("黄果预览请求头地址不符合网络策略（HG-V108），请检查站点播放来源")
		}
	}
	switch {
	case media.Manifest == "":
		return errors.New("黄果预览未返回有限HLS清单（HG-V109），请更换单集或稍后重试")
	case !strings.HasPrefix(strings.TrimSpace(media.Manifest), "#EXTM3U") || !strings.Contains(media.Manifest, "#EXT-X-ENDLIST"):
		return errors.New("黄果预览清单缺少有限完整视频标记（HG-V110），请更换单集或稍后重试")
	case media.CDN != nil && !validUAVCDNForNetwork(*media.CDN, allowPrivate):
		return errors.New("黄果预览CDN凭据作用域不符合协议（HG-V111），请检查站点播放来源")
	case media.SourceIndex != 0:
		return errors.New("黄果预览响应包含其他站点的线路字段（HG-V112），请核对执行端版本")
	default:
		return nil
	}
}

// uavHuangguoStage 仅从固定动作生成诊断阶段，不回显外部输入。
func uavHuangguoStage(action string) string {
	switch action {
	case "search":
		return "搜索"
	case "resolve":
		return "预览解析"
	default:
		return "依赖探测"
	}
}

// uavBridgeProcessError 区分黄果进程层失败，其他站点保留现有错误语义。
func uavBridgeProcessError(input uavInput, err error) error {
	if input.Site != "huangguo" {
		return err
	}
	stage := uavHuangguoStage(input.Action)
	switch {
	case errors.Is(err, context.DeadlineExceeded):
		return fmt.Errorf("黄果%s超过执行时限（HG-P207），请缩小搜索范围后重试", stage)
	case errors.Is(err, context.Canceled):
		return fmt.Errorf("黄果%s请求已取消（HG-P206），请重新发起请求", stage)
	case errors.Is(err, errUAVProcess):
		return fmt.Errorf("黄果%s子进程未完整退出（HG-P208），请检查执行端进程状态：%w", stage, errUAVProcess)
	default:
		return fmt.Errorf("黄果%s进程异常退出且未返回诊断（HG-P209），请检查执行端运行时", stage)
	}
}

// uavBridgeDecodeError 保留严格JSON拒绝，同时说明黄果协议失败的具体类别。
func uavBridgeDecodeError(input uavInput, err error) error {
	if input.Site != "huangguo" {
		return errors.New("视频插件响应格式无效")
	}
	stage := uavHuangguoStage(input.Action)
	var syntax *json.SyntaxError
	var valueType *json.UnmarshalTypeError
	switch {
	case errors.Is(err, io.EOF):
		return fmt.Errorf("黄果%s进程没有返回JSON（HG-P201），请检查执行端运行时", stage)
	case errors.Is(err, io.ErrUnexpectedEOF), errors.As(err, &syntax):
		return fmt.Errorf("黄果%s进程返回的JSON不完整或语法损坏（HG-P202），请核对执行端版本", stage)
	case errors.As(err, &valueType):
		return fmt.Errorf("黄果%s响应字段类型不符合协议（HG-P203），请核对执行端版本", stage)
	case strings.HasPrefix(err.Error(), "json: unknown field "):
		return fmt.Errorf("黄果%s响应含未约定字段（HG-P204），请核对执行端版本", stage)
	default:
		return fmt.Errorf("黄果%s响应未通过JSON解码（HG-P211），请检查执行端协议兼容性", stage)
	}
}
