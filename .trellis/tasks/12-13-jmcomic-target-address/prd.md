# 分析 JMComic 内置目标网站地址

## Goal

查明当前项目 JMComic 适配器实际使用的目标网站地址、默认域名来源和运行时选择机制。

## Requirements

- 以本仓库固定桥接及锁定的 jmcomic 2.7.12 源码为依据。
- 区分 API 域名、HTML 访问域名、域名更新入口和图片域名。
- 给出可追溯的源码位置；不改动运行逻辑。

## Acceptance Criteria

- [x] 确认项目是否覆盖上游域名。
- [x] 列出锁定版本的内置地址及用途。
- [x] 说明默认地址不代表当前进程实际命中的节点，也不代表连通性验收。

## Out of Scope

- 修改来源配置、下载行为或部署。
- 请求漫画内容或验证站点可用性。

## Technical Notes

- `internal/collectionworker/jmcomic.go`
- `internal/collectionworker/jmcomic_bridge.py`
- `deploy/jmcomic-requirements.txt`
- `.trellis/spec/backend/jmcomic-contract.md`

## Research References

- `research/target-addresses.md`：锁定 wheel 的哈希、默认地址与调用机制证据。
