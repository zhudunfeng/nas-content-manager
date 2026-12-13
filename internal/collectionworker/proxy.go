package collectionworker

import (
	"context"
	"crypto/rand"
	"encoding/base64"
	"errors"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	contract "nas-content-manager/internal/collectioncontract"
)

// errNetworkPolicyDenied 用于区分网络授权拒绝与普通连接故障。
var errNetworkPolicyDenied = errors.New("network policy denied")

// publicProxy 对每次实际连接实施不可变DNS和IP策略，仅授权插件代理允许NAS私网。
type publicProxy struct {
	runtime      atomic.Pointer[proxyRuntime] // 不可变网络资源策略和传输池。
	active       int                          // 在mu下维护的活动连接准入数。
	allowPrivate bool                         // 仅该代理认证身份允许RFC1918、ULA与环回服务。
	server       *http.Server                 // 仅绑定本机环回临时端口。
	url          string                       // 只在工具私密环境中使用的认证代理地址。
	auth         string                       // 随机代理认证值。
	mu           sync.Mutex                   // 保护关闭准入和隧道连接。
	closed       bool                         // 禁止关闭后加入新隧道。
	connections  map[net.Conn]bool            // 已劫持的CONNECT连接归属。
	wg           sync.WaitGroup               // 等待隧道处理结束。
	uavRoutes    map[string]uavRelayResource  // 当前操作独占的有限HLS资源映射，结束即撤销。
}

// proxyRuntime 把传输参数与池绑定到同一个已校验策略，不并发修改http.Transport。
type proxyRuntime struct {
	limits    contract.DownloadLimits // 当前只读网络预算。
	transport *http.Transport         // 固定网络校验器创建的连接池。
}

// setRuntimeLimits 发布新的传输池，旧活动请求仍由原上下文和进程归属退出。
func (p *publicProxy) setRuntimeLimits(limits contract.DownloadLimits) {
	transport := &http.Transport{Proxy: nil, DialContext: p.dial, TLSHandshakeTimeout: runtimeDuration(limits, "networkTLSSeconds"), ResponseHeaderTimeout: runtimeDuration(limits, "networkHeaderSeconds"), MaxIdleConns: int(limits.Value("networkHostConcurrent")), MaxConnsPerHost: int(limits.Value("networkHostConcurrent")), IdleConnTimeout: 30 * time.Second, DisableCompression: true}
	previous := p.runtime.Swap(&proxyRuntime{limits: limits.Clone(), transport: transport})
	if previous != nil {
		previous.transport.CloseIdleConnections()
	}
}

// newPublicProxy 建立默认拒绝私网的本机代理，工具必须显式使用该代理。
func newPublicProxy(ctx context.Context) (*publicProxy, error) {
	return newNetworkProxy(ctx, false)
}

// newNetworkProxy 建立独立认证的固定策略代理，禁止并发请求共享可变私网权限。
func newNetworkProxy(ctx context.Context, allowPrivate bool) (*publicProxy, error) {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return nil, err
	}
	secret := rand.Text()
	p := &publicProxy{allowPrivate: allowPrivate, connections: map[net.Conn]bool{}, auth: "Basic " + base64.StdEncoding.EncodeToString([]byte("worker:"+secret))}
	p.url = "http://worker:" + secret + "@" + l.Addr().String()
	p.setRuntimeLimits(contract.DefaultDownloadLimits())
	p.server = &http.Server{Handler: p, ReadHeaderTimeout: 10 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 32 << 10, BaseContext: func(net.Listener) context.Context { return ctx }}
	go func() { _ = p.server.Serve(l) }()
	return p, nil
}

// ServeHTTP 只代理HTTP(S)，对每个新连接重新解析并固定与本代理授权匹配的IP和端口。
func (p *publicProxy) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.Header.Get("Proxy-Authorization") != p.auth {
		w.Header().Set("Proxy-Authenticate", "Basic realm=collection")
		http.Error(w, "proxy authentication required", 407)
		return
	}
	p.mu.Lock()
	if p.closed {
		p.mu.Unlock()
		http.Error(w, "proxy closing", 503)
		return
	}
	if int64(p.active) >= p.runtime.Load().limits.Value("networkConcurrent") {
		p.mu.Unlock()
		http.Error(w, "proxy capacity", 503)
		return
	}
	p.active++
	p.wg.Add(1)
	p.mu.Unlock()
	defer func() { p.mu.Lock(); p.active--; p.mu.Unlock(); p.wg.Done() }()
	if r.URL.Scheme == "http" && r.URL.Host == "uav-media.invalid" {
		p.serveUAVMedia(w, r)
		return
	}
	if r.Method == http.MethodConnect {
		p.connect(w, r)
		return
	}
	if r.URL.Scheme != "http" || r.URL.User != nil || r.URL.Host == "" || r.ContentLength > 1<<20 {
		http.Error(w, "destination rejected", 403)
		return
	}
	if _, _, err := networkAddress(r.URL.Host, "80", p.allowPrivate); err != nil {
		http.Error(w, "destination rejected", 403)
		return
	}
	req := r.Clone(r.Context())
	req.RequestURI = ""
	req.Close = true
	stripProxyHeaders(req.Header)
	response, err := p.runtime.Load().transport.RoundTrip(req)
	if err != nil {
		http.Error(w, "destination unavailable", 502)
		return
	}
	defer response.Body.Close()
	stripProxyHeaders(response.Header)
	for k, values := range response.Header {
		for _, v := range values {
			w.Header().Add(k, v)
		}
	}
	w.WriteHeader(response.StatusCode)
	_, _ = io.Copy(w, response.Body)
}

