import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { ComputedRef, Ref } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import type { User } from '../account/types'
import type { Job, Library, Settings, Stats } from './types'

interface LibraryOptions {
  /** 当前前端会话。 */
  user: Readonly<Ref<User | null>>
  /** 当前账号可见的媒体库。 */
  libraries: Ref<Library[]>
  /** 是否能管理媒体库与后台任务。 */
  isAdmin: Readonly<Ref<boolean>>
  /** 展示操作反馈。 */
  notify: (message: string) => void
  /** 内容更新后刷新正在浏览的目录。 */
  refreshCatalog: (background: boolean) => Promise<void>
  /** 报告读取配置的页面错误。 */
  contentError: Ref<string>
}

interface LibraryWorkspace {
  jobs: Ref<Job[]>
  settings: Ref<Settings | null>
  stats: Ref<Stats>
  metadataError: Ref<string>
  showLibraryDialog: Ref<boolean>
  deleting: Ref<Library | null>
  actionBusy: Ref<boolean>
  activeJobs: ComputedRef<Job[]>
  refreshMetadata: () => Promise<void>
  libraryCreated: (library: Library) => Promise<void>
  scanLibrary: (library: Library) => Promise<void>
  deleteLibrary: () => Promise<void>
  jobAction: (job: Job, action: 'cancel' | 'retry') => Promise<void>
  loadSettings: () => Promise<void>
  startJobPolling: () => void
  resetLibrary: () => void
}

