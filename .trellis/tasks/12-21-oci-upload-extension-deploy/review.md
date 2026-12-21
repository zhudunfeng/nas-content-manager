# 独立部署审查

## Findings (fixed)

当前未发现需要修复的运维脚本问题。未修改正在由其他代理负责的发布脚本或产品源码。

## Findings (not fixed)

无剩余阻断。构建、候选、正式发布与最终公网/存储/运行进程证据已逐字段独立复核。

## 已核实实现边界

- `freeze.py`通过Git原始blob逐成员核对精确源码，限制`auto/93ed94b`及白名单，使用全新任务目录，不包含运行数据和秘密配置。
- `stage.py`验证UUID/真实直接挂载、worker/helper源码闭包、运行时依赖层和原有镜像身份，仅从既有私有记录导入并核实schema13/4项完整FK集合及固定摘要；不改业务库。
- `build.py`先完成原Dockerfile前后端构建，再执行Go vet/编译检查；ARM64、revision/source标签及实际提取的主二进制均绑定到构建报告。运行层只清除新镜像中的旧静态目录后复制精确新资产，保留旧镜像。
- `candidate.py`无网络运行当前冻结上传生命周期73项与设置78项，严格核对实际二进制和验收器摘要。原设置验证器若仍schema12，保留失败，只在隔离挂载副本精确适配为13，不改冻结源。
- 数据库只读一致副本保留原有4项FK完整集合，启动真实候选前后要求全部已选择业务事实相同；默认检查仍拒绝非零，例外不泛化到迁移。
- `rollout.py`仅停止和重建NAS，全部有效Compose仅允许NAS镜像变化；停机正常退出后复制DB/WAL/SHM再生成一致快照。源成员写入前后记录attempted/published，失败独立尝试停止、版本诊断、逐成员恢复、配置恢复和可用性恢复，不覆盖历史数据库。
- 容器完整HostConfig、按目标键化挂载、环境映射、端口和网络保持。仅将`Dns/DnsSearch/DnsOptions`的null按空数组语义规范化；非目标还须保留ID/镜像/启动时间。
- `rollout.passed`需要与`businessComparisons`及独立`verification.passed`一起解释，不能单独证明业务保持。

## Verification

- Lint/语法：本轮10份Python/兼容程序材料通过Python3.8 AST解析；`git diff --check`通过。
- TypeCheck：`build-progress-2.json`真实终态`complete=true && passed=true`，前后端类型检查/构建、Go vet/编译检查及运行镜像阶段全部exit0；部署脚本无独立静态类型检查配置。
- Tests：`candidate.json`真实151条通过，包含设置隔离schema13验收78条与原版生命周期73条；原设置schema12失败exit1/3条记录仍在，未称原版通过。生命周期的当前验收器摘要匹配冻结源，全部报告绑定同一新ARM64二进制。候选真实生产一致副本启动health200、正常退出，schema13及全部选择事实前后相同；既有4项FK完整集合保持，不是FK零违规。
- 新构建绑定：镜像`sha256:48538a61db87e836428efd34db6132e10c815aa74ae897afd8ae531a2f282e16`、二进制`163dc0f01d99f66658b65a9013a5f4296fbf7f714ef88b4b1beea74c71748c9e`、源码`0736c2e812ddc667134aca1ca9cff57fda342cbea833a4d2efbe27d7cef267f8`。
- 父代理新增`upload_extension_process.py`只读核对精确NAS容器内实际运行进程的`/proc/exe`摘要与mount namespace；固定Docker/proc查询无写入或登录，Python3.8 AST通过。
- 未执行任何远端变更、产品修改、生产登录、真实附件上传、任务重试、提交或归档。

## 最终证据闭环

- `rollout.json`：phase complete、passed，4个预期源成员实际attempted/published，未执行恢复；一致数据库快照完成、没有自动恢复历史数据库。停机前后所有选择业务事实及数量相同，worker操作、设置和保护文件比较全true。
- `verification.json`：passed、businessStateStable=true，只有NAS容器重建，14个非目标容器保留ID/镜像/启动时间及完整环境、挂载和启动边界；完整44个候选静态文件成员和摘要一致；worker实际二进制、实例和JMComic/UAV/web能力保持。
- `running-process.json`：实际新容器的运行`/proc/exe`摘要为`163dc0f01d99f66658b65a9013a5f4296fbf7f714ef88b4b1beea74c71748c9e`，与构建、候选及镜像内主程序一致。
- 当前数据库schema13、integrity=ok，仍有原有4条FK违规，固定完整集合摘要保持，未修复这些异常；不声称外键零违规。账号、会话、媒体、进度、上传和job等所选事实保留。
- `public-final.json`：三NAS域名正常证书的源站/公网health均200、匿名设置401；每域44个资产绑定候选。源HTML逐字一致；公网首页只移除观测到的精确Cloudflare beacon一处再逐字相等，其他应用资产保持原字节。两个别名foreign Origin403、精确Origin200；code-server和n8n200。
- `storage-final.json`：UUID、ext4/rw、账号权限、六目录及七项effective Compose显式绑定再次通过；未进行实例重启。
- `operation-sources.json`：10份本轮运维材料的服务器独立快照摘要与本地材料按传输器`read_text`换行语义转换后的UTF-8字节逐一吻合，Python3.8 AST检查通过。最初按本地原始CRLF字节比较出现差异，已明确核实为上述文本传输换行变化，未修改或重传脚本。此快照在上线后保存，仅证明留存的最终材料，不声称在候选前已留存独立快照。
- 本审查仅使用已经完成的真实报告和本地静态检查，没有重复远端测试或触发任何业务操作。HEIC只验证小型头部准入夹具，不承诺HEIC转码或浏览器显示；历史失败任务未自动重试。
