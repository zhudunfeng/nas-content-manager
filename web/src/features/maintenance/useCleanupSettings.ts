import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { ComputedRef, Ref } from 'vue'
import { sessionGeneration } from '../../stores/session'
import { api, ApiError, errorMessage } from '../../utils/api'
import { cleanupPolicyDraft, validCleanupPolicy } from './cleanup'
import type { CleanupPolicyDraft, CleanupSettings, CleanupSettingsUpdate } from './cleanup'

/** 当前管理员页面读取和保存清理配置的固定接口。 */
const settingsPath: string = '/maintenance/cleanup'
/** 单次配置读取或写入的最大等待毫秒数。 */
const requestTimeoutMs: number = 12000

/** 清理配置面板所需的状态与操作。 */
interface CleanupSettingsForm {
  /** 当前读取到的服务器快照。 */ settings: Ref<CleanupSettings | null>
  /** 单独维护的可编辑策略。 */ draft: Ref<CleanupPolicyDraft[]>
  /** 当前执行的网络操作。 */ working: Ref<'read' | 'save' | null>
  /** 控件是否等待服务器版本或网络操作。 */ locked: ComputedRef<boolean>
  /** 草稿是否已经与服务器不同。 */ changed: ComputedRef<boolean>
  /** 草稿是否具备可保存的有效值。 */ valid: ComputedRef<boolean>
  /** 当前可操作的错误消息。 */ failure: Ref<string>
  /** 保存或读回结果提示。 */ feedback: Ref<string>
  /** 重新读取已经保存的配置和结果。 */ refresh: () => Promise<void>
  /** 保存当前版本的完整策略。 */ save: () => Promise<void>
}

/** 管理读写互斥、版本冲突与账号切换时的配置生命周期。 */
export function useCleanupSettings(): CleanupSettingsForm {
  const settings = ref<CleanupSettings | null>(null)
  const draft = ref<CleanupPolicyDraft[]>([])
  const working = ref<'read' | 'save' | null>(null)
  const readRequired = ref<boolean>(false)
  const failure = ref<string>('')
  const feedback = ref<string>('')
  const generation: number = sessionGeneration()
  let controller: AbortController | null = null
  let disposed: boolean = false

  const locked = computed<boolean>((): boolean => !settings.value || working.value !== null || readRequired.value)
  const changed = computed<boolean>((): boolean => draft.value.some((policy: CleanupPolicyDraft, index: number): boolean => {
    const saved = settings.value?.policies[index]
    return saved !== undefined && (
      policy.enabled !== saved.enabled || policy.weekday !== saved.weekday ||
      policy.time !== saved.time || policy.retentionDays !== saved.retentionDays
    )
  }))
  const valid = computed<boolean>((): boolean => draft.value.length > 0 && draft.value.every(validCleanupPolicy))

  /** 超时由当前请求处理，卸载或换账号后的请求结果全部丢弃。 */
  function owns(request: AbortController): boolean {
    return !disposed && generation === sessionGeneration() && controller === request
  }

  /** 单次只允许一个读取或保存；保存结果不确定时先锁定草稿，等待读回确认。 */
  async function update(input?: CleanupSettingsUpdate): Promise<void> {
    if (disposed || generation !== sessionGeneration() || controller) return
    const request: AbortController = new AbortController()
    controller = request
    working.value = input ? 'save' : 'read'
    failure.value = ''
    feedback.value = ''
    const timeout: ReturnType<typeof setTimeout> = setTimeout((): void => request.abort(), requestTimeoutMs)
    try {
      const current: CleanupSettings = await api<CleanupSettings>(settingsPath, input ? 'PUT' : 'GET', input, request.signal)
      if (!owns(request)) return
      settings.value = current
      draft.value = current.policies.map(cleanupPolicyDraft)
      if (input) feedback.value = '设置已保存，后续清理将按新计划执行。'
      else if (readRequired.value) feedback.value = '已读取当前生效的设置，请核对后再编辑。'
      readRequired.value = false
    } catch (error: unknown) {
      if (!owns(request)) return
      const conflict: boolean = error instanceof ApiError && error.status === 409
      const uncertain: boolean = request.signal.aborted || !(error instanceof ApiError) || error.status >= 500
      if (input && (conflict || uncertain)) {
        readRequired.value = true
        failure.value = conflict ? '设置已在其他页面更新，请重新读取后再编辑。' : '暂时无法确认保存结果，请重新读取设置。'
      } else {
        failure.value = request.signal.aborted ? '读取清理设置超时，请重试。' : errorMessage(error)
      }
    } finally {
      clearTimeout(timeout)
      if (owns(request)) {
        controller = null
        working.value = null
      }
    }
  }

  /** 只读回服务器快照，避免自动重发保存操作。 */
  function refresh(): Promise<void> {
    return update()
  }

  /** 仅在表单完整且匹配已读取版本时保存。 */
  async function save(): Promise<void> {
    if (!settings.value || locked.value || !changed.value) return
    const policies = draft.value.filter(validCleanupPolicy)
    if (policies.length !== draft.value.length) return
    await update({ revision: settings.value.revision, policies })
  }

  /** 会话失效或组件卸载时，立即释放请求并清除当前账号数据。 */
  function dispose(): void {
    disposed = true
    controller?.abort()
    controller = null
    settings.value = null
    draft.value = []
    working.value = null
    failure.value = ''
    feedback.value = ''
  }

  onMounted((): void => {
    window.addEventListener('session-changing', dispose)
    void refresh()
  })
  onBeforeUnmount((): void => {
    window.removeEventListener('session-changing', dispose)
    dispose()
  })

  return { settings, draft, working, locked, changed, valid, failure, feedback, refresh, save }
}
