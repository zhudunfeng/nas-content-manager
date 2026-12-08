#!/usr/bin/env bash
# Instabox 镜像维护入口。默认只预览；仅 --apply 删除可清理的镜像。
set -euo pipefail

# 输出调用方式。无参数；返回 printf 的退出状态。
usage() {
    printf '%s\n' '用法：在 Instabox 部署目录运行 bash scripts/prune-instabox-images.sh [--apply]' \
        '不带参数：预览将保留和删除的镜像。' \
        '--apply：按当前盘点结果删除旧镜像，请避开构建、拉取和部署。'
}

# 输出中文错误并结束。参数 1：错误消息（字符串）；退出码 1。
fail() {
    printf '错误：%s\n' "$1" >&2
    exit 1
}

# 执行本机 Docker 命令。参数：Docker 子命令及选项（字符串列表）；返回 Docker 的退出状态。
local_docker() {
    command docker --host unix:///var/run/docker.sock "$@"
}

# 校验完整镜像 ID。参数 1：镜像 ID（字符串）；有效返回 0。
is_image_id() {
    [[ $1 =~ ^sha256:[a-f0-9]{64}$ ]]
}

# 盘点容器和当前 Compose 固定的镜像。无参数；更新两个保护映射，读取失败即退出。
refresh_protection() {
    local containers compose_images container ref id
    container_images=()
    compose_image_ids=()

    # 用容器的实际镜像 ID 保护所有容器，包括已停止的容器。
    containers=$(local_docker container ls --all --quiet --no-trunc) || fail '无法列出全部 Docker 容器。'
    while IFS= read -r container; do
        [[ -n $container ]] || continue
        [[ $container =~ ^[a-f0-9]{64}$ ]] || fail 'Docker 返回了无法识别的容器 ID。'
        id=$(local_docker container inspect --format '{{.Image}}' "$container") || fail "无法检查容器 $container。"
        is_image_id "$id" || fail "容器 $container 未返回完整镜像 ID。"
        container_images[$id]=1
    done <<< "$containers"

    # 固定 Instabox 配置文件组合，避免继承的 COMPOSE_FILE 漏掉当前部署的镜像。
    # 即使对应容器尚未创建，已声明的镜像也必须保留；配置不完整时整批停止。
    compose_images=$(local_docker compose --env-file .env \
        -f compose.yaml -f compose.engines.yaml -f compose.collection.yaml -f deploy/compose.instabox.yaml \
        --profile '*' config --images) || fail '无法读取当前 Compose 镜像，请从 Instabox 部署目录运行。'
    [[ -n $compose_images ]] || fail '当前 Compose 没有解析出镜像，请检查部署配置。'
    while IFS= read -r ref; do
        [[ -n $ref && $ref != -* && $ref != *[[:space:]]* ]] || fail 'Compose 返回了无法识别的镜像引用。'
        id=$(local_docker image inspect --format '{{.Id}}' "$ref") || fail "无法确定 Compose 镜像 $ref 的本地 ID。"
        is_image_id "$id" || fail "Compose 镜像 $ref 未返回完整镜像 ID。"
        compose_image_ids[$id]=1
    done <<< "$compose_images"
}

# 获取按时间顺序可比较的 UTC 创建时间。参数 1：镜像 ID（字符串）；输出精确到纳秒的时间（字符串）。
image_created_at() {
    local id=$1 created
    created=$(local_docker image inspect --format '{{.Created}}' "$id") || fail "无法读取镜像 $id 的创建时间。"
    [[ $created =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,9})?(Z|[+-][0-9]{2}:[0-9]{2})$ ]] ||
        fail "镜像 $id 的创建时间格式未知。"
    date --utc --date="$created" '+%04Y-%m-%dT%H:%M:%S.%NZ' || fail "无法解析镜像 $id 的创建时间。"
}

# 列出 Docker 认定的悬空镜像。无参数；输出完整 ID，每行一个。
list_dangling_images() {
    local_docker image ls --filter dangling=true --quiet --no-trunc || fail '无法列出悬空镜像。'
}

# 读取带标签和摘要的镜像清单。无参数；输出已去重的制表符分列文本。
list_named_inventory() {
    local_docker image ls --digests --no-trunc --format '{{.Repository}}\t{{.Tag}}\t{{.Digest}}\t{{.ID}}' |
        sort -u || fail '无法读取 Docker 本地镜像清单。'
}

