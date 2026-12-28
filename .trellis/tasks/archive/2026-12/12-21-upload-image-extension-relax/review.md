# 独立审查

## Findings (fixed)

- `.trellis/spec/backend/upload-contract.md`：通用Base案例仍说实际格式检查可能拒绝正文，容易误读为图片继续执行格式准入。已限定为非图片校验，并说明允许图片后缀不再比对正文格式。无产品代码修正。

## Findings (not fixed)

无剩余阻断。独立核对实现、调用、文档及下列实际证据后，未发现与本轮要求不符的产品变更。

## 行为复核

- `validateUploadImage(reader io.Reader) error`已去除嗅探、MIME比对及文件名参数；独立图片、漫画散图与CBZ页统一使用。仍以`maxPageBytes+1`限制读取，返回读取错误或超过32MiB时失败。
- CBZ仍实际读到EOF，从而触发ZIP CRC检查，并比较实际解压长度；归档路径、页数、大小与压缩比检查未变。清单仍调用`isImage`/`matchesType`限制图片文件后缀，未增加HEIC后缀。
- 原字节和文件名保持；下游扫描按后缀索引，原文件/漫画页流式读取没有重复签名阻断。阅读器、缩略图、响应MIME未改，说明未承诺HEIC转码或预览。
- 生命周期回归将不一致正文从失败集合移至实际发布/索引/逐字节读取的正向集合；保留损坏CBZ和大小边界拒绝。HEIC是小型文件头准入夹具，没有当作真实可解码HEIC。

## Verification

- Lint：审查期间`python -B scripts/project_env.py -- go vet ./...`通过；`gofmt -l internal/app/upload_validate.go`无输出；`git diff --check`通过。
- TypeCheck/编译：实现阶段Go构建与`go test ./...`通过；清除临时测试后包均为`[no test files]`，只计编译检查。未修改前端，无需重复前端构建。
- Tests：`verification/uploads-lifecycle-result.json`的73条实际断言、`jpeg-result.json`的5条真实JPEG断言、`core-result.json`的56条核心断言全部通过。6个直接调用真实函数的临时边界子场景见`unit-budget.json`，测试文件已确认清除。
- 证据绑定：直接计算主服务SHA256与生命周期、JPEG和核心报告一致，为`2151d93b26f7149b02311a82f91fd104116a8e891af753e5e3faba68992d4e9f`；当前上传回归脚本与报告SHA256一致，为`4ff80558a828c3f3942e2751b08f2426abf5712d5328d3157fbc85466f722b93`。生命周期断言文件确有73条，Python AST解析通过。
- 核心编排原退出码1如实保留：测试与进程清理已完成，随后导出目录缺失。采集只恢复原始56条断言，未重跑测试或改写原退出码；修正后采集器快照与执行时脚本已明确区分。
- 本轮均为本机隔离验收，未部署OCI、未操作历史生产任务、未新增浏览器会话。`.codegraph/daemon.pid`独立变动保留，未归入产品修改。
