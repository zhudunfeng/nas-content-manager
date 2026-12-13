package collectioncontract

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/url"
	"strconv"
	"strings"
	"time"
)

// JMComicAddressStatus 是实际客户端的地址观测，不参与预览或操作请求摘要。
type JMComicAddressStatus struct {
	Addresses JMComicAddresses `json:"addresses"` // 最近实际使用的有界地址和自动更新策略。
	UpdatedAt string           `json:"updatedAt"` // UTC观测时间，不代表目标站点始终可达。
}

// ValidateJMComicAddressStatus 核验执行端回显的地址与观测时间，拒绝任意上游响应。
func ValidateJMComicAddressStatus(value *JMComicAddressStatus) error {
	if value == nil {
		return nil
	}
	if err := ValidateJMComicAddresses(&value.Addresses); err != nil {
		return err
	}
	if _, err := time.Parse(time.RFC3339, value.UpdatedAt); err != nil {
		return fmt.Errorf("漫画地址观测时间无效")
	}
	return nil
}

// JMComicAddresses 保存单个漫画来源的完整地址与发现策略，不允许代码或代理参数。
type JMComicAddresses struct {
	APIDomains       []string `json:"apiDomains"`       // API候选主机列表，按依赖节点策略选择。
	ImageDomains     []string `json:"imageDomains"`     // 图片候选主机列表，覆盖内置图床。
	HTMLDomains      []string `json:"htmlDomains"`      // 网页候选主机列表，空时使用跳转入口发现。
	DomainServerURLs []string `json:"domainServerUrls"` // 获取最新API候选的HTTPS入口列表。
	RedirectURL      string   `json:"redirectUrl"`      // 网页域名发现跳转入口，当前固定API客户端不切换为网页客户端。
	PublicationURL   string   `json:"publicationUrl"`   // 网页地址发布页完整HTTPS入口。
	AutoUpdateAPI    bool     `json:"autoUpdateApi"`    // 是否从配置入口更新API候选列表。
	AutoUpdateImages bool     `json:"autoUpdateImages"` // 是否接纳API设置响应中的最新图床。
}

// DefaultJMComicAddresses 返回锁定2.7.12版本的独立默认配置，调用方可安全编辑。
func DefaultJMComicAddresses() JMComicAddresses {
	return JMComicAddresses{
		APIDomains:   []string{"www.cdnhjk.net", "www.cdngwc.cc", "www.cdngwc.net", "www.cdngwc.club"},
		ImageDomains: []string{"cdn-msp.jmapiproxy1.cc", "cdn-msp.jmapiproxy2.cc", "cdn-msp2.jmapiproxy2.cc", "cdn-msp3.jmapiproxy2.cc", "cdn-msp.jmapinodeudzn.net", "cdn-msp3.jmapinodeudzn.net"},
		HTMLDomains:  []string{},
		DomainServerURLs: []string{
			"https://rup4a04-c01.tos-ap-southeast-1.bytepluses.com/newsvr-2025.txt",
			"https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt",
			"https://rup4a04-c03.tos-cn-beijing.bytepluses.com.cn/newsvr-2025.txt",
		},
		RedirectURL: "https://jm365.work/3YeBdF", PublicationURL: "https://jmcomicgo.org",
		AutoUpdateAPI: true, AutoUpdateImages: true,
	}
}

