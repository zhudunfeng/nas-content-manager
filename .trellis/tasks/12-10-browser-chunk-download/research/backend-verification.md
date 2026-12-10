# 后端实现与验证

## 实际交付

- `internal/app/media.go`：对当前打开句柄的纳秒 mtime/size 生成 `X-Qiku-File-Version`，保留相同元数据的弱 ETag。
- 可选版本前置条件要求唯一精确匹配，不匹配409并输出固定中文提示与不含路径的业务日志，不返回源文件正文。
- `download=1` 强制附件；可选 `downloadUserId` 与实际 Cookie 账号规范十进制编号精确匹配，错误/重复/空值401。
- 原有权限、发布/回收站门禁、目录句柄、64位 `ServeContent`、私有禁缓存和播放响应不变。
- `scripts/verify.py` 保留可复用集成覆盖，没有新增长期单元测试源文件。

## 已执行验证（2026-12-10）

- `python -B scripts/project_env.py -- go vet ./...`：通过。
- `python -B scripts/project_env.py -- go test ./...`：通过；所有包暂无测试源，此项仅为编译证据。
- `python -B scripts/project_env.py -- go build -o .runtime/bin/nas.exe ./cmd/nas`：通过。
- Go 格式化使用本仓库 `.tools/go/bin/gofmt.exe`。普通 PATH 未安装 `gofmt`，显式使用现有项目工具后通过。
- `python -B scripts/project_env.py -- python -B scripts/verify_baseline.py --suite local --artifacts .runtime/bin --cases core --ffmpeg <本机现有FFmpeg> --ffprobe <本机现有ffprobe> --large-file`：隔离实例64项断言通过。

## 行为证据

- `../verification/core-manifest.json`：已保存本次运行与产物身份；其中运行期路径仅是历史定位，原始隔离目录按用户要求清理。
- `../verification/core-assertions.json`：实际64项成功断言，包含新增版本/分片/原生绑定、原五类内容、账号/备份和大偏移行为。清理结果见 `../verification/cleanup.json`。
- 多次1KiB片重建原文件，逐字节匹配；错误、空白、合并版本409；长度不变且同秒内mtime改变使旧版本失效；原生回退附件和绑定值验证；原鉴权仍有效。
- 5GiB稀疏样本在0、4294967313和尾部偏移读取准确64字节；并验证suffix、416、304与HEAD鉴权。

## 限制

- 稀疏文件只验证协议偏移，不代表真实NAS吞吐、磁盘或RSS。
- 元数据版本无法发现同长度并刻意保留纳秒mtime的修改，不是内容哈希或不可变快照。
- 此轮core使用启动前已存在的前端构建，验证的是后端接口。最终分片UI另经38项真实Edge/OPFS断言验证，见 `browser-verification.md`，不能将旧构建的core运行冒充新页面验收。
- 未部署远端、未访问真实媒体或用户数据库。
