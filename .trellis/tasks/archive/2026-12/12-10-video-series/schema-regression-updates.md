# schema12 既有回归脚本同步

日期：2026-12-10。范围仅为既有 `scripts/verify*.py` 的当前运行头断言、输出说明和未来版本拒绝夹具；未改后端、前端或冻结历史DDL。新剧集验收脚本由主代理维护。

## 实际修改

- `scripts/verify_schema.py` 新增带中文解释的 `CURRENT_SCHEMA_VERSION: int = 12`。该常量用于当前头验收；`create_legacy_database` 的1–6冻结迁移来源、实际创建逻辑和版本入参保持原样。
- 以下16个既有脚本同步当前头12、快照和离线说明：`verify.py`、`verify_account.py`、`verify_account_offline.py`、`verify_automation.py`、`verify_backup.py`、`verify_backup_store.py`、`verify_collection.py`、`verify_engine_bootstrap.py`、`verify_external.py`、`verify_family.py`、`verify_jmcomic.py`、`verify_media_albums.py`、`verify_recycle.py`、`verify_uav.py`、`verify_uav_full.py`、`verify_uploads.py`。
- `verify_account_offline.py`、`verify_backup_store.py`、`verify_uploads.py` 的未来版本拒绝夹具改为 `CURRENT_SCHEMA_VERSION + 1`，当前实际是13。没有把schema12误作未来版本。
- 保留原来的schema4/5/6/7/9/10历史构造、公开旧密码夹具、插件ID、字节/时间额度、数组下标等无关数值。`verify_uploads.py:frozen_schema10` 完整保留，只有升级后的期待头改为12。
- 离线Console drift用例原来将从当前头复制的库标记成7，标签改用 `CURRENT_SCHEMA_VERSION`；历史5↔6及6→7输入保留。
- `verify_backup_store.py` 的 `sqlite_sequence` 逐行断言没有放宽：真实v5升级后仍只能新增主管理员 `users` 序列行。没有剧集元数据的该夹具不得凭新建空表新增序列数据。
- 没有找到既有verify脚本中需将核心表数量30改为33的当前头断言；后端快照表探针由后端实现者处理。

## 已执行检查

全部命令通过 `python -B scripts/project_env.py --` 执行：

1. 57个现有及并行新增verify脚本的 `ast.parse` 通过（本次执行时的文件数量）。
2. 17个相关Python模块真实导入通过，公共schema头可用，无循环导入失败。
3. 对比HEAD AST，确认 `verify_uav.py` 和 `verify_jmcomic.py` 内嵌 `FIXTURE_GO` 字符串逐字节保持一致；`verify_schema.py:create_legacy_database` 与 `verify_uploads.py:frozen_schema10` 函数AST保持一致。
4. `git diff --check -- scripts` 通过，仅出现仓库既有LF/CRLF转换提示。
5. 再次检索受影响脚本，已无当前头11断言、schema11当前文案或把12作为未来头的旧夹具。并行新增 `verify_video_series.py` 的真实冻结schema11输入未修改。

## 未执行与后续

- 按任务分工，本代理未执行真实集成回归，等待主代理最终schema12二进制后统一验收。
- 应运行原core/downloads、backup/backup_store、account offline、family、recycle、albums和uploads相关回归；实际行为验收不能以AST或导入通过代替。
- 本轮临时批量修改脚本已清除；未新增需保留或删除的单元测试类。
