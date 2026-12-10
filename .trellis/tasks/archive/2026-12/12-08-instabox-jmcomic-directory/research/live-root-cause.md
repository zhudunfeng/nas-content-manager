# Instabox JMComic 目录错误

- 生产操作 `7d3ebbc2-9e62-4ff2-aeae-ac261e10b257` 和 `a767b4be-c168-4442-8350-8cc0ad572bb0` 的原预览分别冻结了 438、162 页。旧版运行失败没有写入暂存图片或检查点。前者已经用完三次标准执行机会。
- 隔离诊断只记录数字、异常类别和脱敏节点摘要：原 API 章节接口返回了服务层判定为成功的响应，但其 `images` 是空数组，桥接将章节页数 0 判为 `invalid number`。另几次同编号读回完整目录，原身份及页数保持一致。不能把空目录当作有效响应，也不能用漫画首页宣布的总页数代替真实图片清单。
- 固定 `jmcomic==2.7.12` 客户端只将传输错误、非 JSON 和异常 HTTP 响应计入节点失败，未识别这种空章节。扩展固定实现，仅对章节的成功空数组复用原客户端节点选择进行最多四次调用；非空目录继续原有校验。
- 远端脱敏证据：`/data/home/software/nas/.runtime/deploy/jmcomic-directory/diagnostic-conditions.jsonl`、`diagnostic-preview.jsonl` 与 `candidate-preview.jsonl`。不记录漫画标题、图片、上游地址或请求头。
