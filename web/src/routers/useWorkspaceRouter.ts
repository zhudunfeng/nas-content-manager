import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Ref } from 'vue'
import { canNavigate, hashView, isCatalogView } from './navigation'
import type { AttentionAction } from '../features/automation/automation'
import type { User } from '../features/account/types'
import type { DownloadDetailMode } from '../features/downloads/types'
import type { ViewName } from './types'

/** 管理现有 Hash 路由和跨页面实体定位。 */
export function useWorkspaceRouter(user: Readonly<Ref<User | null>>, resetFilters: (target: ViewName) => void) {
  const view = ref<ViewName>('home')
  const requestedDownloadId = ref<string>('')
  const requestedDownloadMode = ref<DownloadDetailMode>('details')
  const requestedCollectionTaskId = ref<string>('')
  const requestedCollectionItems = ref<boolean>(false)
  const requestedSourceId = ref<string>('')
  const requestedMappingId = ref<string>('')
  const showMoreNavigation = ref<boolean>(false)

  const isContentView = computed<boolean>((): boolean => isCatalogView(view.value))
  const isAdmin = computed<boolean>((): boolean => user.value?.role === 'admin')

  /** 在会话初始化后重新验证当前路由权限。 */
  function enforcePermissions(): void {
    if (!canNavigate(view.value, isAdmin.value)) navigate('home')
  }

  /** 保持导航与 URL 哈希一致，支持浏览器前进后退。 */
  function navigate(target: ViewName): void {
    showMoreNavigation.value = false
    if (!canNavigate(target, isAdmin.value)) target = 'home'
    if (target === view.value) {
      if (location.hash !== `#${target}`) history.replaceState(history.state, '', `#${target}`)
      return
    }
    view.value = target
    resetFilters(target)
    location.hash = target
    window.scrollTo({ top: 0 })
  }

  /** 从收集任务定位到原 BT 详情，文件选择继续使用下载中心。 */
  function openCollectionDownload(id: string = '', mode: DownloadDetailMode = 'details'): void {
    if (!isAdmin.value) return
    requestedDownloadId.value = id
    requestedDownloadMode.value = mode
    navigate('downloads')
  }

  /** 从任务汇总定位原收集记录，操作修订仍由详情读取。 */
  function openCollectionTask(id: string, showItems: boolean = false): void {
    if (!isAdmin.value) return
    requestedCollectionTaskId.value = id
    requestedCollectionItems.value = showItems
    requestedSourceId.value = ''
    navigate('collection')
  }

  /** 需要处理记录只导航到原业务实体，后续操作仍使用实时版本。 */
  function openAttentionAction(action: AttentionAction): void {
    if (!isAdmin.value) return
    if (action.kind === 'download') { openCollectionDownload(action.entityId); return }
    if (action.kind === 'collection') { openCollectionTask(action.entityId); return }
    if (action.kind === 'source') { requestedSourceId.value = action.entityId; navigate('collection'); return }
    if (action.kind === 'mapping') { requestedMappingId.value = action.entityId; navigate('auto-import'); return }
    if (action.kind === 'capabilities') { navigate('capabilities'); return }
    navigate('jobs')
  }

  /** 从浏览器历史恢复有效页面。 */
  function restoreHash(): void {
    const target: ViewName | undefined = hashView(location.hash)
    if (!target) return
    showMoreNavigation.value = false
    if (user.value && !canNavigate(target, isAdmin.value)) {
      view.value = 'home'
      resetFilters('home')
      history.replaceState(history.state, '', '#home')
      return
    }
    if (target !== view.value) resetFilters(target)
    view.value = target
  }

  /** 清空跨页面定位和会话私有的导航状态。 */
  function resetNavigation(): void {
    showMoreNavigation.value = false
    requestedDownloadId.value = ''
    requestedDownloadMode.value = 'details'
    requestedCollectionTaskId.value = ''
    requestedCollectionItems.value = false
    requestedSourceId.value = ''
    requestedMappingId.value = ''
    view.value = 'home'
  }

  onMounted((): void => {
    restoreHash()
    window.addEventListener('hashchange', restoreHash)
  })
  onBeforeUnmount((): void => window.removeEventListener('hashchange', restoreHash))

  return {
    view, isContentView, isAdmin, requestedDownloadId, requestedDownloadMode, requestedCollectionTaskId, requestedCollectionItems, requestedSourceId,
    requestedMappingId, showMoreNavigation, navigate, enforcePermissions, openCollectionDownload, openCollectionTask,
    openAttentionAction, resetNavigation,
  }
}
