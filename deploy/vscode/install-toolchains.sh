#!/usr/bin/env bash
# 输入：镜像内已审阅的固定版本清单；输出：/opt/vscode-devtools/seed及可审计构建清单。
# 仅在尚未绑定用户数据的镜像构建阶段以root执行，禁止作为线上修复脚本运行。
set -eo pipefail

# 构建工具及版本清单的固定目录。
TOOLS_ROOT=/opt/vscode-devtools
# 所有管理器按最终运行HOME安装，避免移动后残留其他绝对路径。
export HOME=/home/coder
# 只允许在预期的ARM64原生基础镜像中安装发行二进制。
test "$(id -u)" = 0
test "$(dpkg --print-architecture)" = arm64
# 清单由严格构建允许列表提供，不从外部环境注入未审阅的版本或URL。
set -a
source "${TOOLS_ROOT}/toolchains.env"
set +a
# 下载临时目录仅属于当前镜像构建，不位于任何线上数据目录。
DOWNLOADS=$(mktemp -d /tmp/vscode-toolchains.XXXXXXXX)
trap 'rm -rf "${DOWNLOADS}"' EXIT

# 参数url/sha256/目标文件均为字符串；成功返回0，下载或校验失败立即中止构建。
download_checked() {
    local url="$1" expected="$2" destination="$3"
    curl --fail --location --silent --show-error --retry 3 --retry-all-errors \
        --connect-timeout 30 --max-time 600 "${url}" --output "${destination}"
    printf '%s  %s\n' "${expected}" "${destination}" | sha256sum --check --status
}

printf '开始安装经过固定版本与完整性校验的开发工具。\n'
# 直接验证并展开官方固定发行包，避免滚动引导脚本改变已审阅版本或用户RC。
download_checked "https://api.sdkman.io/2/broker/download/sdkman/install/${SDKMAN_VERSION}/linuxarm64" \
    "${SDKMAN_SHA256}" "${DOWNLOADS}/sdkman.zip"
download_checked "https://api.sdkman.io/2/broker/download/native/install/${SDKMAN_NATIVE_VERSION}/linuxarm64" \
    "${SDKMAN_NATIVE_SHA256}" "${DOWNLOADS}/sdkman-native.zip"
# 本阶段HOME尚未包含用户数据，禁止覆盖已有SDKMAN!安装。
test ! -e "${HOME}/.sdkman"
export SDKMAN_DIR="${HOME}/.sdkman"
unzip -q "${DOWNLOADS}/sdkman.zip" -d "${DOWNLOADS}/sdkman"
unzip -q "${DOWNLOADS}/sdkman-native.zip" -d "${DOWNLOADS}/sdkman-native"
mv "${DOWNLOADS}/sdkman/sdkman-${SDKMAN_VERSION}" "${SDKMAN_DIR}"
mv "${DOWNLOADS}/sdkman-native/sdkman-cli-native-${SDKMAN_NATIVE_VERSION}-aarch64-unknown-linux-gnu/libexec" "${SDKMAN_DIR}/libexec"
mkdir -p "${SDKMAN_DIR}"/{archives,candidates,etc,ext,tmp,var}
printf '%s' linuxarm64 >"${SDKMAN_DIR}/var/platform"
printf '%s' "${SDKMAN_VERSION}" >"${SDKMAN_DIR}/var/version"
printf '%s' "${SDKMAN_NATIVE_VERSION}" >"${SDKMAN_DIR}/var/version_native"
# 候选名称仅为非执行性缓存，后续sdk命令仍可查询官方完整工具列表。
curl --fail --location --silent --show-error --retry 3 --connect-timeout 30 --max-time 60 \
    https://api.sdkman.io/2/candidates/all --output "${SDKMAN_DIR}/var/candidates"
