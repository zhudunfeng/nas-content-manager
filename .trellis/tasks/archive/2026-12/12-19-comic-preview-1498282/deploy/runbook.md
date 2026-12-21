# OCI 原机构建与双服务修复发布

以下为已准备的可审脚本及执行顺序。脚本准备和静态检查不代表已构建或上线；实际结果以本任务对应JSON为准。全部远程操作经 `ssh instabox`，真实连接值仅在被忽略的本地连接记录中，不进入这些材料。

## 范围与冻结

本轮仅更新主应用和采集worker，分别生成 `nas-content-manager:comic-preview-1498282-<sourceSha前8位>`、`nas-collection-worker:comic-preview-1498282-<sourceSha前8位>`。其余12个原容器不重建。保留现有 `/collection/complete` RW和父 `/collection` RO、端口、网络、环境、Caddy、私有.env和原来源/任务/媒体。

`.runtime/deploy/comic-preview-1498282/approved-files.txt` 由主代理在所有产品/验证更改稳定后填写。只允许本轮批准的受跟踪文件，每行一个、无重复；本轮名单预计为7个运行文件、3个验证脚本和2份文档，最终以实际审查为准。`freeze.py` 动态读取最新HEAD，先归档并逐文件核对Git原始字节，仅用批准文件的工作树字节覆盖。发现其他产品脏改动即拒绝。Trellis记录、私有连接、运行目录与密钥不在归档范围。

```powershell
python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/freeze.py
```

产出本地 `source-manifest.json`、`source.b64`、`release-source.tar.gz`，任务目录保留脱敏manifest。manifest同时记录HEAD、全部构建文件SHA256、批准补丁的Git基线SHA256和最终字节摘要，不能将包含工作树修复的镜像描述成纯HEAD镜像。已冻结目录不允许重复覆盖。

## 独立暂存和构建

```powershell
python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/invoke.py stage-release.py --asset ops.py --asset source-manifest.json --asset source.b64 --asset build-release.py --save staging.json --timeout 180

python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/invoke.py progress-release.py --save build-progress.json --timeout 45
```

`stage-release.py` 校验成员、路径与SHA，在服务器 `.runtime/deploy/comic-preview-1498282/release/source` 独立解包，保留原配置/容器/批准源码摘要与真实预览输入的私有快照，只启动后台构建。不会写生产配置或源码。

后台构建依次完成前端类型/Vite与主应用构建、同一容器缓存中的Go vet/test、两个运行镜像。所有构建在OCI原生ARM64执行；不拉起生产新容器、不触碰现有卷。每阶段及终态写 `build-result.json`，要求 `complete=true && passed=true`，且两个镜像的标签、源摘要、实际image ID和二进制SHA一致；PID存在不是成功证据。

## 隔离候选

```powershell
python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/invoke.py candidate-release.py --asset ops.py --save candidate-result.json --timeout 1500
```

候选从实际两个镜像提取并散列二进制，验证镜像只从已构建Go工具链和新worker组装，不安装额外依赖。无网络、无生产卷运行真实固定依赖的 `verify_jmcomic_bridge.py`，以及真实新NAS/worker的 `verify_jmcomic.py --case catalogue-count`、`--case core`，各一次。API协议夹具与真实桥接依赖证据分别标明。

之后仅用全新状态根和随机令牌运行新worker，接入原网络并沿用原受控代理，以已保存来源配置只读查询1498282。预期当前目录182页、来源标注185页、1章、空文件列表；不调用operations，不下载真实图片，不创建生产账号/会话。若上游已变化而不再符合此复现样本，应只读复核新目录，不能伪造固定结果。独立容器退出并删除后才可进入生产切换。

## 双服务切换

```powershell
python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/invoke.py rollout-release.py --asset ops.py --save rollout-result.json --timeout 600
```

切换前再次比较完整配置、原容器、源码原摘要、私有.env/Caddy/HTTPS字节。用同一Compose文件顺序和项目根独立渲染机器覆盖候选，仅允许两个image字段变化。任何活动、acquired/publishing或未知操作状态都阻止重启。

先停NAS，复核worker仍空闲且操作字节未变，再停worker；核对正常退出，复制已停止的DB与WAL侧车到专用副本，通过现代SQLite生成一致备份，另备份应用状态、worker私有状态/设置/秘密和部署配置。源媒体和其他产品卷不复制或清理。

备份成功后逐笔CAS替换批准源码及机器覆盖两个镜像引用，再一起启动两个新服务。不会出现老NAS配新worker的正常服务窗口。主应用需健康，worker需在45秒有界等待内实际返回认证能力，原可用工具和实例ID保持。其余容器身份、挂载、环境、端口、网络和回收权限保持。

`passed=true`仅说明发布检查通过；还要检查 `businessStateStable`、`requiresReadOnlyReview`。用户可能在恢复服务后合法写入，业务快照差异或读取异常只要求只读复核，不触发旧DB恢复或撤销已成功部署。配置/容器/就绪失败才进入受保护的配置、源码、镜像恢复流程。JSON失败可能仍有进程退出码0，不能只看shell退出码。

## 最终只读验收

```powershell
Copy-Item -LiteralPath .runtime/deploy/nas-alias-20261214/verify.py -Destination .runtime/deploy/comic-preview-1498282/alias-verify.py

python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/invoke.py verify-release.py --asset ops.py --asset alias-verify.py --save verification.json --timeout 600
```

验收绑定实际容器镜像和二进制、批准源码摘要及最终配置，再只读检查1498282真实目录响应；对三个NAS入口检查正常CA/SNI的源站/公网健康、Cloudflare、候选前端资源字节、匿名采集/回收/上传401和原Origin矩阵。MoviePilot、n8n及原注册保护继续检查。比较DB不可变事实、worker操作/设置、上传设置，差异由主代理只读核实。该脚本完全没有回滚行为。

## 精确恢复

正常通过后不执行恢复。如明确需要撤销本轮修复，可在确认无活动操作、无后续源码/配置编辑后执行已审脚本：

```powershell
python -B scripts/project_env.py -- python -B .runtime/deploy/comic-preview-1498282/invoke.py rollback-release.py --asset ops.py --save rollback-result.json --timeout 600
```

脚本只接受每个文件当前等于原文或本轮候选，先暂停NAS再确认worker空闲并停止，恢复原机器覆盖/批准源码和两个旧镜像，再核对服务。保留此前回收权限修复，**不会**恢复历史DB、删除用户媒体、删除卷、prune或递归改权限。保护条件阻止恢复时记录失败并尝试恢复当前有效配置的可用性，留给主代理调查；不能强行覆盖后续编辑。要求明确查看返回 `passed`、恢复事实和错误列表。未执行故障回退演练。

本轮脚本采用Python3.8兼容语法，运维方法均有中文注释和类型。静态检查与独立审查结果由主代理追加实际证据；不把文件准备状态当成线上验证结论。
