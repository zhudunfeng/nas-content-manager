package collectioncontract

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"net/url"
	"regexp"
	"slices"
	"strings"
	"unicode"
	"unicode/utf8"
)

// UAVAuth 是仅在私密来源和执行端之间流转的精确域名会话。
type UAVAuth struct {
	Host      string `json:"host"`      // 已审核的精确站点域名，不能包含协议、端口或路径。
	Cookie    string `json:"cookie"`    // 仅允许一项 cf_clearance Cookie，不接受其他登录令牌。
	UserAgent string `json:"userAgent"` // 与会话匹配的浏览器标识，不允许换行和控制字符。
}

// UAVOptions 冻结视频访问与播放选择，Auth 只能由可信主服务注入。
type UAVOptions struct {
	AccessMode string    `json:"accessMode,omitempty"` // 空或anonymous为匿名，auto按已保存会话选择，authenticated要求有效会话。
	Mirror     string    `json:"mirror,omitempty"`     // 空为自动镜像，非空只使用指定固定域名。
	Route      string    `json:"route,omitempty"`      // 空或auto为自动线路，SupJav可指定EVS/FST/VAS/LUC/VOE/TV/ST。
	Resolution string    `json:"resolution,omitempty"` // 空或highest为最高画质，另支持lowest/1080/720/480/360。
	Auth       []UAVAuth `json:"auth,omitempty"`       // 来源注入的精确域名会话，绝不在公开响应回显。
}

// uavLegacyID 使用规范链接的不可逆摘要固定兼容站点视频身份。
var uavLegacyID = regexp.MustCompile(`^[a-f0-9]{64}$`)

// uavXJishiID 限定兼容站点查询参数的十进制编号长度。
var uavXJishiID = regexp.MustCompile(`^[0-9]{1,18}$`)

// uavClearance 仅接受单个有界ASCII clearance值，禁止其他Cookie及请求头注入。
var uavClearance = regexp.MustCompile(`^cf_clearance=[A-Za-z0-9._~+/%=-]+$`)

// uavLegacyRules 固定旧版单视频路径，不接受历史上游的任意宽泛正则。
var uavLegacyRules = map[string]*regexp.Regexp{
	"jableorg": regexp.MustCompile(`^/[0-9]+\.html$`), "thisav": regexp.MustCompile(`^/[0-9]+\.html$`),
	"pigav": regexp.MustCompile(`^/[0-9]+\.html$`), "porn5f": regexp.MustCompile(`^/[0-9]+\.html$`),
	"tube85": regexp.MustCompile(`^/[0-9]+\.html$`), "porn91": regexp.MustCompile(`^/[0-9]+\.html$`),
	"pornbest": regexp.MustCompile(`^/[0-9]+$`), "javdblive": regexp.MustCompile(`^/[0-9]+\.html$`),
	"hanimexyz": regexp.MustCompile(`^/[0-9]+\.html$`), "porntw": regexp.MustCompile(`^/[0-9]+\.html$`),
	"pornjp": regexp.MustCompile(`^/[0-9]+\.html$`), "pornhk": regexp.MustCompile(`^/[0-9]+\.html$`),
	"pornhoho": regexp.MustCompile(`^/[0-9]+\.html$`), "pornnvr": regexp.MustCompile(`^/[0-9]+\.html$`),
	"video01":  regexp.MustCompile(`^/mp4/[A-Za-z0-9_-][A-Za-z0-9._/-]{0,399}$`),
	"pornlulu": regexp.MustCompile(`^/v/[A-Za-z0-9_-][A-Za-z0-9._/-]{0,399}$`),
	"mien321":  regexp.MustCompile(`^/index\.php/vodplay/[A-Za-z0-9_-][A-Za-z0-9_/-]{0,399}\.html$`),
	"aapp11":   regexp.MustCompile(`^/index\.php/vod/play/id/[0-9]+/[A-Za-z0-9_-][A-Za-z0-9_/-]{0,399}\.html$`),
	"seselah":  regexp.MustCompile(`^/v/[0-9]+/[A-Za-z0-9_-][A-Za-z0-9._/-]{0,399}$`),
	"xjishi":   regexp.MustCompile(`^/detail\.html$`),
}

// UAVSearchableSite 仅对上游真实提供搜索浏览器的五站开放搜索。
func UAVSearchableSite(site string) bool {
	return site == "jable" || site == "missav" || site == "hanime1" || site == "huangguo" || site == "supjav"
}