# 每个SDKMAN!参数均明确解释，避免首次在线终端自动更新或跳过证书/校验。
cat >"${SDKMAN_DIR}/etc/config" <<'EOF'
# 批处理安装时自动接受默认确认。
sdkman_auto_answer=true
# 禁止CLI自动更新，后续升级由镜像变更审阅。
sdkman_selfupdate_feature=false
# 工具下载必须执行上游提供的校验。
sdkman_checksum_enable=true
# 保留正常终端颜色输出。
sdkman_colour_enable=true
# 下载连接建立最多等待30秒。
sdkman_curl_connect_timeout=30
# 大型JDK下载最多等待600秒。
sdkman_curl_max_time=600
# 仅使用稳定CLI通道。
sdkman_beta_channel=false
# HTTPS下载必须验证证书。
sdkman_insecure_ssl=false
# 使用固定版本的原生辅助程序。
sdkman_native_enable=true
# 默认命令不发起网络健康探测，离线启动仍可使用预装版本。
sdkman_healthcheck_enable=false
# 不根据打开的仓库自动切换语言版本。
sdkman_auto_env=false
EOF
source "${SDKMAN_DIR}/bin/sdkman-init.sh"
sdk version | tee "${DOWNLOADS}/sdkman-version.txt"
grep -Fq "${SDKMAN_VERSION}" "${DOWNLOADS}/sdkman-version.txt"
grep -Fq "${SDKMAN_NATIVE_VERSION}" "${DOWNLOADS}/sdkman-version.txt"
# 将SDKMAN!对应的固定Temurin构建直接校验后安装到标准候选目录。
download_checked 'https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13%2B9/OpenJDK21U-jdk_aarch64_linux_hotspot_21.0.13_9.tar.gz' \
    "${JAVA_SHA256}" "${DOWNLOADS}/java.tar.gz"
mkdir -p "${SDKMAN_DIR}/candidates/java/${JAVA_VERSION}"
tar -xzf "${DOWNLOADS}/java.tar.gz" --strip-components=1 -C "${SDKMAN_DIR}/candidates/java/${JAVA_VERSION}"
sdk default java "${JAVA_VERSION}"

# 直接安装固定标签的nvm归档，不执行会修改用户RC的上游安装脚本。
download_checked "https://github.com/nvm-sh/nvm/archive/refs/tags/v${NVM_VERSION}.tar.gz" \
    "${NVM_SHA256}" "${DOWNLOADS}/nvm.tar.gz"
export NVM_DIR="${HOME}/.nvm"
export NVM_SYMLINK_CURRENT=true
mkdir -p "${NVM_DIR}/versions/node/v${NODE_VERSION}"
tar -xzf "${DOWNLOADS}/nvm.tar.gz" --strip-components=1 -C "${NVM_DIR}"
# Node.js归档用官方SHA256校验后放入nvm标准版本目录，构建不依赖滚动索引。
download_checked "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-arm64.tar.xz" \
    "${NODE_SHA256}" "${DOWNLOADS}/node.tar.xz"
tar -xJf "${DOWNLOADS}/node.tar.xz" --strip-components=1 -C "${NVM_DIR}/versions/node/v${NODE_VERSION}"
source "${NVM_DIR}/nvm.sh" --no-use
nvm alias default "v${NODE_VERSION}"
nvm use --silent default

# uv/uvx作为镜像内不可变命令，Python版本和后续用户工具仍保存在持久HOME。
download_checked "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/uv-aarch64-unknown-linux-gnu.tar.gz" \
    "${UV_SHA256}" "${DOWNLOADS}/uv.tar.gz"
tar -xzf "${DOWNLOADS}/uv.tar.gz" -C "${DOWNLOADS}"
install -m 0755 "${DOWNLOADS}/uv-aarch64-unknown-linux-gnu/uv" /usr/local/bin/uv
install -m 0755 "${DOWNLOADS}/uv-aarch64-unknown-linux-gnu/uvx" /usr/local/bin/uvx
# 受管理Python的版本文件与稳定入口均使用最终HOME绝对路径。
export UV_PYTHON_INSTALL_DIR="${HOME}/.local/share/uv/python"
export UV_PYTHON_BIN_DIR="${HOME}/.local/bin"
uv python install --default "${PYTHON_VERSION}"

# 使用g标准目录手工预置已校验的Go归档，避免构建依赖动态版本列表。
download_checked "https://github.com/voidint/g/releases/download/v${G_VERSION}/g${G_VERSION}.linux-arm64.tar.gz" \
    "${G_SHA256}" "${DOWNLOADS}/g.tar.gz"
