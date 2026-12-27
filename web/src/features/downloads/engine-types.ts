import type { TorrentSearchSource } from './torrent-types'

/** 可托管的两个固定组件，浏览器不能指定任意镜像。 */
export type EngineComponentId = 'qbittorrent' | 'jackett'

/** 引擎组件的部署归属与应用连接状态。 */
export interface EngineComponent {
  /** 固定组件标识。 */ id: EngineComponentId
  /** 部署配置指定的管理模式。 */ mode: 'disabled' | 'external' | 'managed'
  /** Docker 元数据确认的存在情况。 */ presence: string
  /** 容器运行状态，和应用连接分开判断。 */ runtime: string
  /** 应用实际适配器的连接就绪情况。 */ readiness: string
  /** 不包含地址或凭据的中文诊断。 */ message: string
  /** 启动操作所需的乐观修订号。 */ revision: number
  /** 后端是否已确认允许初始化。 */ canInitialize: boolean
  /** 后端是否已确认允许启动原受管实例。 */ canStart: boolean
}

/** 初始化控制面的只读安全快照。 */
export interface EngineStatus {
  /** 私有助手的可用性。 */ helper: string
  /** 已脱敏的控制面说明。 */ message: string
  /** 固定组件的独立状态。 */ components: EngineComponent[]
  /** 重新打开后可继续观察的持久任务编号。 */ activeTaskId: string
  /** qBittorrent 首次使用告知版本。 */ noticeVersion: string
  /** qBittorrent 首次使用告知文本。 */ noticeText: string
  /** Jackett 仅限宿主回环的配置端口。 */ setupPort: number
}

/** 一层镜像的真实处理进度，不代表整体完成百分比。 */
export interface EngineLayer {
  /** 可公开显示的镜像层短标识。 */ id: string
  /** 受控中文层状态。 */ status: string
  /** 实际处理的字节数。 */ current: number
  /** 实际总字节数，零表示未知。 */ total: number
}

/** 单组件的持久安装步骤。 */
export interface EngineStep {
  /** 固定组件标识。 */ component: EngineComponentId
  /** 当前阶段。 */ phase: string
  /** 阶段的执行状态。 */ state: string
  /** 尝试次数。 */ attempt: number
  /** 已脱敏的中文进度或错误。 */ message: string
  /** 最新且有界的镜像层状态。 */ layers: EngineLayer[]
}

/** 助手独立持久化的初始化任务。 */
export interface EngineTask {
  /** 服务端任务编号。 */ id: string
  /** 首次授权的初始化或启动操作。 */ action: 'initialize' | 'start'
  /** 任务执行状态。 */ state: string
  /** 重试时必须提交的乐观修订号。 */ revision: number
  /** 本任务确认过的固定组件集合。 */ components: EngineComponentId[]
  /** 每个组件的独立安装结果。 */ steps: EngineStep[]
  /** 创建时间。 */ createdAt: string
  /** 最近更新时间。 */ updatedAt: string
  /** 不含原始引擎响应的中文说明。 */ message: string
}

/** 初始化任务的安全中文事件。 */
export interface EngineEvent {
  /** 单任务递增事件序号。 */ sequence: number
  /** 关联的固定组件。 */ component: EngineComponentId | ''
  /** 信息或错误级别。 */ level: string
  /** 已脱敏并有长度上限的中文事件。 */ message: string
  /** 事件时间。 */ createdAt: string
}

/** 可恢复轮询的任务快照及增量事件。 */
export interface EngineTaskResponse {
  /** 最新完整任务。 */ task: EngineTask
  /** 本次新增的有界事件。 */ events: EngineEvent[]
  /** 后续读取使用的事件游标。 */ nextSequence: number
  /** 事件历史已过期时要求重载快照。 */ reloadRequired: boolean
}

/** 来源同步只返回可公开的候选名称和稳定编号。 */
export interface EngineSourceSync {
  /** 已配置的安全来源候选。 */ candidates: TorrentSearchSource[]
  /** 当前实际接入的来源编号。 */ selectedIds: string[]
  /** 超过八个来源时必须由用户明确选择。 */ selectionRequired: boolean
  /** 搜索就绪或等待配置的状态。 */ state: string
  /** 不包含站点地址或密钥的说明。 */ message: string
}
