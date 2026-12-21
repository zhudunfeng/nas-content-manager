# 线上漫集取消日志与慢查询修复

## 实际交付

修复并上线两个产品文件：comic_series_api.go按原请求与全错误叶子精确区分正常取消，取消时停止且不写500/ERROR，保留真实错误/混合Join/deadline500及不存在404；comic_series_store.go在展开历史页面JSON前按任务完整路径筛候选，保留原逐页发布校验，同时同页至多96个漫集摘要批量读取，避免每张卡片全库聚合。

本轮镜像是auto@0495ec6加两个未提交修复的冻结源，456文件，源SHA2566029b98db39058ad1960f253d0338d381910200f6e437545cb41a8aaad68d081。OCI ARM64原机构建，实际NAS镜像/二进制绑定见build-progress、candidate-result和rollout-result。运行引用nas-content-manager:comic-cancel-6029b98d，image ID sha256:389c026aa0266cd9cc2fba0faef7ec7b8f5df7b86f0e23b31840d68ed32e2cf8，二进制d7c7e61e574abd9aaaa36e7d586f53e88aa4676b205254cf590c9e7db2d5aad7。

## 根因与可复用决策

- 线上16条相同错误、健康无重启/OOM。正常前端Abort进入原错误出口，被记为服务器故障；另外同一生产副本实际证明严重查询开销，不能仅以改日志交付。来源diagnosis.json与research/root-cause.md。
- 取消必须同时满足原request取消及全部error叶子为context.Canceled；errors.Join里混入真实错误仍保留ERROR，不能只用errors.Is全盘忽略。
- final_path预筛只是原直接子图片谓词的必要条件，同名兄弟前缀不属于任务；保留ready/selected/removed/manifest/root/library/size/mtime等全部规则。批量摘要复用select/scanner和实时授权，不引入跨请求缓存。
- 长期规则写入.trellis/spec/backend/comic-series-contract.md，独立语义审查和4851路径组合实验见review.md。

## 验证与性能

- local-verification.json：原四handler×预取消/真实单连接等待共8分支复现ERROR/响应写入；修复8分支写入0，错误分类8分支、正常200/真实DB故障500及9路径边界通过。OCI同源构建工具链也实际运行临时用例通过，临时源完成移除。
- candidate-result.json：实际候选二进制79项漫集回归通过，含授权、回收、发布失效、历史回填、迁移/维护等；上游为隔离协议和生成图片，不是真实站点采集。
- actual-baseline-query-probe.json与optimized-query-probe-v2.json：同只读生产副本/实际配置根/2CPU3GiB，旧版45016ms截止500仍未完成；优化三次5436/5401/5472ms返回200、total124且完整响应SHA一致。旧版真实完成耗时未知，不声称两版完整body相等。
- 原新发布谓词允许的172个漫画Item集合相等（未单独加入ACL/missing/回收过滤，不能称最终账号可读集合）；79项集成另覆盖实际授权/回收规则。首次人为根的total0/124探索记录保留，不用于性能对比。
- preflight/rebaseline：16组事实SQL、schema13、143终态操作、磁盘27GB、原14生产容器逐项保持通过。最终发布只有NAS重建，其他13容器及父RO/complete RW保持。

## 踩坑与保留失败

候选两次在第59项后DELETE得到409。第二轮不改变响应的分类wrapper证实既有扫描/回收忙碌锁；最终只加真实jobs-idle前置，原写操作单次、响应和断言均保持，79项通过。原失败JSON和服务器报告保留，不以成功复验覆盖。产品TryLock与文件安全门禁未修改。

首个测试夹具把User值而非*User放入context，在实际断言前panic，修正后才记录旧缺陷基线；副本backup初次忘记worker默认非root导致无法打开本轮0700目标，改为仅隔离工具容器user0后成功，无生产权限更改。诊断脚本一次缺future annotations在宿主Python3.8报错，补上后继续。没有为这些工具错误更改产品行为。

## 部署、备份与边界

按用户修复线上及优化慢查询授权，OCI原机只更新NAS。schema保持13，16组账号/会话/个人状态/进度/媒体/采集/上传/漫集关系摘要及143个worker操作保持。数据库一致备份SHA25690952f2b88ac7932d4c21ca1e8bcb63c00cd6061898416286769bd0c2a409e66。实际发布与服务结果见rollout-result.json、verification.json、final-observation.json，运维/同schema恢复见deploy/runbook.md。

真实连接仅通过ssh instabox和忽略本地记录；完整配置、数据库副本和日志保留服务器本轮私有目录。未登录生产账号、创建生产会话、真实采集、移动媒体或清理Docker卷，未演练故障回退。性能证据为数据库/handler副本，未测真实浏览器、并发吞吐或全媒体字节；5.4秒仍有后续有界Item批量化优化空间。本轮目标机UTC证据保持实际值，不据此改写客户端日期上下文。

任务完成不提交Git、不归档，保留并行当前任务指针和其他会话改动。用户可刷新重试漫画列表和漫集目录；后续如仍慢，应收集具体请求和真实并发负载，而非放宽发布/授权门禁。
