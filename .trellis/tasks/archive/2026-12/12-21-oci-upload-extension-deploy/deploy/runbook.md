# 本轮受限部署步骤

## 材料与执行边界

- 源码冻结、运行脚本本地目录：`.runtime/deploy/upload-extension-93ed94b/`。
- 服务器私有根：`/opt/nas-content-manager/.runtime/deploy/upload-extension-93ed94b/`。
- 传输复用`.runtime/ops/nas_latest_run.py`，连接仅使用`ssh instabox`及忽略的本地连接记录。
- 每一步检查真实报告成功后才继续；不要重跑已生效的stage/candidate/rollout或覆盖失败报告。本轮脚本不自动清理镜像、缓存或历史快照。
- 运维脚本是复用已审阅逻辑的本轮独立适配；具体执行状态以父代理保存的本轮JSON证据为准。本记录本身不代表已执行生产操作。

## 阶段

1. **freeze.py（本地）**：确认auto HEAD为`93ed94b`，产品无未冻结修改，逐成员核对Git原始blob，生成472等实际数量的白名单源清单和base64归档。只调用Git和写本轮忽略材料，无本地产品构建。
2. **stage.py（远端）**：传入`ops.py`、`build.py`、`source-manifest.json`、`source.b64`。全新私有目录，先存储UUID/直接挂载检查，核对历史私有外键基线的schema13、4项完整集合和固定摘要，再只读导入本轮。核对全部容器、有效Compose、worker/helper源码闭包与工具层，保留原配置；启动后台OCI构建，不停止生产。
3. **progress.py（远端只读）**：定期读取真实`build-result.json`与有界日志。要求`complete=true && passed=true`以及三个阶段exit0，不以PID或标签存在代替成功。
   在候选前另执行**persist-operation-sources.py**：明确传入`freeze.py`、`ops.py`、`stage.py`、`build.py`、`progress.py`、`candidate.py`、`rollout.py`、`verify.py`、`compatibility-program.txt`和持久记录脚本自身，保存至必须全新的`operation-sources/`子目录。资产由文本传输，保存字节和摘要均按`ASSETS[name].encode('utf-8')`计算；不覆写发布根现有`ops.py`/`build.py`、配置、源或旧证据，外部仅返回文件名和SHA256。`adapt.py`是本地生成辅助，不发送远端。目录已存在时拒绝重跑，失败的部分目录保留诊断。
4. **candidate.py（远端隔离）**：传入`ops.py`和`compatibility-program.txt`。绑定已完成构建/镜像/源清单，提取精确主服务和保留worker二进制。无网络容器执行当前生命周期73项；设置验证器若仍旧schema12，保留原失败，只对隔离挂载副本精确改为13并执行78项，不修改冻结源码。报告含原失败与适配摘要。然后只读连接生产库生成一致副本，逐一比较既有选择业务事实，启动候选副本到health200并正常退出，前后schema/FK完整集合和所有选择事实不变。只挂副本和空隔离媒体，永不挂生产媒体或执行端令牌。
5. **rollout.py（远端变更）**：传入`ops.py`。仅NAS镜像允许变化，校验所有非目标容器、完整有效Compose及源成员；worker必须空闲，设置无应用中动作。当前生产事实必须与candidateAfter完全相同。停止NAS并确认正常退出，复制停机DB/WAL/SHM后由现代SQLite生成一致快照，受限备份配置和状态，不遍历媒体。原子发布差异源文件及仅换NAS镜像的overlay，再仅重建NAS。每次源写前后记录attempted/published，失败按本轮哈希受限恢复源码/配置/镜像，绝不恢复旧数据库，恢复各阶段独立执行。
6. **verify.py（远端只读）**：传入`ops.py`。核对实际镜像ARM64标签、主二进制、完整静态资产成员及摘要、worker实际二进制/实例/能力、业务事实及配置。非目标容器必须保持ID/镜像/启动时间/环境/挂载/完整HostConfig；仅对Dns/DnsSearch/DnsOptions空数组/null默认语义做既有规范化。
7. **独立公网和存储验收**：复用已有只读`nas_latest_public.py`及`nas_latest_storage.py`，报告写本轮任务，避免覆盖旧部署材料。检查三域正常证书HTTPS、源站和边缘健康、匿名401、完整资产、别名Origin边界、code-server/n8n，以及七处有效Compose直接绑定/UUID/ext4/rw/数字账号访问。

## 恢复与诊断

运行前完整旧镜像引用必须仍解析到旧image ID；原始源码/overlay和一致快照只在本轮私有目录。候选不健康或发布失败时，脚本尝试停止候选、确认实际停机、检查当前schema，再在已证明同schema13兼容条件下恢复本轮明确拥有的源和镜像。不会将旧数据库覆盖回生产。任何新的schema、外键异常、源/config冲突、活动任务或非目标变动都会阻断，需要先只读诊断，不能删状态或放宽检查使其通过。

现存四项外键违规并未修复；允许条件严格固定为`52f39ea29bff8a3d4d68ab9284414ec3fd3e6a65e463c4d8729fa906104e18e6`对应完整行集合。正常默认数据库检查仍拒绝非零。

## 输出解释

- `candidate-result.json.passed`仅在真实行为、数据库副本和非目标保持都成功后为true；设置原版schema12失败必须如实保留，不能称原版通过。
- `rollout-result.json.passed`表明镜像切换与基础检查完成；`businessComparisons`全true及独立`verification.json.passed=true`才构成业务保持验收。
- `sourceFilesAttempted/Published/Restored`记录实际作用，失败报告的空默认值不能用来断言从未发布。
- HEIC场景为小型头部准入夹具，不是可解码HEIC或浏览器预览保证。本轮上线不自动重试历史任务。
