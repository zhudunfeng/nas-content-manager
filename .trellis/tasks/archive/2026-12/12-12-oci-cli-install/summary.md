# 本机 OCI CLI 安装结果

## 实际交付

2026-12-12 已安装 OCI CLI 3.98.0 到 `D:/devtools/oci-cli`，使用已有 Python 3.12.9 创建独立环境。命令入口为 `D:/devtools/oci-cli/Scripts/oci.exe`，用户 PATH 已追加该 Scripts 目录，已有内容保留。当前已打开的终端可能仍持有旧 PATH，可直接使用绝对路径。

CLI wheel 从阿里云 PyPI 镜像下载，并在安装前与官方 PyPI SHA256 核对一致。最终使用已有 uv 安装校验后的本地 CLI wheel，依赖经用户开启的本地代理从官方 PyPI 下载。安装成功退出，项目依赖未改动。

## 验证证据

`verification.json` 保存本次实际检查结果及依赖版本清单：

- 官方 wheel SHA256 为 `d72396629af640d9c88ffae7ea967b9e5660b0a967c7a07dc39570295ee1fb7b`，实际一致。
- 用户 PATH 可解析到独立环境中的 OCI 可执行文件，验证命令工作目录设在项目外，无需激活虚拟环境。
- `oci --version` 返回 3.98.0；顶层帮助、`oci network nsg rules list --help` 均成功退出。
- `pip check` 返回 `No broken requirements found.`。
- NSG 帮助首次导入时出现上游模块正则表达式的 Python SyntaxWarning，命令正常退出；未修改供应商代码或添加全局警告抑制。
- 本次只安装工具及维护任务记录，未修改产品代码，产品构建和单元测试不适用于本次验收；未创建单元测试类。

原始证据和临时验证脚本在 `.runtime/tools/oci-cli/`，用户 PATH 修改前副本为其中的 `user-path-before.txt`。命令和依赖版本以本任务 `verification.json` 为准。

## 可复用决策、约束与来源

- 独立运维工具使用稳定工具运行时创建虚拟环境，避免向项目 Python 或随插件更新的内置运行时安装长期依赖。来源：`prd.md`、`research/install-source.md`。
- 系统代理开关关闭时，本地代理端口仍可处于监听状态；先验证实际代理连接，再向当前安装子进程显式传入 HTTP_PROXY/HTTPS_PROXY。此次没有持久写入代理、缓存或临时目录环境变量。来源：`research/install-source.md`。
- 所有下载缓存与临时命令经 `scripts/project_env.py` 放入仓库 `.runtime/`。用户 PATH 追加只用于提供常驻工具入口，不能代替项目环境包装器。来源：`scripts/project_env.py`、`prd.md`。
- 按 trellis-update-spec 审查：本次是一项本机工具安装，没有新增产品接口、部署配置或项目代码契约；现有缓存与私有连接规则已覆盖，因此不新增长期 spec，机器安装细节保存在本任务。

## 未完成事项与下一步

安装验收时 OCI 配置文件尚不存在。随后用户配置了 DEFAULT（ap-osaka-1）；2026-12-12 追加认证检查：口令可解锁私钥，公钥计算指纹与配置一致，用户/租户 OCID 及指纹格式检查通过，本机与 Oracle 响应时钟差约 0.44 秒。租户 get 与目标 NSG 规则 list 均被 Oracle 返回 401 NotAuthenticated，云端认证尚未通过。需核对 OCI 指定用户是否已注册对应公钥、API key 是否有效，以及配置中的用户和租户是否匹配。来源：`authentication-check.json`。口令仅向本次验证子进程提供，未写入配置或证据文件；本次没有更改云资源。

后续状态：用户完成 OCI 认证后，父任务的实例、VNIC、NSG及规则读写均实际成功，现已完成公网业务规则补齐，HTTP及TCP端口验证通过。来源为 `../12-12-oracle-auto-compose/oci-network-after.json` 和 `public-check.json`。上面的401证据保留为历史检查，不代表当前认证状态；UDP实际载荷边界见父任务总结。

子任务完成但保持未归档、未提交；父部署任务当前交付状态见父任务总结。
