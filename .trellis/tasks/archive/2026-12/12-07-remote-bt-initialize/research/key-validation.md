# Jackett API Key 校验修复与行为证据

## 实际修复

`internal/enginehelper/files.go:239` 的 `readJackettKey` 保留原32字节长度要求，把错误的hex-only字符集改为明确的ASCII `a-z/A-Z/0-9`。固定镜像上游实际生成包含 `g-z` 的32位小写字母数字串，原校验导致认证探测前就拒绝配置，最终只报告健康检查超时。旧大小写hex配置仍兼容；不trim、不重置、不重写现有配置或密钥。文件预算、目录树/普通文件/符号链接检查与安全中文错误保持原行为。字段和关键逻辑已补中文注释。

已由部署主代理获取的固定上游来源：

- `Jackett/Jackett` tag `v0.24.3065`，`src/Jackett.Common/Services/ConfigurationService.cs:288`：`config.APIKey = StringUtil.GenerateRandom(32);`。
- 同tag `src/Jackett.Common/Utils/StringUtil.cs:188`，190行字符集为 `abcdefghijklmnopqrstuvwxyz0123456789`。
- 任务PRD记录目标实际32字符非hex密钥，宿主、主应用及助手网络认证发现均HTTP200。远端密钥未复制到本地。

## 已执行的行为检查

临时测试直接调用真实 `Service.readJackettKey`，创建独立配置文件，而非单独复写字符谓词。所有样例均为生成的测试值，日志只含用例标签和通过状态。

| 场景 | 实际结果 |
| --- | --- |
| 默认非hex字母数字、原小写/大写hex、混合ASCII字母、数字 | 接受并返回原值；配置字节、mtime和mode不变 |
| 空、31/33字节、前后空格、tab/LF/NUL、短横线/下划线/斜杠/& | 拒绝，返回空密钥，错误不包含测试密钥 |
| 总UTF-8长度仍为32字节的汉字、全角和希腊字符 | 拒绝，未因长度相符而接受Unicode |
| 坏JSON、错误字段类型、null、缺字段 | 拒绝 |
| 总配置65536/65537字节 | 准确接受边界、拒绝超预算 |
| 缺文件、配置为目录、文件链接、父目录链接 | 拒绝 |

Windows原生执行30子场景：**28通过、2能力跳过**（无创建符号链接权限），见 `key-unit-evidence.txt`。

相同测试源码交叉编译Linux amd64后，经Ubuntu-22.04 WSL执行：**30子场景全部通过、0跳过**，见 `key-unit-linux-evidence.txt`。该轮只验证文件读取与链接边界；不是目标Docker、Linux UID/fsuid、seccomp或实际NAS性能证据。Windows测试使用当前驱动器根路径适配Linux助手的无盘符目录遍历，未修改生产路径逻辑。

测试源码SHA-256：`71fdbbe0e61ed1ef10fe75c778d07b8038a1a9bd2123799c9f564e9d0c7d0ab7`。按AGENTS要求，已精确删除新增 `internal/enginehelper/jackett_key_deployment_test.go`；未删除既有测试。Linux测试产物留在 `.runtime/bin/jackett-key-linux.test`，SHA-256 `4da0e2252d6ad1bf31c166d7a81a681402389df36c07264293564d88395b5e53`。

## 工程检查

所有命令由 `python -B scripts/project_env.py --` 限制缓存与临时目录。

- helper包与入口 `go vet ./internal/enginehelper ./cmd/nas-engine-helper`：通过。
- `go build -o .runtime/bin/engine-helper-key-windows.exe ./cmd/nas-engine-helper`：通过；产物SHA-256 `f60608f96001680e13759985906595845885e0a403957e6c767bb5f5266374b5`。
- 临时单测清理后的 `go test ./internal/enginehelper ./cmd/nas-engine-helper`：通过，仅包编译，两包均无测试文件。
- `.tools/go/bin/gofmt.exe -l internal/enginehelper/files.go`：无输出，已格式化；作用文件的 `git diff --check`：通过。
- 初次直接 `gofmt` 因不在PATH失败；定位仓库Go工具链后通过同一环境包装调用绝对可解析工具，未改用户环境或Go全局配置。
- 最终生产源码 `files.go` SHA-256：`2da349fbbdda708801ada2a66b05af023b89fd84453b42dc923fbced6f31fac4`。

## 边界与后续

本实施代理未修改文档/spec、未操作远端、未提交或归档。主代理负责更新现有engine-bootstrap-contract、只重建助手并重试原失败任务，以及实际认证/主应用接入验证。现有配置值必须保留；HTTP200或本地测试均不能替代最终部署验收。