# 记录 Docker 清单和每个仓库的优胜镜像。无参数；更新引用、悬空镜像和排名映射。
read_inventory() {
    local inventory row repo tag digest id ref pair previous sorted created dangling
    inventory=$(list_named_inventory) || fail '无法盘点带引用的镜像。'
    while IFS= read -r row; do
        [[ -n $row ]] || continue
        [[ $row =~ $inventory_row_pattern ]] || fail 'Docker 返回了无法识别的镜像清单行。'
        repo=${BASH_REMATCH[1]} tag=${BASH_REMATCH[2]} digest=${BASH_REMATCH[3]} id=${BASH_REMATCH[4]}
        is_image_id "$id" || fail 'Docker 返回了无法识别的镜像 ID。'
        if [[ $repo == '<none>' ]]; then
            [[ $tag == '<none>' && $digest == '<none>' ]] || fail "镜像 $id 的悬空状态无法确认。"
            continue
        fi
        [[ $repo != -* && $repo != *[[:space:]\|@]* ]] || fail 'Docker 返回了无法识别的镜像仓库。'
        [[ $digest == '<none>' ]] || is_image_id "$digest" || fail "仓库 $repo 返回了无法识别的镜像摘要。"
        pair="$repo|$id"

        # 有标签的清单行同时展示摘要；按标签删除，不把该摘要当成额外的删除目标。
        if [[ $tag != '<none>' ]]; then
            [[ $tag =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$ ]] || fail "仓库 $repo 返回了无法识别的镜像标签。"
            ref="$repo:$tag"
            tagged_images[$pair]=1
        else
            is_image_id "$digest" || fail "仓库 $repo 的无标签镜像没有摘要。"
            ref="$repo@$digest"
            digest_pairs[$ref]=$pair
        fi
        previous=${ref_image_ids[$ref]:-}
        [[ -z $previous || $previous == "$id" ]] || fail "同一引用 $ref 对应多个镜像，停止清理。"
        if [[ -z $previous ]]; then
            refs+=("$ref")
            ref_image_ids[$ref]=$id
        fi
        named_images[$id]=1

        # 创建时间只按不同 ID 读取一次；并列时用完整 ID 确定顺序。
        if [[ -z ${created_at[$id]:-} ]]; then
            created_at[$id]=$(image_created_at "$id") || fail "无法为镜像 $id 排序。"
        fi
        created=${created_at[$id]}
        previous=${newest_by_repo[$repo]:-}
        if [[ -z $previous ]] || [[ $created > ${created_at[$previous]} ]] ||
            [[ $created == "${created_at[$previous]}" && $id > $previous ]]; then
            newest_by_repo[$repo]=$id
        fi
    done <<< "$inventory"

    # 单独按 Docker 的 dangling 状态盘点悬空镜像，不使用 --all 列出中间构建镜像。
    dangling=$(list_dangling_images) || fail '无法盘点悬空镜像。'
    sorted=$(printf '%s\n' "$dangling" | sort -u) || fail '无法排序悬空镜像。'
    while IFS= read -r id; do
        [[ -n $id ]] || continue
        is_image_id "$id" || fail 'Docker 返回了无法识别的悬空镜像 ID。'
        dangling_images+=("$id")
    done <<< "$sorted"
}

# 给出镜像的保留原因。参数 1：镜像 ID（字符串）；输出原因或空字符串。
keep_reason() {
    local id=$1
    if [[ -n ${container_images[$id]:-} ]]; then
        printf '%s' '运行中或已停止的容器仍引用'
    elif [[ -n ${compose_image_ids[$id]:-} ]]; then
        printf '%s' '当前 Compose 配置引用'
    elif [[ -n ${latest_images[$id]:-} ]]; then
        printf '%s' '某个仓库的最新镜像或其别名'
    fi
}

# 展示完整计划。无参数；更新删除目标数组并打印保留和删除原因。
print_plan() {
    local id ref pair reason
    for id in "${newest_by_repo[@]}"; do
        latest_images[$id]=1
    done
    for ref in "${refs[@]}"; do
        id=${ref_image_ids[$ref]}
        reason=$(keep_reason "$id")
        if [[ -n $reason ]]; then
            printf '保留：%s（%s；%s）\n' "$ref" "$id" "$reason"
        else
            pair=${digest_pairs[$ref]:-}
            if [[ -n $pair && -n ${tagged_images[$pair]:-} ]]; then
                printf '随标签清理：%s（%s）\n' "$ref" "$id"
                continue
            fi
            printf '待删除：%s（%s；该仓库的旧版本）\n' "$ref" "$id"
            targets+=("$ref")
        fi
    done
    for id in "${dangling_images[@]}"; do
        # 同一 ID 已以仓库引用盘点时，不再按 ID 删除。
        [[ -z ${named_images[$id]:-} ]] || continue
        reason=$(keep_reason "$id")
        if [[ -n $reason ]]; then
            printf '保留：%s（%s）\n' "$id" "$reason"
        else
            printf '待删除：%s（悬空镜像）\n' "$id"
            targets+=("$id")
        fi
    done
}

