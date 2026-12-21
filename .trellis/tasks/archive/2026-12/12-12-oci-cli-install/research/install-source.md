# OCI CLI 安装来源与选择

- Oracle 手动安装说明推荐在 Python 虚拟环境中通过 `pip install oci-cli` 安装；本次固定版本以保留复现依据。
- Oracle GitHub 最新版本核查结果为 3.98.0（2026-12-08 发布）；本次使用 PyPI 发布 wheel，避免执行远程安装脚本。
- PyPI 3.98.0 元数据明确列出 Python 3.12。选用已存在的稳定工具运行时 3.12.9，保留项目 Python 3.14 环境。
- wheel：`oci_cli-3.98.0-py3-none-any.whl`。
- 官方 SHA256：`d72396629af640d9c88ffae7ea967b9e5660b0a967c7a07dc39570295ee1fb7b`。
- 原始官方元数据：`.runtime/tools/oci-cli/release.json`；下载 wheel：`.runtime/tools/oci-cli/wheels/`。
- 直接 PyPI 下载因网络缓慢中止；CLI wheel 最终通过阿里云 PyPI 镜像下载，已在安装前与上述官方 PyPI SHA256 核对一致。安装器改用已有 uv，将这个经过校验的本地 wheel 及 PyPI 依赖安装到同一独立环境。
- 用户开启代理后，检测到本地系统代理端点在监听，但系统 ProxyEnable 为关闭。验证代理可访问 PyPI 后，仅向本次安装子进程传入 HTTP_PROXY/HTTPS_PROXY；依赖从官方 PyPI 下载，安装进程成功退出。
- 用户 PATH 只追加独立环境的 Scripts 目录以提供日常命令入口；不持久写入缓存或临时目录环境变量。项目内后续运维仍使用 `scripts/project_env.py`。
- 安装验收与身份认证分开；当前没有 OCI 配置文件，未验证云 API 权限，也未修改 Oracle 安全规则。

## 官方参考

- `https://docs.oracle.com/en-us/iaas/Content/API/SDKDocs/climanualinst.htm`
- `https://pypi.org/pypi/oci-cli/3.98.0/json`
- `https://github.com/oracle/oci-cli/releases/tag/v3.98.0`
