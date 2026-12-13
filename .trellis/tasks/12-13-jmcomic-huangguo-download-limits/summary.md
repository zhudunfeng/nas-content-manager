# 下载限制分析交付

日期：2026-12-13。分析基线：`auto` / `96fd84d`。本任务交付为源码分析文档，不代表产品行为修改或远端下载验收。

## 实际交付

- `research/download-limits.md` 保存共享门禁、JMComic 和 UAV Huangguo 的具体数值、配置入口、影响与源码行号。
- 建立并使用本地 codegraph 索引，确认桥接调用链；只新增任务材料并补充既有规范说明。

## 可复用要点与踩坑

- 字节预算先冻结主服务/worker 最小值；UAV 原文件额外减半，20 GiB 总预算对应默认 10 GiB 原文件。
- JMComic 选章预算与整本目录绝对预算不同：整本超过 10000 页时无法先选章绕过目录校验。
- 主服务 RPC 25 s 先于 worker 预览 75 s；不能仅看 worker 超时判断页面为何提前失败。
- Huangguo 续传绑定清单文本摘要，签名地址变化可能触发全量重下；通用搜索页码与真实展开深度也不同。
- 新知识已补充至 `.trellis/spec/backend/collection-contract.md`、`jmcomic-contract.md` 和 `uav-contract.md`。

## 验证证据

`codegraph status` 显示 425 文件、10097 节点、32626 边且索引最新；CLI callers/callees 与源码核对详见 `research/download-limits.md`。文档链接与行号、PRD 验收标准、Git 差异采用本次静态检查核对。没有运行产品测试、真实下载或远端验收，没有生成临时单元测试。

## 未完成事项和下一步

用户请求的源码限制分析已完成。特定部署的生效环境值、真实站点响应和具体失败任务的根因未验证；需要时按报告中的冻结预算、清单恢复与阶段日志逐项核对。保持未提交、不归档，等待后续人工审阅及 Git 提交。
