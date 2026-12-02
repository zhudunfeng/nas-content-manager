# 家庭共享回归交付与证据

## 本代理实际交付

- 新增可独立运行的 `scripts/verify_family.py`，使用真实隔离 Go 进程、HTTP、SQLite 与媒体文件，覆盖首次设置、真实 schema6→7、管理员/成员、按库授权、个人状态隔离和多用户离线主管理员找回。
- `scripts/verify_schema.py` 保留冻结 v1–v5，并补充冻结 schema6 夹具。历史库使用仓库原迁移 DDL 和对应原列构造，不把当前库降低 `user_version` 冒充历史结构。
- `scripts/verify_account_offline.py` 维护真实 schema5/6 的单账号限制，增加 schema7 无效主管理员拒绝、5→6/6→5/7→6/6→7 的真实 CLI 版本漂移和真实 schema6 找回不迁移/不改备份所有权断言。
- 仅将 `scripts/verify.py`、`verify_account.py`、`verify_backup.py`、`verify_backup_store.py`、`verify_collection.py`、`verify_engine_bootstrap.py`、`verify_external.py`、`verify_jmcomic.py`、`verify_uav.py` 的当前数据库 head 预期更新为7，保留各域原验收强度；未来版本拒绝改为8。
- 未修改产品 Go、前端或主文档。未生成临时单元测试类，保留新增集成验证脚本，不提交、不归档。

## 最终候选产物与通过结果

本轮四组均明确使用 `.runtime/bin/nas-family.exe`，21748736 字节，SHA-256：

```text
fb9b5bca7eb4fa0f9f830e25dbec3adf0cbbce07e7a5c6b5473c1b2df7a08eb8
```

| 实际命令（均经 `python -B scripts/project_env.py --`） | 结果 | 原始结果路径 |
| --- | --- | --- |
| `python -B scripts/verify_family.py --binary .runtime/bin/nas-family.exe` | 329 项，passed | `.runtime/verify/family-20261130T083517285372Z-214d5a/result.json` |
| `python -B scripts/verify_account.py --binary .runtime/bin/nas-family.exe --offline` | 169 项＝在线83＋离线86，passed | `.runtime/verify/account-20261130T083814787128Z-8108a1/result.json`；同根 `offline/result.json` |
| `python -B scripts/verify_backup_store.py --binary .runtime/bin/nas-family.exe` | 18 项，passed | `.runtime/verify/backup-store-20261130T083731436063Z-2a765e/result.json` |
| `python -B scripts/verify_backup.py --binary .runtime/bin/nas-family.exe` | 38 项，passed | `.runtime/verify/backup-20261130T083519749568Z-7a698b/result.json` |

合计554项断言，不含首轮旧产物或失败运行的重复计数。全部最终 `result.json` 已读回，产物摘要相同，进程清理失败为空。

补充静态检查：37个 `scripts/verify*.py` 均使用 `ast.parse` 通过；所改已有验证脚本的 `git diff --check` 通过，仅显示 Git 的 LF/CRLF 提示。本代理不重复主代理负责的 Go/npm/浏览器检查。

## 家庭共享真实断言范围

- 真正 schema6 中的原 ID1、原弱密码/hash、修订5、旧Cookie和收藏/标签/进度，真实迁移后均保留，外键和完整性通过。
- 两个 viewer 具有交叠且不同的库授权；第三个 viewer 无授权；另一个 admin 无显式授权仍能访问全库。成员库 DTO 清空宿主路径，列表、总数、分类统计、库筛选、搜索均按授权收敛。
- 隐藏媒体详情/原文件/封面/TXT/漫画目录/漫画页均404，HEAD无正文，真实漫画未授权页被拒。授权原图、封面、漫画页为 `private, no-store`；视频256字节夹具精确 Range206，明确仅为协议证据。
- 只读成员对全局作业、主机浏览、配置、备份、库写、下载、采集、引擎、账号管理接口均403；未授权个人状态写404。
- 两个新成员初始收藏/标签/进度为空；写入各自不同状态后互不覆盖、筛选与标签搜索不串号，原管理员历史状态不变。
- `X-Qiku-User-ID` 绑定甲账号而Cookie属于乙账号时，详情读取及收藏/标签/进度写均401，乙状态无变化；正确乙绑定头仍可读写。本人会话读取/改密/撤销其他/撤销当前四类 self-account 端点也拒绝冲突绑定；密码hash/修订和乙的两个真实会话均保持。JSON API 与 self-account 保留既有 `no-store`。
- 严格账号创建类型、缺失/null/重复/大小写别名/未知字段、非法角色/授权/弱密码、重名和修订冲突均拒绝；ID1不可停用或降级。
- 授权变更、停用、密码重置、提权/降权立即撤销目标旧会话；恢复/重新登录只取得新权限。成员可以改本人密码并管理本人会话，不能撤销其他账号。
- 重启保留成员Cookie/授权/状态；快照为schema7，含授权表且外键完整；schema7离线仅重置主管理员，其他账号、会话、授权、个人状态和所有非账号表不变。