# 核实同仓库摘要已随先前的删除消失。参数 1：摘要引用（字符串）；只有确认消失才返回 0。
digest_already_removed() {
    local target=$1 pair inventory row repo digest id
    pair=${digest_pairs[$target]:-}
    [[ -n $pair && -n ${removed_digest_pairs[$pair]:-} ]] || return 1
    inventory=$(list_named_inventory) || return 1
    while IFS= read -r row; do
        [[ -n $row ]] || continue
        [[ $row =~ $inventory_row_pattern ]] || return 1
        repo=${BASH_REMATCH[1]} digest=${BASH_REMATCH[3]} id=${BASH_REMATCH[4]}
        is_image_id "$id" || return 1
        [[ $repo@$digest != "$target" ]] || return 1
    done <<< "$inventory"
}

# 重新验证并删除一个目标。参数 1：引用或悬空镜像 ID（字符串）；失败停止并让 Docker 保留冲突对象。
remove_target() {
    local target=$1 expected actual metadata dangling reason pair
    refresh_protection

    if is_image_id "$target"; then
        expected=$target
        # Docker 的悬空列表与引用清单均要认可，避免按 ID 误删新增的标签或摘要。
        dangling=$(list_dangling_images) || fail '无法重新确认悬空镜像。'
        [[ $'\n'$dangling$'\n' == *$'\n'"$target"$'\n'* ]] || fail "镜像 $target 已不是悬空镜像，请重新预览。"
        metadata=$(local_docker image inspect --format '{{.Id}} {{len .RepoTags}} {{len .RepoDigests}}' "$target") ||
            fail "无法重新检查悬空镜像 $target。"
        [[ $metadata == "$target 0 0" ]] || fail "镜像 $target 已有引用，请重新预览。"
    else
        expected=${ref_image_ids[$target]}
        if ! actual=$(local_docker image inspect --format '{{.Id}}' "$target" 2>/dev/null); then
            # containerd 删除某个摘要时可能移除同仓库指向此 ID 的其他摘要。
            if digest_already_removed "$target"; then
                printf '已随同仓库摘要清理：%s\n' "$target"
                return 0
            fi
            fail "无法重新确认 $target，请重新预览。"
        fi
        [[ $actual == "$expected" ]] || fail "镜像引用 $target 已变化，请重新预览。"
    fi
    reason=$(keep_reason "$expected")
    [[ -z $reason ]] || fail "镜像 $target 已被保护（$reason），请重新预览。"

    printf '正在删除：%s\n' "$target"
    local_docker image rm --no-prune "$target" || fail "Docker 未能删除 $target，已停止后续清理。"
    pair=${digest_pairs[$target]:-}
    if [[ -n $pair ]]; then
        removed_digest_pairs[$pair]=1
    fi
}

# 选择运行模式并执行镜像清理。参数：用户命令行参数（字符串列表）；正常完成返回 0。
main() {
    local mode='preview' target
    case ${1:-} in
        '') [[ $# == 0 ]] || { usage >&2; return 2; } ;;
        --apply) [[ $# == 1 ]] || { usage >&2; return 2; }; mode='apply' ;;
        -h|--help) [[ $# == 1 ]] || { usage >&2; return 2; }; usage; return 0 ;;
        *) usage >&2; return 2 ;;
    esac

    # 复制到 Instabox 前也可用 --help；实际盘点要求 Bash 4.4+ 和 Docker Compose。
    (( BASH_VERSINFO[0] > 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] >= 4) )) || fail '此脚本需要 Bash 4.4 或更新版本。'
    command -v docker >/dev/null || fail '找不到 Docker 命令。'
    export LC_ALL=C
    unset DOCKER_CONTEXT DOCKER_HOST
    declare -A container_images=() compose_image_ids=() latest_images=() newest_by_repo=() created_at=()
    declare -A ref_image_ids=() tagged_images=() digest_pairs=() named_images=() removed_digest_pairs=()
    # Docker 格式化清单协议：四个非空字段，以单个制表符分隔。
    local inventory_row_pattern=$'^([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)$'
    local -a refs=() dangling_images=() targets=()

    refresh_protection
    read_inventory
    if [[ $mode == 'preview' ]]; then
        printf '%s\n' '预览模式：不会删除镜像。'
    else
        printf '%s\n' '执行模式：盘点结果如下。'
    fi
    print_plan
    printf '删除候选：%s 个目标。\n' "${#targets[@]}"
    if [[ $mode == 'apply' ]]; then
        for target in "${targets[@]}"; do
            remove_target "$target"
        done
        printf '清理完成：已处理 %s 个目标。\n' "${#targets[@]}"
    fi
}

main "$@"
