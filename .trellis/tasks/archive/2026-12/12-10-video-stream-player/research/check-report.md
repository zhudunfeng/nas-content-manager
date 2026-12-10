# 独立质量检查

日期：2026-12-10。检查角色：独立 `trellis-check`；实现与浏览器验收分别由其他执行者负责。

## 范围与依据

读取本任务 `prd.md`、`check.jsonl`、`research/player-design.md`，以及前端 application/video-playback contract、后端 runtime contract、API 和实际代码差异。核对 `VideoPlayer.vue`、`ReaderDialog.vue`、扫描/MIME、探测白名单、依赖锁定、能力说明和可复用浏览器验收脚本。按安装的 `mpegts.js@1.8.2` 源码核对媒体信息事件、HTTP 错误 `info.code`、缓冲和解封装选项。

## Findings (fixed)

1. `web/src/components/VideoPlayer.vue`：失败连接调用 `unload()` 后仍可能收到已排队的 `MEDIA_INFO`，此前该回调仅检查代次和实例，仍可能重新启用 `restorable` 并转发 `loadedmetadata`，使父阅读器的保存门禁再次打开。已同时为 `MEDIA_INFO` 和 `ERROR` 增加 `failure` 检查，失败后的旧连接不再更新恢复能力或触发后续账号失效行为。
2. `web/src/components/VideoPlayer.vue`：PiP/全屏进入请求具有异步完成边界；同步关闭/重试清理发生在进入成功之前时，原清理检查可能错过稍后进入的旧展示，旧拒绝也可能污染新连接提示。已捕获请求代次与原节点，迟到成功后退出拥有的旧展示，迟到失败忽略；同一根节点上的全屏额外使用请求序号，避免旧请求退出后续用户请求。每个新增字段/关键方法保持中文说明与显式类型。
3. `.trellis/spec/frontend/video-playback-contract.md`：补充失败适配器晚到回调与 PiP/全屏 Promise 生命周期约束。
4. `.trellis/spec/backend/runtime-contract.md`：补充 FLV 格式准入的扫描/MIME/两个探测命令白名单联动约束，要求共享 `videoProbeFormats`，避免本轮真实验收发现的“能入库但 enrichment 失败”再次发生。

## Findings (not fixed)

下述补充检查已处理主线真实浏览器发现的上游销毁竞态。浏览器及核心接口最终验收由主线执行并写入任务 `verification.md`，本报告不替代其结果。物理移动设备、Safari、目标 NAS、真实长片吞吐/内存峰值和所有编码组合仍属于尚未执行的环境验证；不据静态检查或小型媒体样本宣称已覆盖。

## 核查结论

- MP4 保持原鉴权直接源与 `metadata` 预载，不将全片读入 Blob；原始 Range 服务未改动。
- FLV/TS/M2TS 只在需要适配时动态导入固定依赖；MSE 绑定打开账号并保留原 Cookie 鉴权，旧代次被拒绝。
- 父阅读器仍是唯一进度队列所有者，重连前关闭门禁；顺播 TS/无索引 FLV 不覆盖已有进度。每次连接独立新节点，事件检查节点身份；释放会取消一次性等待计时器、销毁适配器并清源。
- 扫描接纳大小写 FLV，稳定 MIME 为 `video/x-flv`；探测和封面格式白名单统一加入 `flv`，未新增接口/数据库版本/任意外部代理。
- UI 使用主题变量、44px 自定义控制及原 DialogShell；HLS、服务端实时转码与静态 TS 随机 seek 未被承诺。
- 临时单元测试文件未生成；保留可复用真实应用浏览器验收脚本。

## Verification

所有构建/测试命令均通过 `python -B scripts/project_env.py --` 执行，缓存及临时材料位于仓库 `.runtime/`。

