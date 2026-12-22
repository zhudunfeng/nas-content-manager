# 本地图片上传后缀一致性校验移除

## 实际交付

- `internal/app/upload_validate.go`的共享图片准入函数改为仅有界读尽原字节，移除MIME嗅探、后缀比较及无用参数/import。独立图片、漫画散图和CBZ图片页采用同一策略。
- 保留32MiB、读取错误、清单后缀、分片摘要与长度、CBZ CRC/实际解压长度以及原有发布/权限边界。文件名及原字节不变，无schema迁移。
- 更新`scripts/verify_uploads.py`、`docs/uploads.md`、`docs/api.md`及`.trellis/spec/backend/upload-contract.md`。

## 可复用决策与约束

- 用户明确要求取消图片正文格式一致性准入：包括支持后缀下的PNG/JPG错配、HEIC头/JPG后缀和无图片签名正文。不增加HEIC扩展名、解码、转码或预览保证。
- 共享验证函数必须读尽有界流；仅删除判断后直接成功会跳过压缩包CRC尾部错误。
- 历史错误不会因代码修改自动消失；部署后需显式重试整理才能在新策略下验证已有任务，本轮未对生产队列执行操作。

## 验证证据

- `verification/uploads-lifecycle-result.json`与`uploads-lifecycle-assertions.json`：73条真实本机隔离HTTP/SQLite/文件系统断言，原字节回读、损坏CBZ拒绝、超32MiB清单拒绝，清理成功。
- `verification/core-result.json`与`core-assertions.json`：56条核心媒体断言。原编排在测试与自有进程清理完成后，因证据目标目录缺失退出1；仅从原运行根恢复断言，没有重跑或把原退出码改为0。恢复采集时的断言行数校验曾将汇总行算入，修正为逐条统计后完成；产品断言结果不变。
- `verification/jpeg-result.json`：5条真实FFmpeg JPEG编码、上传、发布、索引和原字节断言；生成媒体和数据库已清除。
- `verification/unit-budget.json`：6个临时Go子场景覆盖精确32MiB、+1和不同阶段读取错误；测试文件已清除。`go vet`、构建与清除临时测试后的全库包编译检查通过，命令见`implementation.md`。
- 上述验证绑定主服务二进制SHA256：`2151d93b26f7149b02311a82f91fd104116a8e891af753e5e3faba68992d4e9f`。
- 独立审查详见`review.md`，以该实际记录为准。
- `privacy-check.json`记录私有连接信息只读扫描，后续新增记录仍须纳入最终检查。

## 未完成事项与下一步

- 本轮仅完成代码与本地隔离验收，未构建OCI镜像、未部署或重启线上NAS，未重复上传用户附件或操作业务数据库。
- HEIC转换/预览不在本轮范围；上线后格式不同的原始文件仍可能无法显示或生成缩略图。
- 未提交或归档。`.codegraph/daemon.pid`为工具运行带来的独立变动，保留。

## 来源

- `prd.md`、`research/validation.md`：用户要求、调用与下游边界。
- 上述产品文件与上传spec：当前可执行契约。
- `verification/`、`implementation.md`、`review.md`：真实验证和审查事实。