// connect 建立有截止时间的HTTPS隧道，关闭时回收两个方向的所有连接。
func (p *publicProxy) connect(w http.ResponseWriter, r *http.Request) {
	host, port, err := networkAddress(r.Host, "443", p.allowPrivate)
	if err != nil || !p.allowPrivate && port != "443" {
		http.Error(w, "destination rejected", 403)
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), runtimeDuration(p.runtime.Load().limits, "networkConnectSeconds"))
	upstream, err := p.dial(ctx, "tcp", net.JoinHostPort(host, port))
	cancel()
	if err != nil {
		http.Error(w, "destination unavailable", 502)
		return
	}
	hijacker, ok := w.(http.Hijacker)
	if !ok {
		upstream.Close()
		http.Error(w, "tunnel unsupported", 500)
		return
	}
	client, buffer, err := hijacker.Hijack()
	if err != nil {
		upstream.Close()
		return
	}
	p.mu.Lock()
	if p.closed {
		p.mu.Unlock()
		client.Close()
		upstream.Close()
		return
	}
	p.connections[client] = true
	p.connections[upstream] = true
	p.mu.Unlock()
	defer func() {
		client.Close()
		upstream.Close()
		p.mu.Lock()
		delete(p.connections, client)
		delete(p.connections, upstream)
		p.mu.Unlock()
	}()
	deadline := time.Now().Add(runtimeDuration(p.runtime.Load().limits, "acquireSeconds"))
	_ = client.SetDeadline(deadline)
	_ = upstream.SetDeadline(deadline)
	if _, err = buffer.WriteString("HTTP/1.1 200 Connection Established\r\n\r\n"); err != nil {
		return
	}
	if buffer.Flush() != nil {
		return
	}
	done := make(chan struct{})
	go func() { _, _ = io.Copy(upstream, buffer); _ = upstream.Close(); close(done) }()
	_, _ = io.Copy(client, upstream)
	_ = client.Close()
	_ = upstream.Close()
	<-done
}

// Close 封闭代理准入，回收HTTP连接、隧道及等待中的处理器。
func (p *publicProxy) Close() {
	p.mu.Lock()
	p.closed = true
	for c := range p.connections {
		_ = c.Close()
	}
	p.mu.Unlock()
	_ = p.server.Close()
	p.runtime.Load().transport.CloseIdleConnections()
	p.wg.Wait()
}

// publicAddress 只接受无用户信息、无控制字符的HTTP固定端口目标。
func publicAddress(address string, defaultPort string) (string, string, error) {
	return networkAddress(address, defaultPort, false)
}

// networkAddress 校验HTTP(S)目标语法；非固定端口只有已授权私网IP才能在连接时通过。
func networkAddress(address string, defaultPort string, allowPrivate bool) (string, string, error) {
	if strings.ContainsAny(address, "@/\\?#\x00\r\n\t ") {
		return "", "", errors.New("destination rejected")
	}
	u, err := url.Parse("http://" + address)
	if err != nil || u.Hostname() == "" || strings.HasSuffix(u.Host, ":") || strings.Contains(u.Hostname(), "%") {
		return "", "", errors.New("destination rejected")
	}
	port := u.Port()
	if port == "" {
		port = defaultPort
	}
	number, portErr := strconv.Atoi(port)
	if portErr != nil || number < 1 || number > 65535 || !allowPrivate && port != "80" && port != "443" {
		return "", "", errors.New("destination rejected")
	}
	return u.Hostname(), port, nil
}

// publicDial 校验全部DNS答案并连接固定IP，防止解析重绑定和IPv4映射地址绕过。
func publicDial(ctx context.Context, network string, address string) (net.Conn, error) {
	return networkDial(ctx, network, address, false)
}

