/** 目标偏好的来源模式，决定服务器使用哪一种路径校验。 */
export type TargetMode = 'register' | 'copy' | 'acquire' | 'bt'

import type { ContentType } from '../../types/media'

/** 服务器保存并复核的目标建议。 */
export interface TargetPreference {
  /** 来源编号，直接下载使用保留值 bt。 */ sourceId: string
  /** 实际获取或登记方式。 */ mode: TargetMode
  /** 内容分类。 */ contentType: ContentType
  /** 是否允许首次建库。 */ createLibrary: boolean
  /** 已绑定的媒体库编号。 */ libraryId: number
  /** 乐观并发修订。 */ revision: number
  /** 当前目录和媒体库是否仍兼容。 */ valid: boolean
  /** 失效或兼容说明。 */ reason: string
  /** 最近保存时间。 */ updatedAt: string
}

/** 需要处理记录所提供的固定导航操作。 */
export interface AttentionAction {
  /** 目标页面类型。 */ kind: 'download' | 'collection' | 'job' | 'source' | 'mapping' | 'capabilities'
  /** 中文动作名称。 */ label: string
  /** 持久实体编号。 */ entityId: string
  /** 事实版本，仅供原操作再次核验。 */ revision: number
}

/** 持久且按实体去重的异常事实。 */
export interface AttentionItem {
  /** 稳定记录编号。 */ id: string
  /** 关联实体类型。 */ entityKind: string
  /** 关联实体编号。 */ entityId: string
  /** 固定问题分类。 */ causeCode: string
  /** 底层事实是否恢复。 */ state: 'open' | 'resolved'
  /** 管理员是否已经知悉本次事实。 */ acknowledged: boolean
  /** 操作需要的当前修订。 */ revision: number
  /** 脱敏中文说明。 */ message: string
  /** 首次出现时间。 */ firstSeenAt: string
  /** 最近确认时间。 */ lastSeenAt: string
  /** 实际恢复时间。 */ resolvedAt: string
  /** 返回原业务入口的操作。 */ actions: AttentionAction[]
}

/** 显式完成目录到目标媒体库的授权。 */
export interface ImportMappingInput {
  /** 已保存的外部来源编号。 */ sourceId: string
  /** 已授权媒体根编号。 */ rootId: string
  /** 根以内的完成目录相对路径。 */ path: string
  /** 入库内容分类。 */ contentType: ContentType
  /** 首次创建媒体库授权。 */ createLibrary: boolean
  /** 明确的现有媒体库。 */ libraryId: number
  /** 是否持续发现成品。 */ enabled: boolean
  /** 两次观察之间的稳定窗口秒数。 */ stableSeconds: number
  /** 是否处理初次发现时已经存在的成品。 */ includeExisting: boolean
  /** 编辑版本，新建为零。 */ revision: number
}

/** 映射配置及实际后台运行状态。 */
export interface ImportMapping extends ImportMappingInput {
  /** 映射稳定编号。 */ id: string
  /** 创建授权时的来源版本。 */ sourceRevision: number
  /** 当前发现阶段。 */ state: 'disabled' | 'watching' | 'stabilizing' | 'blocked'
  /** 最近成功观察时间。 */ lastSuccessAt: string
  /** 最近脱敏失败原因。 */ lastError: string
  /** 下次检查时间。 */ nextRunAt: string
  /** 等待稳定的单元数量。 */ pendingCount: number
  /** 已受理的持久任务数量。 */ acceptedCount: number
  /** 最近更新时间。 */ updatedAt: string
}

/** 能力表单单字段的保存值与本次实际值。 */
export interface CapabilityField {
  /** 服务器固定字段名。 */ key: string
  /** 中文字段标题。 */ label: string
  /** 所属设置分组。 */ group: string
  /** 固定控件类型。 */ type: 'text' | 'secret' | 'select'
  /** 配置用途和生效说明。 */ description: string
  /** 本次进程有效值，秘密始终为空。 */ value: string
  /** 已保存值，秘密始终为空。 */ savedValue: string
  /** 是否已配置秘密或非空值。 */ configured: boolean
  /** 有效配置的来源。 */ source: 'process' | 'dotenv' | 'saved' | 'default' | 'cli' | 'deployment'
  /** 保存值是否被高优先级配置覆盖。 */ overridden: boolean
  /** 服务器允许的固定选项。 */ options: string[]
}

/** 能力保存、实际配置和运行状态的统一响应。 */
export interface CapabilitySettings {
  /** 防止覆盖并发设置的配置修订。 */ revision: string
  /** 是否存在可写的原生控制器。 */ mode: 'native' | 'external'
  /** 当前运行方式是否支持网页保存。 */ editable: boolean
  /** 运行方式和生效边界说明。 */ message: string
  /** 已保存但尚需应用的配置。 */ restartPending: boolean
  /** 受控固定表单字段。 */ fields: CapabilityField[]
  /** 独立实际探测结果。 */ states: { /** 固定能力标识。 */ kind: string; /** 中文名称。 */ name: string; /** 实际状态。 */ state: string; /** 中文诊断。 */ reason: string }[]
}
