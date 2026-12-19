# 漫集取消与查询性能修复发布

通过 `ssh instabox` 操作，连接真实值只在被忽略的 `.trellis/local/instabox-connection.md`。服务器发布材料位于 `/opt/nas-content-manager/.runtime/deploy/comic-cancel/release/`，私有副本、原始配置、状态包与完整日志不导出。

## 冻结、构建与候选

本轮是 auto@0495ec61e4c6afa47849422a4df9c0c80dfa17ee 加两个明确批准的工作树文件，不能称为纯HEAD镜像：

- internal/app/comic_series_api.go
- internal/app/comic_series_store.go

456个构建文件逐字节冻结，摘要6029b98db39058ad1960f253d0338d381910200f6e437545cb41a8aaad68d081。OCI ARM64前端类型/Vite、Go vet/test、NAS镜像构建终态passed/complete。未重建worker、helper或配套产品。

实际镜像：`nas-content-manager:comic-cancel-6029b98d`，ID `sha256:389c026aa0266cd9cc2fba0faef7ec7b8f5df7b86f0e23b31840d68ed32e2cf8`；NAS二进制SHA256 `d7c7e61e574abd9aaaa36e7d586f53e88aa4676b205254cf590c9e7db2d5aad7`。

候选从实际镜像提取二进制，原worker二进制独立核对。在无网络、无生产媒体与令牌的容器执行4handler取消、错误分类、路径边界临时测试，以及79项完整漫集集成回归。两次回收409失败保留；第二轮分类确定为既有扫描/回收忙碌锁。最终隔离wrapper先GET真实jobs等待无queued/running，再发一次原DELETE/restore，不重试写入、不改响应或断言。成功证据明确标注jobsIdlePrecondition，原产品锁未修改。

## 性能探针

`probe/`内保留同一只读在线SQLite backup副本和私有实际配置路径。旧构建源码与优化源码均2CPU/3GiB：旧45秒截止未完成，优化3次约5.4秒200且body摘要一致，发布谓词172个Item集合一致。探针不通过生产认证，不代表真实浏览器或并发吞吐。探索性人为根与最终实际根证据分开。

## 切换与备份

preflight确认schema13、16组事实SQL、143终态操作与27GB余量。rebaseline逐项核对原14个生产容器，保留原baseline；最终staging中extras0。inventory曾因当时自有诊断容器记录15，不用它代替最终容器保持证据。

只停止NAS，确认正常退出后复制DB/WAL/SHM到本轮新目录，现代SQLite生成一致性 `library.before.db` 并验证完整性/FK。备份SHA256 `90952f2b88ac7932d4c21ca1e8bcb63c00cd6061898416286769bd0c2a409e66`。私有状态包为 `state.before.private.tar.gz`；原两个源码在 `source-originals/`，原.env/Compose/Caddy在本轮.before文件。

仅发布两个源码和NAS镜像引用，Compose有效配置仅image变化。原13个非目标容器ID/image/环境/挂载/端口/网络保持，complete RW与父collection RO保留。schema仍13，未迁移或自动回写数据库。

## 恢复

这是同schema13修复。失败恢复先停NAS并确认PID0，再从静止副本读schema。确认13且当前源码/配置仍为本轮原值或候选时，可恢复这两个源码和原schema13镜像，再有界验证就绪。未知版本不降级、不覆盖数据库，受限尝试当前候选恢复可用性并保留诊断。旧schema12镜像不能使用。

本轮未触发恢复、未演练回退；不要自动恢复历史DB而丢弃发布后写入。禁止删除实际媒体、卷或全局prune。发布及验收脚本有已有终态拒绝重跑保护；后续核验必须准备新脚本和独立服务器/本地证据名，不能覆盖原记录。

## 验收与清理

线上verify逐项绑定运行image/binary，验证schema13完整性/FK、16组原业务摘要、worker操作/实例/设置、三域名正常CA/SNI、重点资源与142项Origin，以及MoviePilot/n8n。无生产登录、会话创建或真实采集。

临时单元源在本地internal/app和本轮probe内逐个确认后移除；二进制、结果与私有副本保留，不递归清理。发布后日志仅统计固定错误类别；无错误观察窗口不能被描述为未来流量保证。完整事实以本任务各JSON及独立review为准。