// dial 使用代理创建时冻结的策略，不读取请求可变字段或环境代理。
func (p *publicProxy) dial(ctx context.Context, network string, address string) (net.Conn, error) {
	return networkDialWithTimeout(ctx, network, address, p.allowPrivate, runtimeDuration(p.runtime.Load().limits, "networkConnectSeconds"))
}

// networkDial 校验全部DNS答案及端口后连接固定IP，禁止保留地址与解析重绑定绕过。
func networkDial(ctx context.Context, network string, address string, allowPrivate bool) (net.Conn, error) {
	return networkDialWithTimeout(ctx, network, address, allowPrivate, 12*time.Second)
}

// networkDialWithTimeout 按当前连接预算等待解析与连接，网络授权校验始终保持。
func networkDialWithTimeout(ctx context.Context, network string, address string, allowPrivate bool, timeout time.Duration) (net.Conn, error) {
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	host, port, err := net.SplitHostPort(address)
	if err != nil || network != "tcp" && network != "tcp4" && network != "tcp6" {
		return nil, errNetworkPolicyDenied
	}
	if _, _, err = networkAddress(address, port, allowPrivate); err != nil {
		return nil, errNetworkPolicyDenied
	}
	addresses, err := net.DefaultResolver.LookupNetIP(ctx, "ip", host)
	if err != nil || len(addresses) == 0 {
		return nil, errors.New("destination unavailable")
	}
	for _, ip := range addresses {
		if !networkIPAllowed(ip, port, allowPrivate) {
			return nil, errNetworkPolicyDenied
		}
	}
	var lastErr error
	for _, ip := range addresses {
		c, e := (&net.Dialer{Timeout: timeout, KeepAlive: 20 * time.Second}).DialContext(ctx, "tcp", net.JoinHostPort(ip.Unmap().String(), port))
		if e == nil {
			return c, nil
		}
		lastErr = e
	}
	return nil, lastErr
}

// networkIPAllowed 仅放行真实公网固定端口，或已授权的RFC1918、ULA与环回合法端口。
func networkIPAllowed(ip netip.Addr, port string, allowPrivate bool) bool {
	ip = ip.Unmap()
	number, err := strconv.Atoi(port)
	if err != nil || number < 1 || number > 65535 || !ip.IsValid() || ip.Zone() != "" {
		return false
	}
	// AWS 的 IPv6 元数据入口位于 ULA 内，不能随 NAS 私网授权一起放行。
	if ip == netip.MustParseAddr("fd00:ec2::254") {
		return false
	}
	if allowPrivate && (ip.IsPrivate() || ip.IsLoopback()) {
		return true
	}
	return (port == "80" || port == "443") && publicIP(ip)
}

// pluginNetworkKey 只在执行端内部上下文中保存插件私网授权，不能由工具环境授予。
type pluginNetworkKey struct{}

// withPluginNetwork 冻结本次固定插件权限；其他类型始终恢复公网策略。
func withPluginNetwork(ctx context.Context, kind string, allowPrivate bool) context.Context {
	return context.WithValue(ctx, pluginNetworkKey{}, allowPrivate && (kind == "uav" || kind == "jmcomic"))
}

// pluginPrivateAllowed 读取内部冻结权限，缺失时保持默认拒绝私网。
func pluginPrivateAllowed(ctx context.Context) bool {
	allowed, _ := ctx.Value(pluginNetworkKey{}).(bool)
	return allowed
}

// networkProxy 为当前意图选择独立认证代理，普通网页不能继承插件授权。
func (s *Service) networkProxy(ctx context.Context) *publicProxy {
	if pluginPrivateAllowed(ctx) && s.privateProxy != nil {
		return s.privateProxy
	}
	return s.proxy
}

// publicIP 排除环回、私网、链路本地、文档、保留和云元数据网络。
func publicIP(ip netip.Addr) bool {
	ip = ip.Unmap()
	if !ip.IsValid() || !ip.IsGlobalUnicast() || ip.IsPrivate() || ip.IsLoopback() || ip.IsLinkLocalUnicast() || ip.IsUnspecified() {
		return false
	}
	for _, text := range []string{"0.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4", "::/96", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32", "2002::/16", "fc00::/7", "fe80::/10"} {
		if netip.MustParsePrefix(text).Contains(ip) {
			return false
		}
	}
	return !ip.Is6() || netip.MustParsePrefix("2000::/3").Contains(ip)
}

// stripProxyHeaders 删除逐跳头和代理凭据，避免泄露到真实来源。
func stripProxyHeaders(h http.Header) {
	for _, key := range strings.Split(h.Get("Connection"), ",") {
		h.Del(strings.TrimSpace(key))
	}
	for _, key := range []string{"Connection", "Proxy-Connection", "Proxy-Authenticate", "Proxy-Authorization", "Keep-Alive", "TE", "Trailer", "Transfer-Encoding", "Upgrade"} {
		h.Del(key)
	}
}
