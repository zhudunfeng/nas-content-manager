#!/usr/bin/env bash
# 将输入的持久 HOME 配置为开发环境；输出环境变量和 sdk/nvm shell 函数。
# 本文件由 Bash source，保留调用者的 shell 选项，不启用 errexit 或 nounset。

# 同一 shell 只初始化一次，避免 .profile 与 .bashrc 同时加载导致重复 PATH。
if [[ ${VSCODE_DEVELOPMENT_ENV_LOADED:-} == 1 ]]; then
    return 0
fi
# SDKMAN! 可写目录与用户的 Java 默认选择。
export SDKMAN_DIR="${HOME}/.sdkman"
# nvm 可写目录与供扩展发现 Node.js 的稳定符号链接选项。
export NVM_DIR="${HOME}/.nvm"
export NVM_SYMLINK_CURRENT=true
# uv 管理的 Python 版本与稳定命令入口均位于持久化 HOME。
export UV_PYTHON_INSTALL_DIR="${HOME}/.local/share/uv/python"
export UV_PYTHON_BIN_DIR="${HOME}/.local/bin"
# g 的默认 Go 路径与模块、用户工具目录遵循官方目录约定。
export GOROOT="${HOME}/.g/go"
export GOPATH="${HOME}/go"
# Java 由 SDKMAN! 的 current 选择，用户可通过 sdk default/use 调整。
export JAVA_HOME="${SDKMAN_DIR}/candidates/java/current"
# 首先提供无需 shell 函数的默认命令路径，再让各管理器加载现有选择。
export PATH="${HOME}/.local/bin:${NVM_DIR}/current/bin:${JAVA_HOME}/bin:${HOME}/.g/bin:${GOROOT}/bin:${GOPATH}/bin:${PATH}"
if [[ -s "${SDKMAN_DIR}/bin/sdkman-init.sh" ]]; then
    # SDKMAN! 初始化时读取用户持久配置，不触发任何工具安装。
    source "${SDKMAN_DIR}/bin/sdkman-init.sh"
fi
if [[ -s "${NVM_DIR}/nvm.sh" ]]; then
    # 使用用户已有的 default alias，绝不强制覆盖用户切换过的版本。
    source "${NVM_DIR}/nvm.sh" --no-use
    nvm use --silent default >/dev/null
fi
# 标记只作用于当前 shell，子 Bash 仍需定义自己的 sdk/nvm 函数。
VSCODE_DEVELOPMENT_ENV_LOADED=1