// UAVSiteHosts 返回每个固定适配器允许的精确入口域名副本。
func UAVSiteHosts(site string) []string {
	switch site {
	case "jable":
		return []string{"jable.tv", "fs1.app"}
	case "missav":
		return []string{"missav.ai", "missav.ws", "missav123.com", "missav.live"}
	case "hanime1":
		return []string{"hanime1.me", "www.hanime1.me"}
	case "huangguo":
		return []string{"huangguoai.com", "www.huangguoai.com"}
	case "supjav":
		return []string{"supjav.com"}
	case "jableorg":
		return []string{"www.jable.org"}
	case "thisav":
		return []string{"www.thisav.org"}
	case "pigav":
		return []string{"www.pigav.org"}
	case "porn5f":
		return []string{"www.porn5f.org"}
	case "tube85":
		return []string{"www.85tube.org"}
	case "porn91":
		return []string{"www.91porn.best"}
	case "pornbest":
		return []string{"www.pornbest.org"}
	case "javdblive":
		return []string{"www.javdb.live"}
	case "hanimexyz":
		return []string{"www.hanime.xyz"}
	case "porntw":
		return []string{"www.porntw.com"}
	case "pornjp":
		return []string{"www.pornjp.org"}
	case "pornhk":
		return []string{"www.pornhk.org"}
	case "pornhoho":
		return []string{"www.pornhoho.com"}
	case "pornnvr":
		return []string{"www.pornnvr.me"}
	case "video01":
		return []string{"www.video01.org"}
	case "pornlulu":
		return []string{"www.pornlulu.com"}
	case "mien321":
		return []string{"www.mien321.cc"}
	case "aapp11":
		return []string{"www.aapp11.life"}
	case "seselah":
		return []string{"www.seselah.com"}
	case "xjishi":
		return []string{"forum.xjishi.site"}
	default:
		return nil
	}
}

// ValidateUAVAuth 校验来源会话的精确域名、唯一性和可安全发送的文本边界。
func ValidateUAVAuth(auth []UAVAuth) error {
	if len(auth) > 32 {
		return fmt.Errorf("视频来源会话最多配置32个域名")
	}
	seen := make(map[string]bool, len(auth))
	for _, entry := range auth {
		known := false
		for _, site := range []string{"jable", "missav", "hanime1", "huangguo", "supjav", "jableorg", "thisav", "pigav", "porn5f", "tube85", "porn91", "pornbest", "javdblive", "hanimexyz", "porntw", "pornjp", "pornhk", "pornhoho", "pornnvr", "video01", "pornlulu", "mien321", "aapp11", "seselah", "xjishi"} {
			known = known || slices.Contains(UAVSiteHosts(site), entry.Host)
		}
		if !known || seen[entry.Host] || len(entry.Cookie) > len("cf_clearance=")+2048 || !uavClearance.MatchString(entry.Cookie) || len(entry.UserAgent) < 1 || len(entry.UserAgent) > 512 || !utf8.ValidString(entry.UserAgent) {
			return fmt.Errorf("视频会话域名、单项Cookie或浏览器标识无效")
		}
		for _, ch := range entry.UserAgent {
			if ch < 0x20 || ch > 0x7e {
				return fmt.Errorf("视频会话浏览器标识只能包含可打印ASCII字符")
			}
		}
		seen[entry.Host] = true
	}
	return nil
}

// ValidateUAVOptions 在私有协议两端校验固定选项和当前站点的会话作用域。
func ValidateUAVOptions(site string, options *UAVOptions) error {
	if !ValidUAVSite(site) {
		return fmt.Errorf("视频站点不受支持")
	}
	if options == nil {
		return nil
	}
	if !slices.Contains([]string{"", "anonymous", "auto", "authenticated"}, options.AccessMode) || !slices.Contains([]string{"", "highest", "lowest", "1080", "720", "480", "360"}, options.Resolution) {
		return fmt.Errorf("视频访问模式或画质无效")
	}
	if options.Mirror != "" && !slices.Contains(UAVSiteHosts(site), options.Mirror) {
		return fmt.Errorf("视频镜像不属于所选站点")
	}
	if !slices.Contains([]string{"", "auto", "EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST"}, options.Route) || site != "supjav" && options.Route != "" && options.Route != "auto" {
		return fmt.Errorf("视频播放线路不受支持")
	}
	if err := ValidateUAVAuth(options.Auth); err != nil {
		return err
	}
	for _, entry := range options.Auth {
		if !slices.Contains(UAVSiteHosts(site), entry.Host) || options.Mirror != "" && entry.Host != options.Mirror {
			return fmt.Errorf("视频会话与当前站点或镜像不匹配")
		}
	}
	if (options.AccessMode == "" || options.AccessMode == "anonymous") && len(options.Auth) > 0 {
		return fmt.Errorf("匿名模式不能携带视频会话")
	}
	return nil
}

