# JMComic 搜索多选验证记录

2026-12-09，Windows 本机。所有构建、测试与浏览器启动均继承项目环境，缓存及隔离数据保存在 `.runtime/`。主服务、worker、任务持久化、图片发布、扫描入库和阅读接口实际运行；上游使用固定协议工具，未访问真实漫画站点。

## 最终检查

| 检查 | 实际结果 | 来源 |
| --- | --- | --- |
| Vue 严格类型与 Vite 生产构建 | 退出0，212模块；build包含`vue-tsc --noEmit` | `research/check-report.md` |
| 真实 Vue setup 受控状态回归 | 25项通过，无临时测试源 | `.runtime/jmcomic-search-batch-review-state.json` |
| 最终浏览器完整集成 | 71项通过，未处理页面异常0，清理失败false，退出0 | `.runtime/verify/jmcomic-search-batch-final-recheck/result.json` |
| 脚本AST、空白及Trellis上下文 | 通过；implement/check各6条 | 本次工具执行、`implement.jsonl`、`check.jsonl` |
| 最终产物一致性 | 当前`web/dist`及验证脚本与result身份逐项一致 | 下述SHA256 |

项目未配置独立lint命令，不声称执行ESLint。没有Go业务变更，复用前序已验证主服务和worker；本任务未重新运行Go全包测试。

```powershell
python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build
python -B scripts/project_env.py -- python -B scripts/verify_jmcomic_search_batch.py --binary .runtime/bin/uav-title-final/nas.exe --worker-binary .runtime/bin/uav-title-final/nas-collection-worker.exe --root .runtime/verify/jmcomic-search-batch-final-recheck
python -B scripts/project_env.py -- python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-09-jmcomic-batch-download
```

## 覆盖与证据分类

- 正式搜索端点：键盘空格勾选、跨页保留、同条件刷新、摘要取消另页条目、清空/全选、关键词/排序/时间/来源清理、慢响应隔离、关闭重开清理。空选不能预览。
- 明确标注的受控搜索响应：12条长标题验证最多10本、整页超额禁用而不截断、取消释放名额；375/768/1024/1440宽度、明暗主题、44px标签、无横向溢出、原生模态焦点和Escape恢复。修改视口后等待两次requestAnimationFrame再测量。已人工回读最终375浅色、1440深色原图，控件、换行和留白可用；图片位于结果根的`search-batch-<width>-<theme>.png`。
- 受控搜索列表指向正式服务预览：正常、预览失败及全本超预算混合，只有有效条目可确认；勾选/预览不创建任务。单本失败不阻止其他漫画。
- 正式来源PATCH及既有页面刷新：延迟正式服务预览成功，另以受控503模拟迟到错误；同ID修订后旧成功/错误不恢复界面，旧批次不继续请求第二本，不创建任务。来源停用、冻结请求与未发送行的状态边界另由25项真实Vue setup探针覆盖；该探针不是独立浏览器或上游验收。
- 正式跨页选择1001、1003后一次确认，真实服务实际接受两个独立UUID；仅中断第二个浏览器响应。恢复真实请求并模拟客户端预览过期后，完整body/UUID相等，最终任务总量仍为2，每本实际下载仅1次。
- 两本经真实worker发布和扫描入库，各4页；所有章节条目标题与正式预览接受后的任务标题相同，鉴权接口实际返回JPEG。通过原任务入口进入现有阅读器并翻至第二页，再次选择已有漫画定位原任务，无额外下载。截图`search-batch-accepted.png`、`search-batch-reader.png`。
- 原单本选章、超预算目录、真实获取进度和手工编号批次回归通过。原高级回归中的受控未知/过期响应仅作为UI证据，未冒充真实网站下载。

## 产物身份

- 主服务`.runtime/bin/uav-title-final/nas.exe`：`124945af257a694259d886e8e46af38a9c8543b2071bafd9e95f87df2e1e704e`。
- worker`.runtime/bin/uav-title-final/nas-collection-worker.exe`：`71e648af88e186af3759ffc23bbfcce5cc9250fde6dabe165bea41764459784c`。
- 前端完整集合：`fa21afde4de002c0d3f634f588c3394d9d060711131cdef08b0744c107f686cd`。
- `CollectionCenter-BOaKmTd3.js`：`8a19e989f83d160408717d69767d86850afae56d0a103445ddd9498d94313164`。
- `CollectionCenter-B6P7KZ0b.css`：`dd703aa1e452534e48aa6a710833611f5442d91c3c4f756a723b46844a75644e`。
- `index-CjID1m3Q.js`：`86b33e8baa9112bc05cb095660d593ff73e02a7bc217e5069dbe831be6b6d83e`。
- 集成脚本`scripts/verify_jmcomic_search_batch.py`：`566bbc4510fd3315807e26bfe7b4d5a6d9a182d747bcd3ff7956a0fce5449b9c`。

服务通过`NAS_WEB_DIR`使用本次前端逐字节副本，未误用旧二进制内嵌网页。result保存逐文件摘要和本次脚本副本。

## 中间失败与边界

- `.runtime/verify/jmcomic-search-batch-initial/result.json`：15项前置后，375浅色布局联合断言失败，初轮未记录失败子项，不据此推断产品缺陷。同业务构建完整复验`jmcomic-search-batch-layout`通过65项；最终脚本按既有规范补齐两帧绘制等待及失败几何诊断，严格溢出限制保留。
- `.runtime/verify/jmcomic-search-batch-final/result.json`：30项前置后，新来源竞争测试假定预览在100ms内完成，等待不足而失败；调整为等待正式预览响应就绪（最多30秒），未改业务代码。最终完整71项单独记账，不与旧65项或失败轮累计。
- 受控组件探针经stdin执行，未生成单元测试源/测试类；保留可重跑的集成脚本。自有浏览器、主服务和worker均已关闭。
- 没有执行真实Python上游桥接、真实站点搜索/下载、Docker、真实NAS部署或容量验收。任务保持review，未自动提交、部署或归档。

## 来源

- [需求](prd.md)、[代码复核](research/check-report.md)、[实现记录](research/implementation.md)。
- `scripts/verify_jmcomic_search_batch.py`，复用`verify_jmcomic.py`、`verify_jmcomic_browser.py`和`verify_jmcomic_advanced_browser.py`。
- `.trellis/spec/frontend/app-contract.md`、`docs/jmcomic.md`、`docs/api.md`。