- TypeCheck：**pass**。独立执行 `node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run typecheck`；修复后 `run build` 再次执行严格类型检查。
- Production build：**pass**，225 modules；前述阶段播放器资产 `web/dist/assets/ReaderDialog-B20MWmy4.js`，按需库资产 `mpegts-DQ7ai8E3.js`。补充修复后的最终资产见下节。
- Go vet：**pass**，`go vet ./...`。
- Go test：**pass**，`go test ./...`；全部包报告 `[no test files]`，仅证明包可正常检查，不作为业务行为测试证据。
- Go build：**pass**，`go build -o .runtime/bin/video-player-check/nas.exe ./cmd/nas`。
- Formatting：**pass**，`.tools/go/bin/gofmt.exe -l internal/app/cache.go internal/app/jobs.go` 无输出。首次裸 `gofmt` 未在 wrapper PATH 找到，随后按 `go env GOROOT` 定位已有工具完成检查，未安装或修改用户环境。
- Whitespace：**pass**，`git diff --check`；仅存在既有 Git CRLF 转换提示。
- Browser / integration：由主线最终执行；此前失败根因及修复应保留真实阶段，不在此预先标为通过。

没有提交或远端操作；本报告不包含真实私有连接值。

## 补充检查：上游未缓冲 seek 销毁竞态

主线真实浏览器 `.runtime/verify/video-player-browser-final4-20261210/browser-errors.json` 记录了 `SeekingHandler._pollAndApplyUnbufferedSeek` 在关闭后的未处理 `TypeError`。安装包 `mpegts.js/src/player/seeking-handler.ts` 的 `destroy()` 会将 `_media_element` 置 null，但未清除 `_seek_request_record_clocktime`，已排队的50ms poll 进入后继续读取 `currentTime`。公共适配器 seek 可以绕开应用代码的部分路径，却不能解决原生控件未缓冲 seek 后快速关闭。

- 新增 `web/build/mpegts-lifecycle.ts`，只在构建/开发预构建读取固定上游正式入口时，将 `SeekingHandler.destroy()` 的首句改为清除 `_seek_request_record_clocktime`，复用上游 poll 已有空值门禁。没有修改 node_modules、吞掉全局异常或运行时私有字段补丁。
- `web/vite.config.ts` 同时接入生产 `enforce:pre` transform 与开发 `optimizeDeps.esbuildOptions.plugins.onLoad`，共用同一函数并保留 CommonJS 转换。固定版本1.8.2、原始文件 SHA256 `bda31748736a69cb610c2edf4623e633f1f4f47b5bda83668c8d287e51b0c3a8`、唯一替换片段三重检查；入口未命中的生产构建也拒绝发布。
- 严格类型检查与生产构建再次 **pass**（225 modules），新播放器资产 `ReaderDialog-fgF5RUrL.js`，库资产 `mpegts-Ch31hpGy.js`。最终生产 chunk 中可观察到销毁门禁。
- 实际执行 Vite `resolveConfig` + `optimizeDeps(config,true,true)` 强制开发预构建，已生成 `.runtime/verify/video-player-dev-prebundle-check/deps/mpegts__js.js` 并断言其销毁方法含相同门禁。Vite 提示手动调用 optimizeDeps 已弃用；这是一次验证调用，不在产品脚本中增加此调用。
- 受控补丁验证 **pass**：有效源被修复、改动原始摘要被拒绝、生产 transform 缺失被拒绝；结果 `.runtime/verify/video-player-patch-check/result.json`。首轮临时配置使用 Windows file URL pathname 导致工具解析失败，改为正确绝对文件路径后通过，未改产品实现；临时配置已删除。
- 已将行为与升级限制写入 `.trellis/spec/frontend/video-playback-contract.md`。原生未缓冲 seek 后立即关闭的真实浏览器回归由主线运行并保留最终证据。

主线最终回报：`.runtime/verify/video-player-browser-final5-20261210/` 通过40项且页面未处理异常为0，包含真实 MP4/FLV/TS/无索引 FLV 解码与进度边界、按需库读取、受控空缓冲 native seeking 后立即关闭并等待200ms，以及受控 PiP/全屏迟到 API 完成清理。`.runtime/verify/video-player-core-final2-20261210/` 核心回归通过52项。以上最终记录由主线执行，本检查报告准确引用其来源；具体断言与构建身份以相应 result/manifest 和任务 `verification.md` 为准。