## 既有回归实际证据

- 完整账号在线83项覆盖真schema4迁移、原弱/中文密码兼容、请求体边界、真实改密/会话接口、严格JSON和再认证限流。
- 离线86项含真实 Windows Junction 租约、真实 DACL 写拒绝并恢复、真实专属 Console 模式关闭/恢复、键盘/系统事件/EOF取消、逐键32标点与退格、四个版本漂移、5/6不迁移找回和重启凭据。原始双流和可见Console屏幕在内存中先做秘密扫描，结果为true。Linux和NAS均为false。
- 备份38项为真实HTTP/SQLite大负载、并发业务字段一致性、HEAD、慢下载租约冲突、正常中断释放与重启。3次启动均正常停止，强制回收0，原始日志先查秘密后脱敏。
- 备份存储18项为真v5升7、五张STRICT表的默认关闭、稳定store身份、原业务列与旧Cookie、精确自增计数、未来8拒绝、冲突回滚和无扫描/目录副作用。5次启动（含2次预期拒绝）、3次正常停止、强制回收0，原始日志先查秘密后脱敏。

## 已保留的失败与诊断边界

1. `.runtime/verify/backup-store-20261130T083519701953Z-1edaff/result.json` 为失败，9个自定义断言完成。旧断言把 `sqlite_sequence` 当作完全不变业务表；schema7新增用户AUTOINCREMENT使其精确多出 `('users',1)`。逐列只输出字段名诊断确认其他原表原列相同。修复后要求原业务列完全一致、原序列条目完全一致且只允许此新增用户计数；未泛化忽略差异。最终新根18项通过。
2. `.runtime/verify/account-20261130T083517453179Z-1ef472/result.json` 为失败，在线83通过、离线38完成。新增6→7漂移被验证器旧Console helper自身目标白名单(5,6)拒绝。白名单精确补到(5,6,7)，最终新根完整169通过。失败没有改标为通过。
3. `.runtime/verify/family-20261130T083003867577Z-f3b3d5/result.json` 为较早295项通过，旧产物摘要 `04c19bbbf8112dbc8f4a2d1898bf24c71bf87885975115f58eac1dbe1e8abdfe`，不计入最终554项，也不代替新增绑定场景。
4. `.runtime/verify/family-sequence-probe-*` 仅为冻结历史库内部序列诊断夹具，无通过结果，不计断言。

## 可复用决策与后续

- 来源：`scripts/verify_schema.py`、`verify_backup_store.py`。新schema改变表的列或内部自增计数时，逐原列/原序列精确验证保留，并单独断言预期新增状态。不可因快照结构变更删掉数据保留检查。
- 来源：`scripts/verify_account_offline.py`。扩展被支持维护版本时，真实旧schema夹具、Console内部输入白名单、双向版本漂移矩阵必须同步；版本漂移测试改的是预检后user_version，刻意保持schema_version不变。
- 来源：`scripts/verify_family.py`。旧标签页绑定头必须同时验证媒体个人API和独立self-account入口，并校验密码修订/两个真实会话无副作用；单测401不足以证明没有误写。
- 永久契约由主代理同步 `.trellis/spec/backend/family-sharing-contract.md`、账号/备份相关spec和 `docs/verification.md`；本文件提供实际证据来源。
- Windows本机、协议夹具和浏览器/UI证据均不能替代真实NAS/Linux权限、磁盘故障、吞吐、实际视频解码或Docker/外部产品验收。本代理没有执行这些目标检查。
- 家庭验证复用 `AccountHarness` 的自有进程回收，不将其称为正常优雅停服或原始秘密日志扫描证据；真正正常停服证据来自两组 `BackupHarness` 回归。生成的SQLite快照/夹具含hash等敏感索引，只用于本地证据，不作为可公开附件。
