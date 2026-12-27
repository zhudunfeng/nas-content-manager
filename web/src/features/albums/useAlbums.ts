import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import type { AlbumType, MediaAlbum } from './types'
import type { ItemPage } from '../catalog/types'
import type { Item } from '../../types/media'
import { uncertainAlbumWrite, validAlbumName } from './albums'
import { typeLabels } from '../../utils/format'

/** 管理个人合集的成员、编辑请求与账号切换清理。 */
export function useAlbums(refreshKey: () => number, openDetails: (item: Item, context: Item[]) => void) {
  /** 合集仅使用一个原生弹窗，模式切换不叠加弹窗。 */
  type DialogMode = 'create' | 'rename' | 'delete' | 'add' | null
  const type = ref<AlbumType>('comic')
  const albums = ref<MediaAlbum[]>([])
  const activeID = ref<number | null>(null)
  const activeAlbum = computed<MediaAlbum | null>((): MediaAlbum | null => albums.value.find((album: MediaAlbum): boolean => album.id === activeID.value) || null)
  const loading = ref<boolean>(false)
  const listError = ref<string>('')
  const members = ref<Item[]>([])
  const memberTotal = ref<number>(0)
  const memberPage = ref<number>(1)
  const memberLoading = ref<boolean>(false)
  const memberError = ref<string>('')
  const dialog = ref<DialogMode>(null)
  const target = ref<MediaAlbum | null>(null)
  const name = ref<string>('')
  const dialogError = ref<string>('')
  const requiresRead = ref<boolean>(false)
  const busy = ref<boolean>(false)
  const feedback = ref<string>('')
  const candidates = ref<Item[]>([])
  const candidateSearch = ref<string>('')
  const appliedSearch = ref<string>('')
  const candidatePage = ref<number>(1)
  const candidateTotal = ref<number>(0)
  const candidateLoading = ref<boolean>(false)
  const candidateError = ref<string>('')
  const addedIDs = ref<Set<number>>(new Set<number>())
  const failedCovers = ref<Set<number>>(new Set<number>())
  const safeCancel = ref<HTMLButtonElement | null>(null)
  const generation: number = sessionGeneration()
  /** 成员每页最多展示 24 项，复用后端有界分页。 */
  const pageSize: number = 24
  /** 添加弹窗每页展示 12 项，避免长列表吞没对话框。 */
  const candidateSize: number = 12
  const dialogTitle = computed<string>((): string => dialog.value === 'create' ? `新建${typeLabels[type.value]}合集` : dialog.value === 'rename' ? '重命名合集' : dialog.value === 'delete' ? '删除合集' : `添加${typeLabels[type.value]}到合集`)
  let listRequest: AbortController | null = null
  let memberRequest: AbortController | null = null
  let candidateRequest: AbortController | null = null
  let writeRequest: AbortController | null = null
  let disposed: boolean = false

  /** 过滤旧账号、旧查询与卸载后的异步结果。 */
  function canApply(request: AbortController): boolean {
    return !disposed && !request.signal.aborted && generation === sessionGeneration()
  }

  /** 离开合集时取消正在读取的成员页并清空该合集的视图状态。 */
  function resetMembers(): void {
    memberRequest?.abort()
    memberRequest = null
    activeID.value = null
    members.value = []
    memberTotal.value = 0
    memberPage.value = 1
    memberLoading.value = false
    memberError.value = ''
    addedIDs.value = new Set<number>()
  }

  /** 读取当前类型的个人合集，保留已打开合集并校对最新修订。 */
  async function refreshAlbums(): Promise<boolean> {
    if (disposed || generation !== sessionGeneration()) return false
    listRequest?.abort()
    const request: AbortController = new AbortController()
    listRequest = request
    loading.value = true
    listError.value = ''
    try {
      const result = await api<{ albums: MediaAlbum[] }>(`/albums?type=${type.value}`, 'GET', undefined, request.signal)
      if (!canApply(request) || listRequest !== request) return false
      albums.value = result.albums
      failedCovers.value = new Set<number>()
      if (activeID.value !== null && !activeAlbum.value) resetMembers()
      return true
    } catch (error: unknown) {
      if (!isAbort(error) && canApply(request) && listRequest === request) listError.value = errorMessage(error)
      return false
    } finally {
      if (canApply(request) && listRequest === request) { loading.value = false; listRequest = null }
    }
  }

  /** 合集成员直接复用既有媒体分页和个人状态，不另建阅读模型。 */
  async function refreshMembers(): Promise<void> {
    if (disposed || generation !== sessionGeneration() || !activeAlbum.value) return
    memberRequest?.abort()
    const request: AbortController = new AbortController()
    const albumID: number = activeAlbum.value.id
    memberRequest = request
    memberLoading.value = true
    memberError.value = ''
    try {
      const query: URLSearchParams = new URLSearchParams({ albumId: String(albumID), page: String(memberPage.value), pageSize: String(pageSize), sort: 'title' })
      const result: ItemPage = await api<ItemPage>(`/items?${query}`, 'GET', undefined, request.signal)
      if (!canApply(request) || memberRequest !== request || activeID.value !== albumID) return
      if (result.total > 0 && (memberPage.value - 1) * pageSize >= result.total) {
        memberPage.value = Math.max(1, Math.ceil(result.total / pageSize))
        await refreshMembers()
        return
      }
      members.value = result.items
      memberTotal.value = result.total
      for (const item of result.items) addedIDs.value.add(item.id)
    } catch (error: unknown) {
      if (!isAbort(error) && canApply(request) && memberRequest === request) memberError.value = errorMessage(error)
    } finally {
      if (canApply(request) && memberRequest === request) { memberLoading.value = false; memberRequest = null }
    }
  }

  /** 内容或阅读进度变化后重新读取合集中仍有权限访问的成员。 */
  async function refresh(): Promise<void> {
    // 已选合集的成员读取独立校验所有权与媒体权限，可以先于合集摘要呈现。
    await Promise.all([refreshAlbums(), refreshMembers()])
  }

  /** 切换类型时取消旧查询，避免把其他类型成员显示到新合集页。 */
  function selectType(next: AlbumType): void {
    if (busy.value || next === type.value) return
    resetMembers()
    candidateRequest?.abort()
    type.value = next
    feedback.value = ''
    void refreshAlbums()
  }

  /** 打开合集并从第一页读取内容。 */
  function openAlbum(album: MediaAlbum): void {
    resetMembers()
    activeID.value = album.id
    feedback.value = ''
    void refreshMembers()
  }

  /** 从合集内容返回同类型合集列表。 */
  function backToAlbums(): void {
    resetMembers()
    void refreshAlbums()
  }

  /** 翻页时只更新对应列表，保留合集上下文。 */
  function changeMemberPage(delta: number): void {
    memberPage.value += delta
    void refreshMembers()
  }

  /** 在单一原生弹窗中准备创建、改名、删除或加入内容流程。 */
  async function showDialog(mode: Exclude<DialogMode, null>, album: MediaAlbum | null = null): Promise<void> {
    target.value = album ? { ...album } : null
    name.value = mode === 'rename' ? album?.name || '' : ''
    dialogError.value = ''
    requiresRead.value = false
    feedback.value = ''
    dialog.value = mode
    if (mode === 'add') {
      candidateSearch.value = ''
      appliedSearch.value = ''
      candidatePage.value = 1
      addedIDs.value = new Set<number>(members.value.map((item: Item): number => item.id))
      void refreshCandidates()
    }
    await nextTick()
    if (mode === 'delete') safeCancel.value?.focus()
  }

  /** 完成请求前保持弹窗，关闭时取消候选读取并释放表单。 */
  function closeDialog(): void {
    if (busy.value) return
    candidateRequest?.abort()
    dialog.value = null
    target.value = null
    candidates.value = []
    candidateError.value = ''
    candidateLoading.value = false
    candidateSearch.value = ''
    name.value = ''
    requiresRead.value = false
    dialogError.value = ''
  }

  /** 创建和改名保留原修订，不自动重放未知结果的写入。 */
  async function saveAlbum(): Promise<void> {
    if (busy.value || requiresRead.value || !['create', 'rename'].includes(dialog.value || '')) return
    if (!validAlbumName(name.value)) { dialogError.value = '合集名称需要 1 至 80 个字符。'; return }
    const editing: MediaAlbum | null = target.value
    const creating: boolean = dialog.value === 'create'
    const request: AbortController = new AbortController()
    writeRequest = request
    busy.value = true
    dialogError.value = ''
    try {
      const result = await api<{ album: MediaAlbum }>(creating ? '/albums' : `/albums/${editing?.id}`, creating ? 'POST' : 'PATCH', creating ? { name: name.value.trim(), type: type.value } : { name: name.value.trim(), revision: editing?.revision }, request.signal)
      if (!canApply(request)) return
      feedback.value = creating ? `已创建“${result.album.name}”，可以打开后添加内容。` : '合集名称已更新。'
      console.info(creating ? '个人合集已创建' : '个人合集已重命名')
      busy.value = false
      closeDialog()
      await refresh()
    } catch (error: unknown) {
      if (isAbort(error) || !canApply(request)) return
      const conflict: boolean = error instanceof ApiError && error.status === 409
      requiresRead.value = conflict || uncertainAlbumWrite(error)
      dialogError.value = requiresRead.value ? conflict ? '合集已被修改或达到数量上限，请读取最新合集后核对。' : '保存结果尚未确认，请读取最新合集后核对，避免重复创建或覆盖修改。' : errorMessage(error)
    } finally {
      if (canApply(request) && writeRequest === request) { busy.value = false; writeRequest = null }
    }
  }

  /** 删除只移除合集和成员关系，原媒体文件不受影响。 */
  async function deleteAlbum(): Promise<void> {
    if (busy.value || requiresRead.value || !target.value) return
    const albumID: number = target.value.id
    const request: AbortController = new AbortController()
    writeRequest = request
    busy.value = true
    dialogError.value = ''
    try {
      await api(`/albums/${albumID}`, 'DELETE', undefined, request.signal)
      if (!canApply(request)) return
      if (activeID.value === albumID) resetMembers()
      albums.value = albums.value.filter((album: MediaAlbum): boolean => album.id !== albumID)
      feedback.value = '合集已删除，原内容仍保留在媒体库。'
      console.info('个人合集已删除，原媒体保留')
      busy.value = false
      closeDialog()
      await refreshAlbums()
    } catch (error: unknown) {
      if (isAbort(error) || !canApply(request)) return
      requiresRead.value = true
      dialogError.value = uncertainAlbumWrite(error) ? '删除结果尚未确认，请读取最新合集后核对。' : errorMessage(error)
    } finally {
      if (canApply(request) && writeRequest === request) { busy.value = false; writeRequest = null }
    }
  }

  /** 发生冲突或未知结果后只读校对，不隐式补发原写入。 */
  async function reconcile(): Promise<void> {
    if (busy.value || loading.value) return
    if (!await refreshAlbums()) { dialogError.value = listError.value; return }
    await refreshMembers()
    if (disposed || generation !== sessionGeneration()) return
    if (dialog.value === 'add') {
      requiresRead.value = false
      dialogError.value = '已读取最新内容。再次加入同一内容不会重复添加。'
      await refreshCandidates()
    } else {
      closeDialog()
      feedback.value = '已读取最新合集，请核对列表后再决定是否操作。'
    }
  }

  /** 分页搜索本类型的授权媒体；重复加入由服务端幂等处理。 */
  async function refreshCandidates(): Promise<void> {
    candidateRequest?.abort()
    if (dialog.value !== 'add' || !target.value) return
    const request: AbortController = new AbortController()
    candidateRequest = request
    candidateLoading.value = true
    candidateError.value = ''
    try {
      const query: URLSearchParams = new URLSearchParams({ type: target.value.type, page: String(candidatePage.value), pageSize: String(candidateSize), sort: 'title' })
      if (appliedSearch.value) query.set('q', appliedSearch.value)
      const result: ItemPage = await api<ItemPage>(`/items?${query}`, 'GET', undefined, request.signal)
      if (!canApply(request) || candidateRequest !== request || dialog.value !== 'add') return
      candidates.value = result.items
      candidateTotal.value = result.total
    } catch (error: unknown) {
      if (!isAbort(error) && canApply(request) && candidateRequest === request) candidateError.value = errorMessage(error)
    } finally {
      if (canApply(request) && candidateRequest === request) { candidateLoading.value = false; candidateRequest = null }
    }
  }

  /** 搜索条件提交后从第一页读取，不在输入过程中写入数据。 */
  function searchCandidates(): void {
    candidatePage.value = 1
    appliedSearch.value = candidateSearch.value.trim()
    void refreshCandidates()
  }

  /** 候选页切换保持同一合集，不在前端累积无限列表。 */
  function changeCandidatePage(delta: number): void {
    candidatePage.value += delta
    void refreshCandidates()
  }

  /** 添加已有内容并重读统计，任何时候都不复制或移动原文件。 */
  async function addItem(item: Item): Promise<void> {
    if (busy.value || requiresRead.value || !target.value) return
    const request: AbortController = new AbortController()
    const albumID: number = target.value.id
    writeRequest = request
    busy.value = true
    dialogError.value = ''
    try {
      await api(`/albums/${albumID}/items/${item.id}`, 'PUT', undefined, request.signal)
      if (!canApply(request)) return
      addedIDs.value.add(item.id)
      feedback.value = `已加入“${item.title}”。`
      console.info('已有媒体已加入个人合集')
      await refresh()
    } catch (error: unknown) {
      if (isAbort(error) || !canApply(request)) return
      requiresRead.value = true
      dialogError.value = uncertainAlbumWrite(error) ? '加入结果尚未确认，请读取最新合集后核对。' : errorMessage(error)
    } finally {
      if (canApply(request)) { busy.value = false; writeRequest = null }
    }
  }

  /** 从当前合集移除关系，成员列表重新读取并修正空末页。 */
  async function removeItem(item: Item): Promise<void> {
    if (busy.value || !activeAlbum.value) return
    const request: AbortController = new AbortController()
    const albumID: number = activeAlbum.value.id
    writeRequest = request
    busy.value = true
    memberError.value = ''
    try {
      await api(`/albums/${albumID}/items/${item.id}`, 'DELETE', undefined, request.signal)
      if (!canApply(request)) return
      addedIDs.value.delete(item.id)
      feedback.value = `已移出“${item.title}”，原内容仍保留。`
      console.info('已有媒体已移出个人合集')
      await refresh()
    } catch (error: unknown) {
      if (!isAbort(error) && canApply(request)) memberError.value = uncertainAlbumWrite(error) ? '移出结果尚未确认，请刷新合集并核对列表。' : errorMessage(error)
    } finally {
      if (canApply(request)) { busy.value = false; writeRequest = null }
    }
  }

  /** 合集卡片中的收藏状态确认成功后重读，避免详情和卡片分离。 */
  async function favorite(item: Item): Promise<void> {
    if (busy.value) return
    const request: AbortController = new AbortController()
    writeRequest = request
    busy.value = true
    try {
      await api(`/items/${item.id}/favorite`, 'POST', { favorite: !item.favorite }, request.signal)
      if (!canApply(request)) return
      await refreshMembers()
    } catch (error: unknown) {
      if (!isAbort(error) && canApply(request)) memberError.value = errorMessage(error)
    } finally {
      if (canApply(request)) { busy.value = false; writeRequest = null }
    }
  }

  /** 把当前成员页交给现有详情和图片阅读器保留浏览上下文。 */
  function openItem(item: Item): void {
    openDetails(item, [...members.value])
  }

  /** 图片加载失败后使用本地类型图标，避免破损封面。 */
  function coverFailed(id: number): void {
    failedCovers.value.add(id)
  }

  /** 会话变化立即停止旧请求并清空所有个人数据。 */
  function clear(): void {
    listRequest?.abort()
    resetMembers()
    candidateRequest?.abort()
    writeRequest?.abort()
    albums.value = []
    candidates.value = []
    dialog.value = null
    target.value = null
    name.value = ''
    candidateSearch.value = ''
    feedback.value = ''
    listError.value = ''
    candidateError.value = ''
    dialogError.value = ''
  }

  watch((): number => refreshKey(), (): void => { void refresh() })
  onMounted((): void => { void refreshAlbums(); window.addEventListener('session-changing', clear) })
  onBeforeUnmount((): void => { disposed = true; clear(); window.removeEventListener('session-changing', clear) })

  return {
    type, albums, activeAlbum, loading, listError, members, memberTotal, memberPage, memberLoading, memberError,
    dialog, target, name, dialogError, requiresRead, busy, feedback, candidates, candidateSearch, appliedSearch,
    candidatePage, candidateTotal, candidateLoading, candidateError, addedIDs, failedCovers, safeCancel, pageSize,
    candidateSize, dialogTitle, refresh, selectType, openAlbum, backToAlbums, changeMemberPage, showDialog,
    closeDialog, saveAlbum, deleteAlbum, reconcile, refreshCandidates, searchCandidates, changeCandidatePage,
    addItem, removeItem, favorite, openItem, coverFailed,
  }
}
