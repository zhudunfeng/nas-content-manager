import { computed, onBeforeUnmount, ref } from 'vue'
import type { Ref } from 'vue'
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

/** 管理媒体库索引、设置快照与后台扫描轮询。 */
export function useLibraryWorkspace({ user, libraries, isAdmin, notify, refreshCatalog, contentError }: LibraryOptions) {
  const jobs = ref<Job[]>([])
  const settings = ref<Settings | null>(null)
  const stats = ref<Stats>({ total: 0, video: 0, image: 0, comic: 0, novel: 0, music: 0, totalSize: 0 })
  const showLibraryDialog = ref<boolean>(false)

  const deleting = ref<Library | null>(null)
  const actionBusy = ref<boolean>(false)

  const activeJobs = computed<Job[]>((): Job[] => jobs.value.filter((job: Job): boolean => job.status === 'running' || job.status === 'queued'))

  const metadataError = ref<string>('')
  let metadataRequest: number = 0
  let pollTimer: ReturnType<typeof setInterval> | undefined
  let activeBefore: boolean = false

  /** 刷新媒体库与索引统计，不把单一失败隐藏为有效空库。 */
  async function refreshMetadata(): Promise<void> {
    if (!user.value) return
    const request: number = ++metadataRequest
    try {
      const [libraryResult, statsResult, jobResult] = await Promise.all([api<{ libraries: Library[] }>('/libraries'), api<Stats>('/stats'), isAdmin.value ? api<{ jobs: Job[] }>('/jobs') : Promise.resolve({ jobs: [] })])
      if (request !== metadataRequest) return
      libraries.value = libraryResult.libraries
      stats.value = statsResult
      jobs.value = jobResult.jobs
      activeBefore = activeJobs.value.length > 0
      metadataError.value = ''
    } catch (error: unknown) { if (request === metadataRequest && !isAbort(error)) metadataError.value = errorMessage(error) }
  }

  /** 周期检查后台任务；活动期间轻量更新列表，失败可在任务页恢复。 */
  async function pollJobs(): Promise<void> {
    if (!user.value || !isAdmin.value || document.hidden) return
    try {
      const result = await api<{ jobs: Job[] }>('/jobs')
      jobs.value = result.jobs
      const activeNow: boolean = activeJobs.value.length > 0
      if (activeBefore || activeNow) {
        await refreshMetadata()
        await refreshCatalog(true)
      }
      activeBefore = activeNow
    } catch (error: unknown) { if (!isAbort(error) && !(error instanceof Error && error.message.includes('会话'))) console.warn('后台任务状态暂未更新') }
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

  /** 开始管理员轮询，重复初始化时替换原有定时器。 */
  function startJobPolling(): void {
    clearInterval(pollTimer)
    if (isAdmin.value) pollTimer = setInterval((): void => { void pollJobs() }, 4000)
  }

  /** 释放旧账号的媒体库、后台任务和设置快照。 */
  function resetLibrary(): void {
    showLibraryDialog.value = false
    metadataRequest++
    libraries.value = []
    jobs.value = []
    settings.value = null
    stats.value = { total: 0, video: 0, image: 0, comic: 0, novel: 0, music: 0, totalSize: 0 }
    deleting.value = null
    actionBusy.value = false
    metadataError.value = ''
    activeBefore = false
    clearInterval(pollTimer)
  }

  onBeforeUnmount((): void => clearInterval(pollTimer))

  return {
    jobs, settings, stats, metadataError, showLibraryDialog, deleting, actionBusy, activeJobs,
    refreshMetadata, libraryCreated, scanLibrary, deleteLibrary, jobAction, loadSettings, startJobPolling, resetLibrary,
  }
}