// UnmarshalJSON 原子解析完整配置，拒绝缺失、未知、重复及显式null字段。
func (a *JMComicAddresses) UnmarshalJSON(data []byte) error {
	invalid := fmt.Errorf("漫画地址配置必须包含完整且唯一的有效字段")
	if len(data) > 8192 {
		return invalid
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	opening, err := decoder.Token()
	if err != nil || opening != json.Delim('{') {
		return invalid
	}
	var result JMComicAddresses
	fields := map[string]any{"apiDomains": &result.APIDomains, "imageDomains": &result.ImageDomains, "htmlDomains": &result.HTMLDomains, "domainServerUrls": &result.DomainServerURLs, "redirectUrl": &result.RedirectURL, "publicationUrl": &result.PublicationURL, "autoUpdateApi": &result.AutoUpdateAPI, "autoUpdateImages": &result.AutoUpdateImages}
	seen := map[string]bool{}
	for decoder.More() {
		key, keyErr := decoder.Token()
		name, ok := key.(string)
		if keyErr != nil || !ok || seen[name] || fields[name] == nil {
			return invalid
		}
		var raw json.RawMessage
		if decoder.Decode(&raw) != nil || bytes.Equal(bytes.TrimSpace(raw), []byte("null")) || json.Unmarshal(raw, fields[name]) != nil {
			return invalid
		}
		seen[name] = true
	}
	closing, err := decoder.Token()
	var extra any
	if err != nil || closing != json.Delim('}') || len(seen) != len(fields) || decoder.Decode(&extra) != io.EOF {
		return invalid
	}
	if err := ValidateJMComicAddresses(&result); err != nil {
		return err
	}
	*a = result
	return nil
}

// validJMComicHost 只允许ASCII主机、IP和合法端口，实际网络权限由执行端代理核验。
func validJMComicHost(value string) bool {
	if len(value) < 1 || len(value) > 253 || strings.TrimSpace(value) != value || strings.ContainsAny(value, "/\\?#@%") {
		return false
	}
	parsed, err := url.Parse("https://" + value)
	if err != nil || parsed.Host != value || parsed.User != nil || parsed.Hostname() == "" {
		return false
	}
	if port := parsed.Port(); port != "" {
		number, err := strconv.Atoi(port)
		if err != nil || number < 1 || number > 65535 {
			return false
		}
	} else if strings.HasSuffix(value, ":") {
		return false
	}
	host := parsed.Hostname()
	if net.ParseIP(host) != nil {
		return true
	}
	for _, label := range strings.Split(host, ".") {
		if len(label) < 1 || len(label) > 63 || label[0] == '-' || label[len(label)-1] == '-' {
			return false
		}
		for _, ch := range label {
			if !(ch >= 'a' && ch <= 'z' || ch >= 'A' && ch <= 'Z' || ch >= '0' && ch <= '9' || ch == '-') {
				return false
			}
		}
	}
	return true
}

// validJMComicEndpoint 限定无凭据、查询和片段的完整HTTPS入口，避免秘密混入公开配置。
func validJMComicEndpoint(value string) bool {
	if len(value) > 1024 || strings.TrimSpace(value) != value || strings.ContainsAny(value, "\\\r\n\t") {
		return false
	}
	parsed, err := url.Parse(value)
	return err == nil && parsed.Scheme == "https" && parsed.User == nil && parsed.RawQuery == "" && !parsed.ForceQuery && parsed.Fragment == "" && !strings.Contains(value, "#") && validJMComicHost(parsed.Host)
}

// ValidateJMComicAddresses 在应用和执行端共同约束地址数量、格式与完整配置体积。
func ValidateJMComicAddresses(value *JMComicAddresses) error {
	if value == nil {
		return nil
	}
	invalid := fmt.Errorf("漫画地址配置无效，请检查地址格式、重复项、数量和自动更新入口")
	for index, group := range [][]string{value.APIDomains, value.ImageDomains, value.HTMLDomains, value.DomainServerURLs} {
		if group == nil || len(group) > 8 || (index < 2 || index == 3 && value.AutoUpdateAPI) && len(group) == 0 {
			return invalid
		}
		seen := map[string]bool{}
		for _, entry := range group {
			key := strings.ToLower(entry)
			if seen[key] || index < 3 && !validJMComicHost(entry) || index == 3 && !validJMComicEndpoint(entry) {
				return invalid
			}
			seen[key] = true
		}
	}
	if !validJMComicEndpoint(value.RedirectURL) || !validJMComicEndpoint(value.PublicationURL) {
		return invalid
	}
	encoded, err := json.Marshal(value)
	if err != nil || len(encoded) > 8192 {
		return invalid
	}
	return nil
}
