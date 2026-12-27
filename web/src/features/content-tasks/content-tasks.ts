import { collectionImportLabel, collectionStateLabel } from '../collection/collection'
import { downloadStateLabel, importStateLabel } from '../downloads/downloads'
import type { ContentType } from '../../types/media'

/** 内容任务按用户下一步操作分组。 */
export type ContentTaskPhase = 'active' | 'attention' | 'ready'

/** 聚合列表中的原任务及其公开阶段。 */
export interface ContentTask {
  /** 对应的原业务。 */ kind: 'collection' | 'download'
  /** 原业务的稳定任务编号。 */ id: string
  /** 已脱敏的标题。 */ title: string
  /** 入库内容分类。 */ contentType: ContentType
  /** 原获取或传输状态。 */ state: string
  /** 原发布及扫描状态。 */ importState: string
  /** 可告诉用户的业务说明。 */ message: string
  /** 最近一次任务更新。 */ updatedAt: string
  /** 唯一可打开的索引条目，多个结果时留空。 */ openItemId?: number
}

/** 内容任务汇总的分页结果。 */
export interface ContentTaskPage {
  /** 当前页任务。 */ tasks: ContentTask[]
  /** 当前分组总数。 */ total: number
  /** 服务端确认的页码。 */ page: number
  /** 服务端固定页大小。 */ pageSize: number
}

/** 同时保留原获取阶段与发布/入库阶段，便于理解当前步骤。 */
export function contentTaskStage(task: ContentTask): string {
  const download: boolean = task.kind === 'download'
  return [
    download ? downloadStateLabel(task.state) : collectionStateLabel(task.state),
    download ? importStateLabel(task.importState) : collectionImportLabel(task.importState),
  ].filter((label: string, index: number, labels: string[]): boolean => labels.indexOf(label) === index).join(' · ')
}

/** 选集入口只有明确在等用户选择时才突出。 */
export function contentTaskNeedsSelection(task: ContentTask): boolean {
  return task.state === 'awaiting_selection' || task.state === 'pending_selection'
}

/** 为当前状态给出明确的下一个用户动作。 */
export function contentTaskActionLabel(task: ContentTask, phase: ContentTaskPhase): string {
  if (phase === 'ready') return task.openItemId ? '打开内容' : '查看入库内容'
  if (contentTaskNeedsSelection(task)) return '选择文件'
  return phase === 'attention' ? '查看并处理' : '查看进度'
}