// NormalizeUAVTarget 将固定站点视频链接转换为稳定身份，不接受任意资源解析入口。
func NormalizeUAVTarget(site string, videoID string, rawURL string) (string, string, error) {
	if !ValidUAVSite(site) {
		return "", "", fmt.Errorf("视频站点不受支持")
	}
	if rawURL == "" {
		if !UAVSearchableSite(site) || !ValidUAVVideoID(site, videoID) {
			return "", "", fmt.Errorf("请提供所选站点的有效单视频编号或链接")
		}
		return videoID, "", nil
	}
	if len(rawURL) > 2048 || strings.TrimSpace(rawURL) != rawURL || strings.ContainsAny(rawURL, "\\%") {
		return "", "", fmt.Errorf("视频链接格式无效")
	}
	for _, ch := range rawURL {
		if unicode.IsControl(ch) || ch > 0x7e {
			return "", "", fmt.Errorf("视频链接不能包含控制字符或非ASCII字符")
		}
	}
	u, err := url.Parse(rawURL)
	if err != nil || u.Scheme != "https" || u.User != nil || u.Opaque != "" || u.Fragment != "" || u.RawFragment != "" || u.Port() != "" || !slices.Contains(UAVSiteHosts(site), strings.ToLower(u.Host)) || u.RawPath != "" || u.ForceQuery || strings.Contains(u.Path, "//") {
		return "", "", fmt.Errorf("视频链接必须属于所选固定站点的HTTPS单视频入口")
	}
	u.Host = strings.ToLower(u.Host)
	for _, part := range strings.Split(u.Path, "/") {
		if part == "." || part == ".." {
			return "", "", fmt.Errorf("视频链接不能包含目录跳转")
		}
	}
	var id string
	switch site {
	case "jable":
		if !strings.HasPrefix(u.Path, "/videos/") || !strings.HasSuffix(u.Path, "/") || u.RawQuery != "" {
			return "", "", fmt.Errorf("Jable视频链接路径无效")
		}
		id = strings.TrimSuffix(strings.TrimPrefix(u.Path, "/videos/"), "/")
	case "missav":
		if u.RawQuery != "" {
			return "", "", fmt.Errorf("MissAV视频链接不能包含查询参数")
		}
		id = strings.TrimPrefix(strings.TrimSuffix(u.Path, "/"), "/")
	case "hanime1":
		values, parseErr := url.ParseQuery(u.RawQuery)
		if parseErr != nil || u.Path != "/watch" || len(values) != 1 || len(values["v"]) != 1 {
			return "", "", fmt.Errorf("Hanime1视频链接参数无效")
		}
		id = values.Get("v")
	case "supjav":
		path := strings.TrimPrefix(u.Path, "/")
		if strings.HasPrefix(path, "zh/") {
			path = strings.TrimPrefix(path, "zh/")
		} else if strings.HasPrefix(path, "ja/") {
			path = strings.TrimPrefix(path, "ja/")
		}
		if u.RawQuery != "" || !strings.HasSuffix(path, ".html") {
			return "", "", fmt.Errorf("SupJav视频链接路径无效")
		}
		id = strings.TrimSuffix(path, ".html")
	case "huangguo":
		parts := strings.Split(strings.Trim(u.Path, "/"), "/")
		if u.RawQuery != "" || len(parts) < 2 || len(parts) > 3 || parts[0] != "video" {
			return "", "", fmt.Errorf("黄果单集链接路径无效")
		}
		episode := "1"
		if len(parts) == 3 {
			if !strings.HasPrefix(parts[2], "ep-") {
				return "", "", fmt.Errorf("黄果链接缺少有效单集编号")
			}
			episode = strings.TrimPrefix(parts[2], "ep-")
		}
		id = "huangguo-" + parts[1] + "-ep-" + episode
	default:
		if rule := uavLegacyRules[site]; rule == nil || !rule.MatchString(u.Path) || strings.Contains(u.Path, "//") {
			return "", "", fmt.Errorf("兼容站点只接受固定格式的单视频链接")
		}
		if site == "xjishi" {
			values, parseErr := url.ParseQuery(u.RawQuery)
			if parseErr != nil || len(values) != 1 || len(values["id"]) != 1 || !uavXJishiID.MatchString(values.Get("id")) {
				return "", "", fmt.Errorf("兼容站点视频编号无效")
			}
			u.RawQuery = "id=" + values.Get("id")
		} else if u.RawQuery != "" {
			return "", "", fmt.Errorf("兼容站点视频链接不能包含额外查询参数")
		}
		sum := sha256.Sum256([]byte(u.String()))
		id = hex.EncodeToString(sum[:])
	}
	if !ValidUAVVideoID(site, id) || videoID != "" && videoID != id {
		return "", "", fmt.Errorf("视频编号与链接不匹配或无效")
	}
	return id, u.String(), nil
}
