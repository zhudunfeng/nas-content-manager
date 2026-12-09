# 漫画、视频、图片合集功能

## Goal

为漫画、视频、图片增加持久化合集管理，方便用户把相关内容组织在一起并集中浏览。

## What I already know

- 用户明确要求漫画、视频、图片支持合集。
- 当前项目为 Go 后端与 Vue/TypeScript 前端；已有 Collection 命名用于内容采集，需要避免混淆。
- 本次新建独立任务；此前 UAV 下载进度任务保持 review 状态。

## Assumptions (temporary)

- 合集属于当前用户，可以手动创建、修改、删除，并添加或移除已有媒体。
- 删除合集仅解除组织关系，不删除媒体文件。
- 用户已确认按漫画、视频、图片分别创建合集，不允许混合类型。

## Open Questions

- 无阻塞问题；其余交互沿用项目惯例。

## Requirements (evolving)

- 三类内容均能使用合集功能。
- 用户已确认新建、改名、删除合集，以及添加、移除已有内容的范围。
- 每个合集限定一种媒体类型，一个媒体可加入多个同类型合集。
- 合集列表、成员浏览和加入入口支持现有响应式界面，成员沿用原阅读/播放入口。
- 遵守现有用户访问控制、媒体入库和回收站行为。

## Acceptance Criteria (evolving)

- [x] 三类内容都能创建合集、查看合集内容、添加及移除成员。
- [x] 合集和成员关系持久化，且不会绕过现有媒体访问控制。
- [x] 删除合集不会删除原始媒体。
- [x] 改名、重复加入、跨类型拒绝、跨账号隔离、授权撤销和回收恢复行为正确。
- [x] 重启保持数据，schema9 升级、当前头备份与离线账号维护兼容。
- [x] 375/768/1024/1440 像素与两种主题可操作，原生弹窗焦点与 Escape 正常。

## Definition of Done

- 完成必要的后端与前端检查，记录验证证据。
- 新增方法、字段、配置与关键业务逻辑遵循中文注释、类型和日志约定。
- 临时测试与工具通过 scripts/project_env.py 运行，生成的临时测试类完成后清除。
- 更新适用规范，记录交付、限制和后续事项；不自动提交或归档。

## Out of Scope (temporary)

- 自动规则生成合集、外部平台合集同步。
- 混合类型合集、跨账号共享合集、手动排序和自动连播。

## Technical Approach

- 延用 Go/SQLite/Vue，无新增依赖。增量 schema10 新建 STRICT media_albums 与 media_album_items；冻结历史迁移。
- 合集为个人状态，管理员与成员均可管理自己的合集；每账号最多 200 个合集。名称 trim 后 1..80 个字符，类型创建后固定，改名使用 revision 防覆盖。
- MediaAlbum DTO：id:number、name:string、type:'video'|'image'|'comic'、revision:number、itemCount:number、coverUrl:string（无可见成员时为空）、containsItem:boolean（可选 itemId 的成员关系，默认 false）、createdAt:string、updatedAt:string。所有字段有中文注释。
- GET /api/albums?type=<可选类型>&itemId=<可选已授权媒体> → {albums:MediaAlbum[]}；POST /api/albums {name,type} → 201 {album:MediaAlbum}。
- PATCH /api/albums/{id} {name,revision} → {album:MediaAlbum}；DELETE /api/albums/{id} → {ok:true}，仅移除关系。
- PUT /api/albums/{id}/items/{itemId} 与 DELETE 同路径（无请求体）→ {ok:true}，幂等加入/移除，写入时校验本人所有权、同类型、实时媒体授权及回收过滤。
- GET /api/items?albumId=<合集ID> 延用原 ItemPage，外人或不存在合集返回404，授权空合集返回有效空页。
- 列表数量、封面和成员全部使用实时授权/回收条件；回收期间保留关系，永久清理时外键级联移除关系。
- 前端独立 MediaAlbums.vue 页面（桌面侧栏、移动更多入口），按三类标签展示合集，支持创建/改名/确认删除、成员分页与加入内容搜索。内容详情嵌入 ItemAlbumPicker.vue，可选择同类型合集及创建；不嵌套原生模态。
- 合集里的媒体沿用 App.openDetails / startReading 和 ReaderDialog；图片浏览保留当前合集页的上下文。
- 会话切换清空合集及异步结果；取消卸载或被替代的请求。未知写入结果先提供读取刷新，不自动重放创建/改名。

## Decision

- 用户已明确确认按类型分别建合集，并接受 CRUD 与成员管理范围。
- 优先复用已有媒体分页、权限条件与读播组件，不引入新的播放器或通用 CRUD 框架。

## Research References

- [research/architecture.md](research/architecture.md) — 当前架构、权限、迁移与前端接入位置。

## Technical Notes

- 本地构建与工具入口：`python -B scripts/project_env.py -- <命令>`。
- 调研与设计保存在当前任务目录。
