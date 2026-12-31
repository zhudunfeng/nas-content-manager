# Markdown 网络端点语法抽查

- 查询范围为仓库 Markdown 中域名、IP 和端口的写法，日期为 2026-12-31。
- CodeGraph 索引的文件语言列表不包含 Markdown，完整验收应以 Git 文件清单为准。本次补充抽查按仓库文档目录读取工作树，扫描了 892 个 Markdown 路径，包含新建的 PRD。

## 候选形式与抽查来源

| 形式 | 抽查来源 |
| --- | --- |
| 常规 URL、Markdown 链接和图片、HTML 属性、尖括号自动链接 | `.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/upstream-source/README.en.md` 原始第 15 行起，`.trellis/tasks/archive/2026-12/12-07-remote-moviepilot/research/integration.md` 原始第 204 行起 |
| 独立域名、用户名加域名形式 | `.trellis/spec/backend/uav-access-contract.md`，`docs/downloads.md` 原始第 80–81 行 |
| 括号内的 IPv6、IPv4 网段 | `.trellis/tasks/archive/2026-12/12-10-plugin-nas-private-network/research/bridge.md` 原始第 9 行，`.trellis/tasks/archive/2026-12/12-12-oracle-admin-ingress/prd.md` 原始第 3 行 |
| 数字配置字段、容器端口映射和附协议后缀的端口 | `README.md` 原始第 61、66 行，`.trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/prd.md` 原始第 17、47 行 |
| SSH 转发、SSH 和容器短参数、长参数和连续端口表述 | `docs/components.md` 原始第 30 行，`docs/downloads.md` 原始第 81 行，`.trellis/tasks/archive/2026-12/12-10-plugin-nas-private-network/summary.md` 原始第 12 行 |
| 中文端口表述的前置数字和后置数字 | `.trellis/tasks/archive/2026-12/12-12-moviepilot-https/prd.md` 原始第 11、16 行，`README.md` 原始第 200 行 |

## 复扫注意点

- 分别查找协议地址、独立域名、经过地址解析验证的 IP、主机端口组合、独立端口字段和上下文端口列表。确认带变量默认值的示例、映射的两端，以及注释内记录均已覆盖。
- 独立 IPv6 候选也出现在 `docs/bt-windows.md`、`docs/verification.md`、`docs/api.md` 和跨平台规范。点分域名还可以带通配符，例子位于 UAV 上游 README 归档。
- 数字冒号也用于时刻、文件行号、比例等。点分字符串会命中版本、文件名、包名和相对链接。按语义确认这些候选，保留文档中的有效证据和引用。
- 命中数属于启发式候选且类别相互重叠。输出文件路径、原始行号和数量即可定位，具体值仅留在忽略目录。
- 依据见[私有连接记录指南](../../../../../spec/guides/private-connection-records-guide.md)。
