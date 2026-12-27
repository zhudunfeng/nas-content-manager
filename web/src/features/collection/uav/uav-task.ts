import type { CollectionPreview, CollectionTask } from '../types'

/** 首次提交后固定意图，网络结果不明时仍复用原始请求。 */
export interface UAVTaskInput {
  /** 持久幂等编号。 */ requestId: string
  /** 已确认的预览。 */ previewId: string
  /** 固定视频分类。 */ contentType: 'video'
  /** 是否创建独立媒体库。 */ createLibrary: boolean
  /** 现有目标库。 */ libraryId: number
}
/** 每条视频独立保留预览、幂等请求和实际任务事实。 */
export interface UAVBatchRow {
  /** 当前站点规范单视频编号。 */ videoId: string
  /** 仅用于预览失败时的搜索摘要。 */ title: string
  /** 已由服务端确认的当前预览。 */ preview: CollectionPreview | null
  /** 独立预览与受理状态。 */ state: 'waiting' | 'previewing' | 'ready' | 'preview_failed' | 'submitting' | 'submitted' | 'submit_failed' | 'existing'
  /** 可安全展示的中文错误。 */ error: string
  /** 发送前冻结的完整任务请求。 */ input: UAVTaskInput | null
  /** 已读取的实际持久任务。 */ task: CollectionTask | null
  /** 去重冲突明确指定的原任务编号。 */ existingTaskId: string
}
