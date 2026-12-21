# JMComic 2.7.12 内置地址分析

分析日期：2026-12-13。

## 证据来源

- 项目版本和哈希：`deploy/jmcomic-requirements.txt:6`。
- 从官方 PyPI 的 `jmcomic/2.7.12` 元数据取得 `jmcomic-2.7.12-py3-none-any.whl`；下载后计算 SHA256 并与仓库锁定值严格比较，结果一致：`127af57c476b22dead1c706ff897ce64b46de71295f7a43680f7c294f1a77bae`。
- 已核验 wheel 与解压源码位于忽略目录 `.runtime/jmcomic-address-analysis/`；如本地缓存被清理，可从同版官方 wheel 按相同哈希复核。
- 以下上游源码路径以 `.runtime/jmcomic-address-analysis/jmcomic/` 为根。

## 项目如何选择目标

`internal/collectionworker/jmcomic_bridge.py:138` 的 `FixedApiClient` 继承 `JmApiClient`；`:160` 注册该实现，`:234` 固定 `client.impl=api`，但没有设置 `client.domain`。因此域名沿用上游逻辑，不是项目写死单一网页站点。

`jm_option.py:709` 的 `decide_client_domain` 给 API 客户端提供 `JmModuleConfig.DOMAIN_API_LIST`。`jm_config.py:280` 默认启用自动更新；`jm_client_impl.py:1356` 的 `after_init` 获取最新节点并替换默认列表。更新入口全部失败时保留原候选。`jm_client_impl.py:68` 按失败次数选择节点；列表本身由 `shuffled` 打乱，不能将源码第一行解释为稳定首选。

## 内置地址

默认协议为 HTTPS，定义在 `jm_config.py:153`。

| 用途 | 锁定版本内置值 | 源码 |
| --- | --- | --- |
| API 候选 | `www.cdnhjk.net`、`www.cdngwc.cc`、`www.cdngwc.net`、`www.cdngwc.club` | `jm_config.py:197` |
| 网页跳转入口 | `https://jm365.work/3YeBdF` | `jm_config.py:154` |
| 网页地址发布页 | `https://jmcomicgo.org` | `jm_config.py:155` |
| 图床候选 | `cdn-msp.jmapiproxy1.cc`、`cdn-msp.jmapiproxy2.cc`、`cdn-msp2.jmapiproxy2.cc`、`cdn-msp3.jmapiproxy2.cc`、`cdn-msp.jmapinodeudzn.net`、`cdn-msp3.jmapinodeudzn.net` | `jm_config.py:187` |

API 路径为 `/search`、`/album`、`/chapter`，定义在 `jm_client_impl.py:796`。HTML 客户端默认经跳转入口发现可用域名，见 `jm_option.py:717` 与 `jm_config.py:383`；当前项目配置使用 API 客户端。HTTP 请求头里出现的 `18comic.vip` 也不能作为当前项目实际目标的证据。

域名更新入口定义于 `jm_config.py:207`：

```text
https://rup4a04-c01.tos-ap-southeast-1.bytepluses.com/newsvr-2025.txt
https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt
https://rup4a04-c03.tos-cn-beijing.bytepluses.com.cn/newsvr-2025.txt
```

这些文件用于获取 API 节点，不是漫画浏览页。`jm_client_impl.py:990` 还会把 `/setting` 返回的 `img_host` 注册为优先图床。

## 验证边界

本次仅请求官方 PyPI 元数据和 wheel，核对静态代码。没有访问上述目标站点、请求漫画内容、获取在线更新列表，亦未观察任何正在运行的执行端流量。因此这里只能证明锁定版本的默认候选与选择机制，不能证明站点当前可用或某个任务实际使用了哪个节点。
