# Research: 本机 Codex SSH 连接持久格式

- Query: 已安装 Codex 如何保存 SSH 连接，已有 SSH alias 能否作为合法记录，直接写库是否会热生效。
- Scope: internal，本机应用安装包只读核对；未读取账号凭据，未修改应用状态，未控制桌面界面。
- Date: 2026-12-07

## Findings

本机版本的安装根为 `C:/Program Files/WindowsApps/OpenAI.Codex_26.1120.6357.0_x64__2p2nqsd0c76g0/app`。下文文件路径均为该目录 `resources/app.asar` 内成员；行号指原始压缩 JavaScript 的行号，另列字符偏移方便复核。仅用 Python 按 ASAR 头部索引读取对应成员，没有执行包中代码。

### 持久存储

- `C:/Users/Administrator/.codex/.codex-global-state.sqlite`，表 `settings(scope TEXT, key TEXT, value TEXT, PRIMARY KEY(scope,key))`，本会话只读查询已确认 `scope='global'`、`key='codex-managed-remote-connections'` 当前值为 JSON 数组 `[]`。
- `/.vite/build/early-bootstrap.js:14`（字符约 91247）定义该键名。
- `/.vite/build/early-bootstrap-7-04ae72fad1d22c3a.js:1025`（字符约 880166）定义 `.codex-global-state.sqlite` 与旧 `.codex-global-state.json` 名称；同文件的 global-state 类读取 SQLite snapshot 建立内存 Map。

### SSH alias 是应用自身合法存储路径

建议已存在的 `instabox` alias 记录如下：

```json
{
  "hostId": "remote-ssh-discovered:instabox",
  "displayName": "Instabox",
  "source": "discovered",
  "alias": "instabox",
  "hostname": null,
  "sshPort": null,
  "identity": null
}
```

- `connectionAnalyticsId` 为可选字符串；`addConnectionAnalyticsIds()` 会在正常加载路径补齐。
- `/.vite/build/early-bootstrap.js:14`（字符约 95386），模块 `85172` 的 `Er(alias)` 明确生成 `remote-ssh-discovered:${encodeURIComponent(alias)}`；同模块 `Xh` 对有 alias 的条目返回 `[alias]` 作为 SSH 目标参数。
- `/.vite/build/early-bootstrap-916-47f4a741fd176386.js:908`（字符约 3409436），注册服务 `eMQ.add({sshAlias,autoConnect,waitForMetadata})` 读取同一 `CODEX_MANAGED_REMOTE_CONNECTIONS` 数组，新增 `source:'discovered'`、`alias:sshAlias`、`hostname:null` 的记录，然后调用 `saveCodexManagedRemoteSshConnections()`。因此 discovered 记录位于 managed 数组是应用原生模型，不是语义混用。
- 同文件 `:904`（字符约 3352834），`loadSavedRemoteConnections()` 原样保留 `displayName`；`loadRemoteConnections()`（字符约 3350950）调用 SSH alias 解析器 `JY` 后再次用保存值覆盖 `hostId`、`displayName`。自定义 `Instabox` 名称能够保留，主机、用户、端口与密钥仍从用户 SSH config 得到。

### 手动主机记录的另一合法格式

以下用户名、主机与端口仅用于说明字段格式，不代表实际目标。真实连接值仅见 Git 忽略的 `.trellis/local/instabox-connection.md`；实际操作使用已有 `instabox` 别名。

```json
{
  "hostId": "remote-ssh-codex-managed:<uuid>",
  "displayName": "Instabox",
  "source": "codex-managed",
  "alias": null,
  "hostname": "<ssh-user>@<ssh-host>",
  "sshPort": 22,
  "identity": null
}
```

- `/webview/assets/async/178725.fe899b0403.js` 模块 `RNqs.AV` 从编辑表单构造上述手动类型，并校验端口为 NET_PORT_0013–NET_PORT_0046。
- `/.vite/build/early-bootstrap.js:14` 模块 `85172.Xh` 构造 `-i identity`（存在时）、`-p sshPort`（存在时）及 `hostname` 参数；没有独立 user 字段，因此手动目标可以使用标准 SSH 的 `user@host` 形式。
- 使用现有 alias 时选上一节的 discovered 记录即可，避免两个条目指向同一服务器。

### 不应宣称直接 SQLite 修改已热生效

- `/.vite/build/early-bootstrap-7-04ae72fad1d22c3a.js:1025`，global-state 类 constructor（字符约 892092）从 snapshot 初始化 `state`；`getStored()`（约 897488）只读 `this.state.get(key)`。
- 同类 `set()` 更新内存 Map、标记 dirty，再触发进程内 change listeners；持久写入只提交 dirty keys。核对该类未发现监视外部 SQLite 更改并更新 Map 的机制。
- `/.vite/build/early-bootstrap-916-47f4a741fd176386.js:904`（约 3342028），正常保存 API 先 `appState.set(...)` 再 `refreshRemoteConnections()`；refresh 也读取上述内存 Map。
- 因此，离线式直接写入已核对的 SQLite 条目后，需重新启动应用使其重新构造 global-state snapshot。只在库里读回成功不能当作当前运行进程已识别、更不能当作远端 Codex agent 已连接。

## Related Specs

- `.trellis/workflow.md`：研究落盘，配置与验收必须有证据。
- `.trellis/spec/guides/index.md`：修改配置前先搜索、确认实际存储与引用位置。
- `.trellis/tasks/archive/2026-12/12-07-codex-instabox-ssh/prd.md`：限定本机 SSH 与 Codex 配置，不接管远端项目部署。

## Caveats / Not Found

- 以上为当前安装版本的实现证据，不是公开稳定 API 契约；后续应用升级可改变存储格式。
- 本研究未修改状态、未重启应用、未验证 app renderer 列表已刷新，也未安装或启动远端 Codex 组件。
- 不建议仅修改旧 `.codex-global-state.json`，当前实测连接条目位于 SQLite。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
