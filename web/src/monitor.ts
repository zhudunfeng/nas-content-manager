/** 服务监控的观测状态；配置完成不等于服务在线。 */
export type MonitorState = 'healthy' | 'warning' | 'error' | 'disabled' | 'unknown' | 'configured'

/** 当前应用能够读取的运行环境指标。 */
export interface MonitorSystem {
  /** 运行环境的操作系统。 */ os: string
  /** 当前程序的处理器架构。 */ arch: string
  /** 运行时可见的逻辑处理器数量，不代表容器配额。 */ logicalCpus: number
  /** 两次有效采样之间的 CPU 使用率；首轮或不可读时为空。 */ cpuPercent: number | null
  /** 当前环境可观测的内存总字节数。 */ memoryTotalBytes: number | null
  /** 当前环境可观测的已用内存字节数。 */ memoryUsedBytes: number | null
  /** 当前环境可观测的可用内存字节数。 */ memoryAvailableBytes: number | null
  /** 当前 Go 进程的堆分配字节数。 */ processHeapBytes: number
  /** 当前 Go 进程的协程数量。 */ goroutines: number
  /** 系统指标的实际观测范围说明。 */ scope: string
}

/** 一个固定服务或依赖的实际观测结果。 */
export interface MonitorService {
  /** 服务的稳定标识。 */ id: string
  /** 服务的显示名称。 */ name: string
  /** 采集时能够确认的状态。 */ state: MonitorState
  /** 不含连接信息或凭据的中文状态说明。 */ message: string
  /** 本条状态的实际观测时间。 */ observedAt: string
  /** 最后成功观测时间；从未成功时为空字符串。 */ lastSuccessAt: string
}

/** 配置目录所在文件系统的容量，不代表目录自身占用。 */
export interface MonitorStorage {
  /** 路径条目的稳定标识。 */ id: string
  /** 配置目录的显示名称。 */ label: string
  /** 管理员可见的应用侧绝对路径。 */ path: string
  /** 目录用途标识。 */ kind: string
  /** 本次路径容量采集状态。 */ state: MonitorState
  /** 文件系统总容量字节数。 */ totalBytes: number | null
  /** 文件系统已用字节数，不含保留空间。 */ usedBytes: number | null
  /** 当前进程可用字节数。 */ availableBytes: number | null
  /** 文件系统已用容量百分比。 */ usedPercent: number | null
  /** 容量或路径不可读的中文说明。 */ message: string
}

/** 一次服务监控快照。 */
export interface MonitorSnapshot {
  /** 本次快照采集时间。 */ collectedAt: string
  /** 当前应用实例启动时间。 */ startedAt: string
  /** 当前应用实例运行秒数。 */ uptimeSeconds: number
  /** 服务端建议的最小刷新间隔秒数。 */ refreshAfterSeconds: number
  /** 运行环境和进程指标。 */ system: MonitorSystem
  /** 固定服务观测列表。 */ services: MonitorService[]
  /** 各配置目录所在文件系统容量。 */ storage: MonitorStorage[]
  /** 未能完整采集时的中文提示列表。 */ warnings: string[]
}

/** 将观测状态转换为中文，不将未知或仅配置状态展示为健康。 */
export function monitorStateLabel(state: MonitorState): string {
  const labels: Record<MonitorState, string> = { healthy: '正常', warning: '需要注意', error: '异常', disabled: '未启用', unknown: '未知', configured: '已配置' }
  return labels[state] ?? '未知'
}
