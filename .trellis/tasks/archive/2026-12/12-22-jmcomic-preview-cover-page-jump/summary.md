# 交付复盘：JMComic 封面与跳页

- **实际交付**：`web/src/components/CollectionJMComicDialog.vue` 与 `CollectionJMComicCover.vue` 新增搜索指定页直达、单本/批量预览按需查看封面。隐藏、失效或换书时取消封面请求，不绑定任务；分页保留当前筛选和跨页勾选。
- **可复用决策**：可选 `totalPages` 由锁定插件的 `page_count` 提供，不从单页结果反推。主应用的 `internal/app/collection_jmcomic_cover.go` 仅凭有效预览及来源修订提取封面身份，经有认证的 worker 与受控代理取图；使用同源、不可缓存的小尺寸 JPEG，不暴露图床地址，不改内容哈希和数据库 schema。
- **踩坑与约束**：新旧 worker 的已知总页数不一定一致，空页、失败和非法输入要保留旧结果。不能在预览过程中或在多个批次条目中自动加载图片，避免额外带宽、显露内容或影响确认任务；不能用预览缓存或旧来源权限绕过授权。主应用、前端和 worker 需同步更新才能使用封面。
- **验证证据**：本目录 `verification.md`；覆盖真实主服务、worker、浏览器、固定依赖离线桥接及原漫画下载回归。长期契约已回写 `.trellis/spec/backend/jmcomic-contract.md` 和 `.trellis/spec/frontend/app-contract.md`；使用说明见 `docs/jmcomic.md`。
- **未完成事项与下一步**：未部署、提交或归档；真实 JMComic 图床、目标 NAS 及实体手机尚未验收。发布时一起更新应用/前端与 worker，用实际来源点开封面并验证跨页选择后的下载。无待补的本地功能。
