# .runtime 瘦身总结

## 实际交付

2026-12-11 完成用户授权的一次性本地清理。`.runtime` 从 **67,757,943,522 字节（63.105 GiB）** 降至 **2,863,483,420 字节（2.667 GiB）**，净减少 **64,894,460,102 字节（60.438 GiB，95.774%）**。清理后统计含新增 2,718,509 字节压缩审计清单。

- 删除 49,617 个文件、3,879 个目录，删除总字节 64,897,178,611；失败 0、跳过 0。
- 卷可用空间观测从 106,535,534,592 增至 171,484,860,416 字节，增加约 60.489 GiB；卷级数值会受到同时发生的其他磁盘活动影响，精确缩减采用目录前后统计。
- 删除了 11 份 `仅协议验证-5GiB.mp4` 生成夹具、历史测试程序、Go/Node/Python/npm 缓存、已结束的长路径测试暂存和部署 `source/` 展开副本。
- 保留 Go 模块和工具、私有插件运行时及许可证、专用 Python 环境、完整发布归档、冻结源码包/清单、数据库、媒体、验收报告/截图、S03 唯一暂停草稿以及常规应用入口和最新专项验收程序。
- 7 个既有测试链接未遍历、未删除；扫描错误 0。
- 未修改生产代码、远端主机或用户环境，未提交 Git，未生成单元测试类。

## 删除分类

| 类别 | 文件数 | 删除字节 |
| --- | ---: | ---: |
| 可重新生成的大文件偏移夹具 | 11 | 59,055,801,673 |
| 历史编译程序 | 243 | 3,262,560,598 |
| 可重建缓存与已结束暂存 | 16,287 | 2,202,795,178 |
| 部署源码展开副本及重复 node_modules | 33,074 | 375,960,608 |
| 部署助手字节码 | 2 | 60,554 |

## 验证证据

- [cleanup-result.json](cleanup-result.json)：真实删除数、失败/跳过、卷空闲空间。
- [inventory-after.json](inventory-after.json)：清理后逐顶层目录大小、文件数及未跟随链接。
- [retained-verification.json](retained-verification.json)：36,678 个保留文件逐一 SHA-256 与大小核对通过，无内容变化。
- [final-check.json](final-check.json)：压缩归档摘要正确，49,617 个清单文件全部确认不存在，7 个测试链接原样保留，统计相符。
- [environment-check.json](environment-check.json)：14 个目录变量均指向仓库 `.runtime` 内可访问目录，临时文件读写通过，`GOENV=off`。
- [smoke-checks.json](smoke-checks.json)：JMComic/UAV 完整材料校验及真实离线 probe、下载器版本、Go 应用构建元数据均退出 0；运行时 verify 要求使用固定清单名的绝对路径，首次相对路径调用被拒绝，修正调用后通过。
- [manifest-archive.json](manifest-archive.json)：大型前置盘点、逐文件删除清单及保留摘要已压缩至 `.runtime/verify/runtime-slim-20261211-manifest.json.gz`，完整解压读回相等，SHA-256 `4b200d1b398d55d932d660562d88d8305a5ca2e9e628defd9d717f5774ecadf1`。未压缩副本及一次性执行脚本已移除，避免维护记录本身膨胀。
- [清理边界研究](research/cleanup-boundaries.md) 与 [独立安全审查](research/safety-review.md)：保留依据、源码来源、路径保护、mtime 精度和 PowerShell 5.1/7 语法检查。
- 项目环境初始化、任务上下文校验及本轮文档 `git diff --check` 通过。没有全量构建或业务回归，以免立即重建缓存；历史报告保留不能计作本轮业务验收。

## 可复用决策、踩坑与约束

- 按冻结文件清单逐个核对大小/mtime 后删除；逐级拒绝链接与重解析点，不递归清空未知目录。
- `.runtime` 内并非都是缓存；保留 `tools` 完整闭包、`go/pkg`、`python/jmcomic-verify`、浏览器资料和唯一草稿。`verify/s0323-draft-pause/` 是尚未实现的 S03.2.3 检查点。
- sparse 标志不能证明实际占用很小。本轮 `fsutil file queryallocranges` 确认 5 GiB 样本全范围已分配；分别记录逻辑大小和卷空闲空间。
- Trellis 的 docs 默认上下文引用了不存在的 `.claude/commands/trellis/check.md`；本任务改为已有 `.agents/skills/trellis-check/SKILL.md`，上下文验证通过。
- 长期边界已补入 `.trellis/spec/backend/cross-platform-contract.md` 的 Development cache maintenance 及 `docs/project-build-environment.md`；具体一次性保留选择留在本任务，不提升为业务规则。

## 未完成事项和下一步

本次清理目标已完成。余下约 2.667 GiB 包含有效依赖、完整工具材料、历史报告和数据，未扩大删除。缓存会在后续构建时按需生成；历史报告中已删除的测试程序和生成夹具路径不再可直接使用，需要按原验证脚本重新生成。本任务不改变历史业务任务的验收状态；已恢复原当前任务 `12-11-huangguo-download-retry` 的上下文。
