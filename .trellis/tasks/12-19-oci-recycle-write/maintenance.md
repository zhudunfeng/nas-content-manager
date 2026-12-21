# 完成子树权限维护与精确回退

## 已应用状态

通过 `ssh instabox` 管理 `/opt/nas-content-manager`。最终机器覆盖 `deploy/compose.host.yaml` 保留实际 host complete 子路径，模式为 `${COLLECTION_ACCESS_MODE:-ro}`；私有 `.env` 中 `COLLECTION_ACCESS_MODE=rw`。父 `/collection` 和其他原只读挂载保持只读。

重建NAS后应检查最终 Compose、实际 Mounts 和实际运行账号的父目录权限。配置备份均在服务器私有 `.runtime/deploy/recycle-write-20261219/`，不要导出其中的 `.env`、完整 inspect、数据库或业务路径清单。

## 有条件的精确回退

当前修复已通过验收，不执行回退。只有明确需要恢复原RO配置时，在原本地工作区使用已经独立审查的忽略脚本：

```powershell
# 仅切换本轮脚本操作模式，文件使用ASCII避免BOM影响解析。
python -B scripts/project_env.py -- python -B -c "from pathlib import Path; Path('.runtime/deploy/oci-recycle-20261219/operation.txt').write_text('rollback', encoding='ascii')"

# 服务器先比对当前配置与原文/本轮候选，再恢复两文件并仅重建同镜像NAS。
python -B scripts/project_env.py -- python -B .runtime/deploy/oci-recycle-20261219/invoke.py apply.py --asset probe.py --asset operation.txt --save rollback.json --timeout 300
```

`apply.py` 的 rollback 分支只接受线上 `.env` 和 `deploy/compose.host.yaml` 仍等于本轮原文或候选；如存在后续编辑则拒绝覆盖。恢复后核对完整有效配置和容器边界；必须检查 JSON 中 `passed=true`、`originalPermissionsRestored=true`、`onlyNasRecreated=true`。不能仅依赖命令退出码。回退会重新禁止采集媒体回收写入。

若脚本或证据缺失，先只读核对服务器原文/候选与当前文件，不手工整份覆盖后续配置。数据库备份仅用于灾难诊断，不在权限回退中恢复。禁止删除卷、Docker prune、递归改权限、递归清理媒体或重建其他服务。未做故障回退演练。

## 验证限制

权限探针只使用自有唯一隐藏目录及 `.bin` 载荷，避免被扫描器当成媒体；同卷文件/平铺目录移动和还原均完成后逐成员精确清理。它证明操作系统能力，真实用户的认证回收操作仍由用户重试。再次排查先分类 EROFS 与 EACCES，再检查最具体挂载和账号权限；不要扩大整个 `/collection` 为RW。
