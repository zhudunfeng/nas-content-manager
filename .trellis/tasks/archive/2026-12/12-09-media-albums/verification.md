# 合集功能验证记录

日期：2026-12-09。环境：Windows AMD64、现有 Edge Chromium、真实本机隔离 Go/SQLite/FFmpeg 与生产 Vue 资源。用户实例和目标 NAS 未被操作。以下各项独立计数，不将失败轮或重复轮累计。

## 产物身份

- 主服务：`.runtime/bin/media-albums/nas.exe`，22,303,744 字节，SHA256 `f2271d29d3f41b98f51d2ec974b821b40c178702c29856ea0bfed581bd4b30dc`。最初接口运行使用同摘要副本 `.runtime/verify/media-albums-app.exe`。
- 最终前端集合 SHA256：`1f38d8dfa800b86b6b0961968874fe23365966a2e88a6937e8d4290f475b7e11`。独立审查对名称校验的修正已进入最后浏览器验收；早期核心基线使用修正前前端，不冒充最终 UI 验收。
- 当前源码/脚本、产物对应关系、Go 格式、Python AST、差异空白、临时测试清源及私密连接审计记录在 `.runtime/verify/media-albums-final-checks/result.json`。

## 真实验收

| 范围 | 通过断言 | 证据 |
| --- | ---: | --- |
| 合集接口及迁移 | 34 | `.runtime/verify/media-albums-20261209T090020034008Z-1199b6/result.json` |
| 最终生产前端与故障恢复 | 50 | `.runtime/verify/media-albums-browser-20261209T091655837839Z-fcb57c/result.json` |
| 核心五媒体、真实 FFmpeg 与5GiB sparse Range | 52 | `.runtime/verify/baseline-20261209T090431447002Z-4649fc/run-manifest.json`，core |
| 原账号与离线维护 | 169 | 同一基线清单，account（实际启用 offline） |
| 数据库快照 | 38 | `.runtime/verify/backup-20261209T090433752629Z-513553/result.json` |
| 备份存储、历史迁移与未来拒绝 | 18 | `.runtime/verify/backup-store-20261209T090433847694Z-89bcb3/result.json` |
| 家庭共享及多用户离线维护 | 329 | `.runtime/verify/family-20261209T090729702812Z-17ebe2/result.json` |
| 回收站 | 15 | `.runtime/verify/recycle-20261209T090729596923Z-f82b15/result.json` |

接口专项使用真实扫描入库的54张PNG、两本图片目录漫画、两段H264及小说类型反例。覆盖三类空合集和加入、幂等成员、多合集、改名修订冲突、48+6分页和搜索、双方角色猜编号隔离、库授权撤销/重授、回收/恢复、删除后原字节不变、真实服务重启、真正schema9升10、当前头HTTP快照与离线改密全部非账号行不变。历史迁移使用冻结DDL，未通过修改当前库的头版本伪装。

浏览器真实创建三类合集、加入/移出、详情直接创建、原阅读器/视频解码、图片前后切换、改名和删除。成员26项验证24+2页，候选12项翻页和搜索；375/768/1024/1440及明暗主题均无水平溢出、44px触达、弹窗在视口内；Escape取消删除后恢复触发按钮焦点。真实viewer从移动“更多”建立个人合集，与管理员隔离；共享Cookie变更后的旧页读取被正式身份绑定拒绝并清空页面。

故障注入单独标记：浏览器拦截仅模拟列表/候选503与迟到响应，重试读取真实服务。创建未知结果使用 `route.fetch()` 先让真实POST返回201，再中断浏览器响应；只读核对后服务仅存在原编号的一条记录，没有重放POST。改名冲突由另一路真实PATCH触发。正常流程及故障恢复均无未处理页面异常。自有服务及浏览器清理成功。

代表原图已视觉回读：最终运行的 `albums-375-dark.png`、`album-add-375-light.png`、`album-add-1440-light.png`、`album-unknown-write.png`（同业务最终前端49项补验轮的原图亦已回读）。截图仅含生成的隔离样本。移动卡片、浅/深主题、对话框、长候选内部滚动及错误核对入口正常。

## 代码检查与独立审查

- Go格式、全包vet/test、主服务构建通过；清除临时测试源后Go test只计包编译。
- Vue严格类型检查、Vite生产构建及差异空白检查通过。独立审查修复前后端控制字符校验差异，并直接执行11项共享名称边界检查。
- 后端4项临时行为专项通过：名称矩阵、schema9冲突回滚、两新表普通/隐藏字段结构拒绝、199→200真实路由并发容量边界。临时源已清除，保留可复用集成脚本。
- 独立结论见 [research/check-report.md](research/check-report.md)。Trellis上下文校验通过。

## 命令

所有命令均经 `python -B scripts/project_env.py --` 启动，缓存/临时目录限制在仓库 `.runtime/`。

```text
go build -o .runtime/verify/media-albums-app.exe ./cmd/nas
go vet ./...
go test ./...
node web/node_modules/vue-tsc/bin/vue-tsc.js --noEmit -p web/tsconfig.json
node web/node_modules/vite/bin/vite.js build web --config web/vite.config.ts
python -B scripts/verify_media_albums.py --binary .runtime/verify/media-albums-app.exe
python -B scripts/verify_media_albums_browser.py --binary .runtime/bin/media-albums/nas.exe --web-dir web/dist
python -B scripts/verify_baseline.py --suite local --artifacts .runtime/bin/media-albums --cases core,account --large-file --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --ffprobe D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffprobe.exe
python -B scripts/verify_backup.py --binary .runtime/bin/media-albums/nas.exe
python -B scripts/verify_backup_store.py --binary .runtime/bin/media-albums/nas.exe
python -B scripts/verify_family.py --binary .runtime/bin/media-albums/nas.exe
python -B scripts/verify_recycle.py --binary .runtime/bin/media-albums/nas.exe
python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-09-media-albums
```

## 失败轮与限制

- 浏览器第一轮 `.runtime/verify/media-albums-browser-20261209T090021519459Z-427f9e/` 在服务已完成加入但页面统计尚刷新时按Escape，被预期的busy门禁阻止。验证器改为等待“完成”可用，没有修改产品门禁。
- 第二轮 `.runtime/verify/media-albums-browser-20261209T090432736874Z-803c07/` 的 `wait_for_function` 误传表达式字符串，触发Playwright调用错误；改为正确函数后完整通过，不计作产品视频故障。
- 后续基础31项、补充49项均不与最终50项累计。Go构建首次误用不存在的命令目录，改用原入口 `./cmd/nas` 后构建成功。
- 无真实NAS/Linux运行、Docker部署、挂载ACL或容量性能验收。5GiB sparse只证明HTTP偏移，不证明真实解码/吞吐。合集仅个人、固定类型、自然标题分页，无共享/混合/自动规则/手工排序；图片前后切换限定当前成员页。
- 未自动提交、部署或归档。任务保留review，后续目标验证使用 `ssh instabox` 和本地私密连接记录，不把连接值写入版本文件。
