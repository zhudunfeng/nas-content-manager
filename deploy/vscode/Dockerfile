# 固定已部署且验证过的官方 ARM64 code-server 基础镜像。
FROM codercom/code-server:4.150.0@sha256:7d9dc40e24bc3629179e3faf6902b3878b2947897e1c0ffa57e4f9b4fe201ceb

# 仅构建阶段使用 root 安装系统开发依赖，运行时恢复固定普通用户。
USER root
# 构建阶段以 Bash 执行并让管道中的下载或校验失败立即中止。
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
# 安装语言工具链安装器及原生扩展编译所需依赖，不保留 apt 索引。
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       ca-certificates curl git zip unzip xz-utils python3 build-essential pkg-config \
       libssl-dev libffi-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev liblzma-dev \
    && rm -rf /var/lib/apt/lists/*

# 版本清单及安装器只来自严格允许列表中的已审阅构建文件。
COPY toolchains.env install-toolchains.sh environment.sh /opt/vscode-devtools/
# 下载并验证固定版本，随后把预装工具放在不会被 HOME 绑定遮蔽的位置。
RUN chmod 0755 /opt/vscode-devtools/install-toolchains.sh \
    && /opt/vscode-devtools/install-toolchains.sh
# 普通用户启动器独立复制，修复启动逻辑时复用耗时工具安装层缓存。
COPY bootstrap.py /usr/local/bin/vscode-entrypoint
# 镜像中的普通用户入口需要具备执行权限，不执行身份提权。
RUN chmod 0755 /usr/local/bin/vscode-entrypoint

# 运行时全部用户配置、工具版本和缓存保存在已绑定的 HOME。
ENV HOME=/home/coder
# 终端默认使用支持 SDKMAN! 与 nvm 函数的 Bash。
ENV SHELL=/bin/bash
# SDKMAN! 的可写安装与版本选择目录。
ENV SDKMAN_DIR=/home/coder/.sdkman
# nvm 的可写安装与默认 Node.js 版本目录。
ENV NVM_DIR=/home/coder/.nvm
# nvm 切换版本时同步稳定入口，使扩展进程也能发现 Node.js。
ENV NVM_SYMLINK_CURRENT=true
# uv 管理的 Python 安装保存在用户数据盘。
ENV UV_PYTHON_INSTALL_DIR=/home/coder/.local/share/uv/python
# uv 的稳定 Python 启动入口与用户工具入口保存在用户数据盘。
ENV UV_PYTHON_BIN_DIR=/home/coder/.local/bin
# Java 默认选择由 SDKMAN! 的 current 符号链接决定。
ENV JAVA_HOME=/home/coder/.sdkman/candidates/java/current
# Go 默认选择由 g 的 go 符号链接决定。
ENV GOROOT=/home/coder/.g/go
# Go 模块缓存、构建缓存和用户安装工具均保存在用户 HOME。
ENV GOPATH=/home/coder/go
# 默认非交互进程和编辑器扩展同样能找到所有预装语言与管理器。
ENV PATH=/home/coder/.local/bin:/home/coder/.nvm/current/bin:/home/coder/.sdkman/candidates/java/current/bin:/home/coder/.g/bin:/home/coder/.g/go/bin:/home/coder/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# 保留已有数据目录的数值用户身份；不授予 sudo 或额外权限。
USER 1000:1000
# 默认在独立持久工作区运行编辑器及用户命令。
WORKDIR /workspace
# 启动器先补齐工具种子并加载版本环境，再原样执行传入命令。
ENTRYPOINT ["/usr/local/bin/vscode-entrypoint"]
# 默认保留密码认证与现有监听范围；Compose 可以显式覆盖此命令。
CMD ["/usr/bin/code-server", "--bind-addr", "0.0.0.0:8080", "--auth", "password", "--disable-telemetry", "/workspace"]
