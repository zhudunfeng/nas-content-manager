# BT 初始化兼容性修复独立复核

## Findings (fixed)

1. `.runtime/deploy-instabox/diagnose_bt.py` 原先仅以 `nas.engines.component=jackett` 查询宿主全部 Jackett 容器。多安装时可能读取其他实例日志，当前安装密钥脱敏不足以覆盖外部实例。现从当前 `engines/connections/current.json` 读取安装身份，增加 `nas.engines.installation` 标签过滤，并断言该安装仅一个固定 Jackett 实例。未改配置值或远端。
2. `.runtime/deploy-instabox/verify_bt.py` 原先从运行容器列表确认诊断容器已清理，无法发现已停止残留。现独立查询 `docker ps -a --format {{.Names}}`，准确断言本轮诊断名称不存在。未执行删除操作。

生产 `internal/enginehelper/files.go` 的最小 diff 未发现需修改的问题，复核未再改动生产源码。固定32字节长度结合ASCII范围接受上游默认非hex字母数字，兼容旧大小写hex；Unicode、空白、分隔符继续拒绝，未trim、重写或重置密钥。现有有界读取、安全路径检查与受控错误保留。通过Codegraph定位实际方法，并对照下游生产探针与私有连接使用路径。

## Findings (not fixed)

无阻止生产代码交付的未修复问题。目标实际验收由主代理继续执行并提供 `bt-verification.json`；本复核未登录或操作远端，不把本机编译、fixture或远端容器running当成最终业务接入证据。

复核时发现临时验收器仅接受qB登录HTTP200，而现有生产 `probeQB` 允许200/204；已通知主代理根据实际响应调整验收器，本代理按协作分工未修改认证部分。首次失败后的两引擎身份应与最终身份比较，来源标明诊断观察而非安装前baseline；主代理已记录首次观察的qB短ID `fa160370eba6`、Jackett短ID `14665e893b12`。

## Verification

- Lint：helper包/入口 `go vet ./internal/enginehelper ./cmd/nas-engine-helper` 通过；`gofmt -l` 无输出，作用范围 `git diff --check` 通过。Git的LF/CRLF提示不属于格式错误。
- TypeCheck/Build：真实 `go build -o .runtime/bin/engine-helper-key-review.exe ./cmd/nas-engine-helper` 通过。无前端变化，未重复前端构建。
- Tests：本代理运行清理后的 `go test ./internal/enginehelper ./cmd/nas-engine-helper` 通过，两包均无测试文件，仅计编译。已回读实施代理行为日志：Windows 28通过/2符号链接能力skip，Linux实际执行30子场景全过，包含文件及父目录链接拒绝；未新增重复单测。
- Scripts：`verify_bt.py`、`retry_bt.py`、`diagnose_bt.py` 三份AST通过。密钥只在远端配置和内存请求中使用；验证输出持久化安全任务、容器元数据、无密钥清单和受控结果，不保存Connection或Cookie。
- Cleanup：新增 `internal/enginehelper/jackett_key_deployment_test.go` 已不存在，未删除其他人的文件。
- Source：生产 `files.go` SHA-256 `2da349fbbdda708801ada2a66b05af023b89fd84453b42dc923fbced6f31fac4`，与实施代理记录相同。

所有检查通过 `python -B scripts/project_env.py --` 运行，缓存及临时输出留在仓库 `.runtime`。本复核未提交、归档、变更文档/spec或替换远端容器。长期密钥字符集合同由主代理回写现有 `engine-bootstrap-contract.md`。

## 主代理最终目标补验

后续生产task completed/revision35，qB attempt1、Jackett attempt2；远端54项断言全部通过，原始证据 `../bt-verification.json`。验收器已按生产合同接受实际登录HTTP204，并验证会话和v5.2.4；root私有凭据权限只通过Docker归档元信息检查。增加首次失败后两引擎ID保留与证据无秘密断言，所有容器清理检查包含停止实例。最终349个部署源码文件与本机清单一致，见 `../source-check.json`；长期规则已回写engine-bootstrap-contract。