/** 管理媒体库索引、设置快照与后台扫描轮询。 */
export function useLibraryWorkspace({ user, libraries, isAdmin, notify, refreshCatalog, contentError }: LibraryOptions): LibraryWorkspace {
  /** 活动任务状态轮询间隔，兼顾任务完成提示与周期请求数量。 */
  const activeJobPollIntervalMs: number = 10_000
  /** 空闲任务状态轮询间隔，降低管理员页面的常驻请求量。 */
  const idleJobPollIntervalMs: number = 30_000
  const jobs = ref<Job[]>([])
  const settings = ref<Settings | null>(null)
  const stats = ref<Stats>({ total: 0, video: 0, image: 0, comic: 0, novel: 0, music: 0, totalSize: 0 })
  const showLibraryDialog = ref<boolean>(false)

  const deleting = ref<Library | null>(null)
  const actionBusy = ref<boolean>(false)

  const activeJobs = computed<Job[]>((): Job[] => jobs.value.filter((job: Job): boolean => job.status === 'running' || job.status === 'queued'))

  const metadataError = ref<string>('')
  let metadataRequest: number = 0
  /** 让显式 metadata 读取和周期任务读取按最近发出的 jobs 请求提交结果。 */
  let jobsRequestGeneration: number = 0
  /** 后台任务只保留一个下一轮定时器。 */
  let pollTimer: ReturnType<typeof setTimeout> | undefined
  /** 轮询与登录管理员工作区绑定，不随其他角色启动。 */
  let pollingStarted: boolean = false
  /** 慢请求完成前不允许启动第二次周期读取。 */
  let pollInFlight: boolean = false
  /** 隐藏页取消当前周期请求并在恢复可见时重查。 */
  let pollController: AbortController | null = null
  /** 可见性恢复发生在请求在途时，要求该请求结束后立即补查。 */
  let immediatePollRequested: boolean = false
  /** 保护登录、退出或管理员权限变化期间的轮询代次。 */
  let pollingGeneration: number = 0

  /** 接受最新任务快照并记录活动状态边沿。 */
  function replaceJobs(snapshot: Job[]): boolean {
    const hadActiveJobs: boolean = activeJobs.value.length > 0
    jobs.value = snapshot
    const hasActiveJobs: boolean = activeJobs.value.length > 0
    if (hadActiveJobs !== hasActiveJobs) {
      console.info(hasActiveJobs ? '检测到后台任务，已切换为活动状态检查' : '后台任务已全部结束')
    }
    return hadActiveJobs && !hasActiveJobs
  }

  /** 按最近一次任务状态选择活动或空闲轮询间隔。 */
  function nextJobPollDelay(): number {
    return activeJobs.value.length > 0 ? activeJobPollIntervalMs : idleJobPollIntervalMs
  }

  /** 在当前请求完成后安排唯一的下一轮状态检查。 */
  function scheduleJobPoll(delay: number = nextJobPollDelay()): void {
    clearTimeout(pollTimer)
    pollTimer = undefined
    if (!pollingStarted || !user.value || !isAdmin.value || document.hidden) return
    if (pollInFlight) {
      if (delay === 0) immediatePollRequested = true
      return
    }
    pollTimer = setTimeout((): void => {
      pollTimer = undefined
      void pollJobs()
    }, delay)
  }

  /** 停止定时器并废弃任何在途的旧工作区状态请求。 */
  function stopJobPolling(): void {
    pollingStarted = false
    pollingGeneration++
    clearTimeout(pollTimer)
    pollTimer = undefined
    jobsRequestGeneration++
    pollController?.abort()
    immediatePollRequested = false
  }

  /** 刷新媒体库与索引统计，不把单一失败隐藏为有效空库。 */
  async function refreshMetadata(): Promise<void> {
    if (!user.value) return
    const request: number = ++metadataRequest
    const jobsRequest: number = ++jobsRequestGeneration
    try {
      const [libraryResult, statsResult, jobResult] = await Promise.all([api<{ libraries: Library[] }>('/libraries'), api<Stats>('/stats'), isAdmin.value ? api<{ jobs: Job[] }>('/jobs') : Promise.resolve({ jobs: [] })])
      if (request !== metadataRequest) return
      libraries.value = libraryResult.libraries
      stats.value = statsResult
      let activeJobEnded: boolean = false
      if (jobsRequest === jobsRequestGeneration) {
        activeJobEnded = replaceJobs(jobResult.jobs)
      }
      metadataError.value = ''
      if (activeJobEnded) await refreshCatalog(true)
    } catch (error: unknown) { if (request === metadataRequest && !isAbort(error)) metadataError.value = errorMessage(error) }
    finally { if (request === metadataRequest) scheduleJobPoll() }
  }

  /** 任务结束时刷新媒体库与统计，不再次读取已经更新的任务列表。 */
  async function refreshLibraryProjection(): Promise<void> {
    if (!user.value) return
    const request: number = ++metadataRequest
    try {
      const [libraryResult, statsResult] = await Promise.all([api<{ libraries: Library[] }>('/libraries'), api<Stats>('/stats')])
      if (request !== metadataRequest) return
      libraries.value = libraryResult.libraries
      stats.value = statsResult
      metadataError.value = ''
    } catch (error: unknown) { if (request === metadataRequest && !isAbort(error)) metadataError.value = errorMessage(error) }
  }

  /** 单飞读取后台任务，完成边沿才刷新媒体库、统计和当前目录。 */
  async function pollJobs(): Promise<void> {
    if (!pollingStarted || !user.value || !isAdmin.value || document.hidden) return
    if (pollInFlight) return
    pollInFlight = true
    const generation: number = pollingGeneration
    const request: number = ++jobsRequestGeneration
    const controller: AbortController = new AbortController()
    pollController = controller
    try {
      const result = await api<{ jobs: Job[] }>('/jobs', 'GET', undefined, controller.signal)
      if (generation !== pollingGeneration || request !== jobsRequestGeneration || !user.value || !isAdmin.value || document.hidden) return
      const activeJobEnded: boolean = replaceJobs(result.jobs)
      if (activeJobEnded) {
        await refreshLibraryProjection()
        if (generation !== pollingGeneration || !user.value || !isAdmin.value) return
        await refreshCatalog(true)
      }
    } catch (error: unknown) { if (generation === pollingGeneration && !document.hidden && !isAbort(error) && !(error instanceof Error && error.message.includes('会话'))) console.warn('后台任务状态暂未更新') }
    finally {
      if (pollController === controller) pollController = null
      pollInFlight = false
      const shouldContinue: boolean = pollingStarted && (generation === pollingGeneration || immediatePollRequested)
      const delay: number = immediatePollRequested ? 0 : nextJobPollDelay()
      immediatePollRequested = false
      if (shouldContinue) scheduleJobPoll(delay)
    }
  }

  /** 页面进入后台时停止周期请求，恢复可见后执行一次即时检查。 */
  function onVisibilityChange(): void {
    if (document.hidden) {
      clearTimeout(pollTimer)
      pollTimer = undefined
      pollController?.abort()
      return
    }
    scheduleJobPoll(0)
  }

  /** 媒体库添加后在现有页面立即显示后台扫描状态。 */
  async function libraryCreated(library: Library): Promise<void> {
    showLibraryDialog.value = false
    libraries.value.push(library)
    notify('媒体库已添加，正在后台扫描')
    await refreshMetadata()
    await refreshCatalog(false)
  }

  /** 对已有媒体库提交手动扫描。 */
  async function scanLibrary(library: Library): Promise<void> {
    if (!isAdmin.value) return
    try {
      await api(`/libraries/${library.id}/scan`, 'POST')
      notify(`“${library.name}”扫描已排队`)
      await refreshMetadata()
    } catch (error: unknown) { if (!isAbort(error)) notify(errorMessage(error)) }
  }

  /** 删除媒体库索引，源文件始终保留。 */
  async function deleteLibrary(): Promise<void> {
    if (!deleting.value || !isAdmin.value) return
    const generation: number = sessionGeneration()
    actionBusy.value = true
    try {
      await api(`/libraries/${deleting.value.id}`, 'DELETE')
      deleting.value = null
      notify('媒体库索引已移除，原文件保持不变')
      await refreshMetadata()
    } catch (error: unknown) { if (!isAbort(error)) notify(errorMessage(error)) }
    finally { if (generation === sessionGeneration()) actionBusy.value = false }
  }

  /** 取消或重新提交后台任务。 */
  async function jobAction(job: Job, action: 'cancel' | 'retry'): Promise<void> {
    if (!isAdmin.value) return
    try {
      await api(`/jobs/${job.id}/${action}`, 'POST')
      notify(action === 'cancel' ? '已请求取消任务' : '任务已重新排队')
      await refreshMetadata()
    } catch (error: unknown) { if (!isAbort(error)) notify(errorMessage(error)) }
  }

  /** 读取服务端配置状态，防止将硬件能力猜测为已启用。 */
  async function loadSettings(): Promise<void> {
    if (!user.value || !isAdmin.value) return
    contentError.value = ''
    try { settings.value = await api<Settings>('/settings') }
    catch (error: unknown) { if (!isAbort(error)) contentError.value = errorMessage(error) }
  }

  /** 开始管理员单飞轮询，并按已加载的任务状态选择初始间隔。 */
  function startJobPolling(): void {
    stopJobPolling()
    pollingStarted = Boolean(user.value && isAdmin.value)
    scheduleJobPoll(pollInFlight ? 0 : nextJobPollDelay())
  }

  /** 释放旧账号的媒体库、后台任务和设置快照。 */
  function resetLibrary(): void {
    stopJobPolling()
    showLibraryDialog.value = false
    metadataRequest++
    jobsRequestGeneration++
    libraries.value = []
    jobs.value = []
    settings.value = null
    stats.value = { total: 0, video: 0, image: 0, comic: 0, novel: 0, music: 0, totalSize: 0 }
    deleting.value = null
    actionBusy.value = false
    metadataError.value = ''
  }

  onMounted((): void => document.addEventListener('visibilitychange', onVisibilityChange))
  onBeforeUnmount((): void => {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    stopJobPolling()
  })

  return {
    jobs, settings, stats, metadataError, showLibraryDialog, deleting, actionBusy, activeJobs,
    refreshMetadata, libraryCreated, scanLibrary, deleteLibrary, jobAction, loadSettings, startJobPolling, resetLibrary,
  }
}