mkdir -p "${DOWNLOADS}/g" "${HOME}/.g/bin" "${HOME}/.g/versions/${GO_VERSION}"
tar -xzf "${DOWNLOADS}/g.tar.gz" -C "${DOWNLOADS}/g"
install -m 0755 "${DOWNLOADS}/g/g" "${HOME}/.g/bin/g"
download_checked "https://go.dev/dl/go${GO_VERSION}.linux-arm64.tar.gz" \
    "${GO_SHA256}" "${DOWNLOADS}/go.tar.gz"
tar -xzf "${DOWNLOADS}/go.tar.gz" --strip-components=1 -C "${HOME}/.g/versions/${GO_VERSION}"
ln -s "${HOME}/.g/versions/${GO_VERSION}" "${HOME}/.g/go"
# 保留g官方手工安装约定中的env文件，便于用户按官方文档单独加载。
cat >"${HOME}/.g/env" <<'EOF'
# g维护当前Go版本的稳定符号链接。
export GOROOT="${HOME}/.g/go"
# Go模块及用户安装命令保存在持久HOME。
export GOPATH="${HOME}/go"
# 提供g、当前Go编译器以及用户Go工具命令。
export PATH="${HOME}/.g/bin:${GOROOT}/bin:${GOPATH}/bin:${PATH}"
EOF

# 加载同一运行环境后验证发行身份，禁止仅凭下载成功声明工具可用。
source "${TOOLS_ROOT}/environment.sh"
test "$(nvm --version)" = "${NVM_VERSION}"
test "$(node --version)" = "v${NODE_VERSION}"
test "$(python3 --version)" = "Python ${PYTHON_VERSION}"
test "$(go version)" = "go version go${GO_VERSION} linux/arm64"
uv --version | grep -Fq "uv ${UV_VERSION}"
g --version | grep -Fq "${G_VERSION}"
java -version

# 构建报告只包含发行版本和公开二进制摘要，不写入任何访问凭据。
python3 - <<'PY'
"""保存固定版本与安装后二进制摘要，供发布验收比对。"""
import hashlib
import json
import os
import shutil
from pathlib import Path

versions: dict[str, str] = {name: os.environ[name] for name in (
    'SDKMAN_VERSION', 'SDKMAN_NATIVE_VERSION', 'JAVA_VERSION', 'NVM_VERSION',
    'NODE_VERSION', 'UV_VERSION', 'PYTHON_VERSION', 'G_VERSION', 'GO_VERSION')}
digests: dict[str, str] = {}
for command in ('java', 'javac', 'node', 'python3', 'uv', 'uvx', 'g', 'go'):
    executable: str | None = shutil.which(command)
    if executable is None:
        raise RuntimeError('构建后缺少预期命令：' + command)
    digests[command] = hashlib.sha256(Path(executable).read_bytes()).hexdigest()
Path('/opt/vscode-devtools/build-manifest.json').write_text(
    json.dumps({'versions': versions, 'binarySha256': digests,
                'sdkmanCandidateCacheSha256': hashlib.sha256(
                    Path('/home/coder/.sdkman/var/candidates').read_bytes()).hexdigest()},
               ensure_ascii=False, indent=2) + '\n',
    encoding='utf-8')
PY

# 清理构建缓存后移走完整管理器；运行时再补入同一HOME路径，绝对链接保持有效。
rm -rf "${SDKMAN_DIR}/archives" "${SDKMAN_DIR}/tmp" "${NVM_DIR}/.cache"
mkdir -p "${SDKMAN_DIR}/archives" "${SDKMAN_DIR}/tmp" \
    "${TOOLS_ROOT}/seed/.local/share/uv" "${TOOLS_ROOT}/seed/.local/bin"
mv "${HOME}/.sdkman" "${HOME}/.nvm" "${HOME}/.g" "${TOOLS_ROOT}/seed/"
mv "${UV_PYTHON_INSTALL_DIR}" "${TOOLS_ROOT}/seed/.local/share/uv/python"
for binary in python python3 "python${PYTHON_VERSION%.*}"; do
    mv "${UV_PYTHON_BIN_DIR}/${binary}" "${TOOLS_ROOT}/seed/.local/bin/${binary}"
done
# 普通用户只需读取种子，不能修改镜像中的预装内容。
chmod -R a+rX "${TOOLS_ROOT}"
printf '固定开发工具已预装到镜像种子，等待普通用户首次启动初始化。\n'
