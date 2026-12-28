# 实现与验证

## 实际变更

- `internal/app/upload_validate.go`：`validateUploadImage(reader io.Reader) error`移除文件头嗅探及后缀比对，以最多`maxPageBytes+1`字节的流式读取保留32MiB和读取错误边界；独立图片、漫画散图和CBZ页共用。CBZ实际解压长度、CRC及归档检查不变。
- `scripts/verify_uploads.py`：将原必须拒绝的无图片签名和PNG正文/JPG后缀改为正向准入；增加HEIC头/JPG后缀小夹具，在图片、散图、CBZ发布入库后逐字节回读。保留坏CRC、超过32MiB清单与生命周期/权限/分片边界。
- `docs/uploads.md`、`docs/api.md`：同步仅按允许后缀和字节/可读性准入的契约，说明不转码、不增加HEIC后缀或预览能力。

## 已执行检查

下列命令均由仓库环境包装执行：

```powershell
python -B scripts/project_env.py -- gofmt -w internal/app/upload_validate.go
python -B scripts/project_env.py -- go vet ./...
python -B scripts/project_env.py -- go build -o .runtime/verify/upload-extension-nas.exe ./cmd/nas
python -B scripts/project_env.py -- go test ./internal/app -run TestTemporaryUploadImageBudget -count=1 -v
python -B scripts/project_env.py -- go test ./...
python -B scripts/project_env.py -- python -B scripts/verify_uploads.py --binary .runtime/verify/upload-extension-nas.exe --case lifecycle --evidence-dir .trellis/tasks/12-21-upload-image-extension-relax/verification
python -B scripts/project_env.py -- python -B .runtime/ops/upload_extension_jpeg.py
```

- `gofmt`、`go vet ./...`、构建、Python AST解析和`git diff --check`通过。
- 临时Go单元测试6个子场景通过：无签名小正文、精确32MiB、超过一字节、起始/中途/精确边界后读取错误。测试文件已按要求清除。证据：`verification/unit-budget.json`。
- 清除临时测试后的`go test ./...`全部包通过，但均标记`[no test files]`，仅作为包编译检查，不计作行为测试。
- 实际上传生命周期回归73项通过；`verification/uploads-lifecycle-result.json`、`verification/uploads-lifecycle-assertions.json`。真实本机HTTP、SQLite、文件系统；已清理本轮媒体和数据库。
- 独立JPEG补充回归5项通过；`verification/jpeg-result.json`。FFmpeg把本轮生成的160x120 PNG编码为真实JPEG，再上传、发布、索引并从原文件接口逐字节读取；已清理夹具。无需修改已验收的产品/主回归脚本或重跑全套。
- 父代理另执行独立核心回归，具体结论以其`verification/`报告为准。

## 产物绑定

- 二进制：`.runtime/verify/upload-extension-nas.exe`
- SHA256：`2151d93b26f7149b02311a82f91fd104116a8e891af753e5e3faba68992d4e9f`
- 上传主回归脚本SHA256：`4ff80558a828c3f3942e2751b08f2426abf5712d5328d3157fbc85466f722b93`

## 边界与未完成事项

- HEIC场景是包含`ftypheic`头的小型准入夹具，不是完整可解码HEIC，未宣称HEIC可预览或转码成功。
- 移除该校验意味着任意正文配允许的图片后缀可进入上传整理；保留文件名和原始字节，下游MIME、解码、缩略图及浏览器能力不变。
- 本实现未访问生产、未部署、未修改真实业务数据库、未重试历史任务、未创建Git提交或归档任务。
