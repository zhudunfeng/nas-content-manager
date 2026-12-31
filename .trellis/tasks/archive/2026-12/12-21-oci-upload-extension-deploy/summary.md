# OCI图片上传格式校验移除上线结果

## 实际交付

在OCI ADUN003原机构建并通过原Docker Compose上线`auto`提交`93ed94bf5dfc1bdf3a7d111eefd4b0a8e4667724`。472个冻结成员逐一核对Git原始blob，源码摘要`0736c2e812ddc667134aca1ca9cff57fda342cbea833a4d2efbe27d7cef267f8`。

- 镜像：`nas-content-manager:latest-0736c2e812dd`。
- ARM64镜像ID：`sha256:48538a61db87e836428efd34db6132e10c815aa74ae897afd8ae531a2f282e16`。
- 候选、部署文件及实际运行`/proc/.../exe` SHA256：`163dc0f01d99f66658b65a9013a5f4296fbf7f714ef88b4b1beea74c71748c9e`。
- 本地图片、漫画散图与CBZ页上传不再比对正文格式和文件后缀；保留允许后缀、32MiB、读取错误、分片摘要/长度、CBZ CRC/长度以及原有权限与发布边界。原字节和文件名不变，没有HEIC转码或预览新增。
- 仅重建NAS，另外14容器ID、镜像、启动时间、环境、挂载、网络/端口和完整启动边界保持；worker修复镜像及实际二进制保持。
- `/mnt/data/nas_data/{collection,data,uploads}`直接绑定、数据盘UUID、ext4/rw及账号权限通过。未迁移存储、重启Docker/实例或清理镜像/缓存。

三个NAS域名`NET_HOST_0052`、`NET_HOST_0068`、`NET_HOST_0069`源站/公网HTTPS健康通过；各域44个静态文件、匿名设置401和别名Origin边界通过。code-server与n8n公开健康正常。

## 验证证据

- `oci-identity.json`、`inventory.json`、`storage-preflight.json`：OCI与IMDS身份、原15容器、170个终态执行端操作、数据盘和七处effective Compose绑定。
- `source-manifest.json`、`staging.json`：472个精确Git成员；生产实际语义差异只有`docs/api.md`、`docs/uploads.md`、`internal/app/upload_validate.go`、`scripts/verify_uploads.py`；110个worker/helper闭包成员未变。
- `build-progress-2.json`：OCI原生构建终态`complete && passed`，前端类型检查/build、Go build、vet/包编译和运行镜像三阶段均exit0。Go没有保留单元测试，`go test`只计包编译检查。
- `candidate.json`：原版上传生命周期73条和隔离schema13设置验证78条，共151条真实ARM64行为断言通过，绑定二进制/镜像/源码/验证器。原设置验证器的schema12断言失败单独保留（exit1/先通过3条），仅隔离副本精确改为13后通过，冻结源未改，不能说原版通过。
- 同报告的数据库一致副本在候选启动前后schema13、integrity ok、全部选择业务事实相同，并保持4项原有外键违规完整集合，摘要`52f39ea29bff8a3d4d68ab9284414ec3fd3e6a65e463c4d8729fa906104e18e6`。异常涉及`comic_chapter_items`和`jobs`，完整行仅在服务器私有目录。没有修复或删除这些行，不能声称外键0。
- `rollout.json`：一致停机快照SHA256`7028b1039d7ccbc15e17661bda49f01b257093238821f0128f6615222c57c570`，4个源成员实际发布，单次正式切换完成；所有businessComparisons为true，无恢复/回退。
- `verification.json`、`running-process.json`：真实运行版本、完整44资产成员、业务事实、worker状态/配置/能力及非目标容器保持。验证器采用同schema显式旧外键集合例外，任何变化仍拒绝。
- `public-final.json`、`storage-final.json`：公网及源站正常CA证书校验、资源、匿名/Origin和存储护栏最终通过。源站HTML字节相同；公网只剥离已观测的精确Cloudflare Analytics beacon后要求字节相同，其余应用资产逐字节检查。
- `operation-sources.json`：上线后额外保存10份明确运维材料到服务器全新`operation-sources/`，与传输文本UTF8字节摘要一致；没有覆写原执行脚本或旧证据。
- 独立审查见`review.md`；最终语法/JSON/diff/隐私检查见`completion-check.json`及`privacy-check.json`。

## 可复用决策、踩坑与约束

本次完整复用已审核的NAS-only切换/恢复逻辑，在全新目录保存基线、候选和快照，不重跑前次部署。实际行为改变必须在本轮候选上执行当前验证器，不能继承旧66条或前次144条。设置验证器过期schema断言与产品失败分开保留。上述规则已回写`.trellis/spec/backend/runtime-contract.md`，上传契约在`upload-contract.md`。

上传历史失败任务不因部署自动清错，用户可以使用“重试整理”在当前策略下处理原分片；本轮没有自动操作生产队列、创建登录或重复上传附件。

## 维护、回退与未完成事项

本轮部署目标已完成。连接仅使用`ssh instabox`；私有配置、原源成员、原overlay及一致快照位于服务器`/opt/nas-content-manager/.runtime/deploy/upload-extension-93ed94b/`。立即前一NAS镜像`nas-content-manager:latest-6876bbbd51f4`及其ID在切换前已核实并保留；未来回退须先重新核对镜像、schema13、数据盘、当前配置/源归属和空闲任务，只恢复本轮拥有的源/config及镜像，保留发布后的数据库写入，不直接覆盖旧数据库。

HEIC预览/转码、现存4项外键异常修复、生产登录/真实附件传输、大文件性能和重启验收仍不属于本次上线。未创建Git提交、未归档任务。来源为上述JSON、`deploy/runbook.md`、`implementation.md`和前一实现任务`../12-21-upload-image-extension-relax/summary.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
