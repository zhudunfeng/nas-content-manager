# 安装本机 OCI CLI 运维工具

## 目标与授权

用户要求安装 OCI CLI，供后续 Oracle 网络和实例运维使用。本子任务只安装和验证本机工具；父任务的部署及公网验收状态独立保留。

## 实施方案

- 使用独立 Python 虚拟环境及 PyPI 发布包，固定本次已核实版本 3.98.0；通过已有 uv 安装经过官方摘要校验的本地 CLI wheel 及其 PyPI 依赖。
- 使用已有 `D:/devtools/python_uv/cpython-3.12.9-windows-x86_64-none/python.exe`；工具独立安装到 `D:/devtools/oci-cli`，不改变项目依赖。
- 下载、缓存、临时命令统一经 `scripts/project_env.py` 限定在仓库 `.runtime/`；下载 wheel 后核对 OCI CLI 的官方 SHA256。
- 保留已有用户 PATH 内容，追加工具 Scripts 入口，验证后续终端可直接解析 `oci`。
- 不创建长期 API 密钥，不启动浏览器或更改云资源。认证未配置作为后续运维前提单独报告。

## 验收标准

- [x] 独立安装目录存在，OCI CLI wheel 的 SHA256 与官方 PyPI 记录一致。
- [x] `oci --version` 返回 3.98.0。
- [x] 顶层及网络安全规则子命令帮助正常退出。
- [x] 独立环境 `pip check` 通过。
- [x] 持久命令入口已配置且可解析，项目外调用无需激活虚拟环境。
- [x] 验证结果及认证边界已记录；父任务继续保留公网验收待办。

## 来源

- Oracle 手动安装文档：`https://docs.oracle.com/en-us/iaas/Content/API/SDKDocs/climanualinst.htm`
- Oracle 发布包：`https://pypi.org/project/oci-cli/3.98.0/`
- 父任务：`../12-12-oracle-auto-compose/summary.md`
