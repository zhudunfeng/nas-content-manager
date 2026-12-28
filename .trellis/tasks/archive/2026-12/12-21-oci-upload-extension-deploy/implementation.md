# 独立运维脚本适配

## 交付

在忽略的`.runtime/deploy/upload-extension-93ed94b/`交付`freeze.py`、`ops.py`、`stage.py`、`build.py`、`progress.py`、`candidate.py`、`compatibility-program.txt`、`rollout.py`、`verify.py`，另有仅本地适配工具`adapt.py`。全部写本轮全新路径，保留旧部署脚本和结果；实现代理未执行源码冻结、远端构建或上线。

后补`persist-operation-sources.py`仅在已存在本轮发布根下独占创建`operation-sources/`，保存明确传入的十份运行材料（含自身，不含本地adapt工具）与摘要清单。字节和摘要均绑定传输文本的UTF-8重编码，不覆写发布根已有ops/build或任何旧证据。脚本尚由父代理复核后执行。

复用已完成部署的NAS-only、完整容器边界比较、空DNS语义、同schema13受限恢复、源码attempted/published/restored记录。stage只读导入并验证旧私有四项外键完整集合；candidate使用当前冻结上传验收器，严格绑定新镜像和二进制，73项生命周期与78项设置检查，然后用真实生产一致副本比较全部已有选择业务事实并启动退出。原设置验证器schema12失败独立保留，适配仅发生在隔离挂载副本。

## 检查

- 所有本地命令经`python -B scripts/project_env.py --`运行。
- 11个本轮Python/兼容程序材料（含本地adapt与后补持久记录脚本）通过`ast.parse(..., feature_version=(3,8))`。
- 原始`nas-latest-8606076`只作为明确的历史FK来源保留，其余运行OUT均为本轮独立目录；新冻结提交限定`93ed94b`。
- 无新增产品单元测试类；未修改产品源码、依赖、Compose模板、存储路径或其他代理材料。
- 最终运行脚本摘要清单在`deploy/scripts.json`，具体参数、执行与恢复步骤见`deploy/runbook.md`。

## 运行验收边界

本记录仅证明脚本适配和本地静态检查。实际OCI身份、存储、构建、候选、切换和公网结论由父代理依次执行并保存本轮结果，不能沿用历史144项行为或前次二进制摘要作为新版本验收。
