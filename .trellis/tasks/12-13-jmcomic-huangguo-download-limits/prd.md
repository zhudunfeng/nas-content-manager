# JMComic 与 UAV Huangguo 下载限制分析

## 目标

根据当前仓库代码，列出 JMComic 与 UAV Huangguo 下载链路中的具体限制、默认值、硬上限、配置入口及实际影响，并提供文件与行号依据。

## 范围

- 优先使用 codegraph CLI 检索实现，再读取必要源码和契约。
- 覆盖任务并发、页面/文件/字节预算、空间检查、超时、重试与续传、输入与媒体格式、预览有效期、网络与发布入库约束。
- 区分源码默认值、可配置范围和固定硬限制；不推断远端站点的未验证限制。
- 记录分析结论与验证证据；不修改业务代码，不执行实际下载或远程部署。

## 验收标准

- [x] 找到两个适配器及共享 worker 下载链路。
- [x] 每项主要限制具备明确数值或条件与源码位置。
- [x] 核实界面/配置与执行端的差异、重试和恢复边界。
- [x] 输出中文条目对照及完整本地分析记录。

## 已知上下文

- 用户所说的 `uav huangguo` 按仓库 UAV Huangguo 适配器核查。
- 当前分支 `auto`，分析开始时工作区干净，HEAD 为 `96fd84d`。
- 相关规范：`.trellis/spec/backend/jmcomic-contract.md`、`uav-contract.md`、`collection-contract.md`。
- 私有连接记录按 `.trellis/spec/guides/private-connection-records-guide.md` 处理，本次不需要读取真实连接信息。

## 产物

- `research/download-limits.md`：源码限制清单与验证证据。
