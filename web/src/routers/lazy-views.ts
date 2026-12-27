import { defineAsyncComponent } from 'vue'

// 下载中心仅在进入页面时加载，基础媒体库保持轻量。
export const DownloadsView = defineAsyncComponent(
  (): Promise<typeof import('../views/downloads/DownloadsView.vue')> => import('../views/downloads/DownloadsView.vue')
)
// 资源收集中心按需加载，保持普通媒体浏览的初始包轻量。
export const CollectionView = defineAsyncComponent(
  (): Promise<typeof import('../views/collection/CollectionView.vue')> => import('../views/collection/CollectionView.vue')
)
// 自动化管理按需加载，普通浏览不拉取管理状态。
export const CapabilitiesView = defineAsyncComponent(
  (): Promise<typeof import('../views/automation/CapabilitiesView.vue')> =>
    import('../views/automation/CapabilitiesView.vue')
)
/** 服务监控仅在管理员访问时加载，避免媒体首页产生额外探测。 */
export const ServiceMonitorView = defineAsyncComponent(
  (): Promise<typeof import('../views/maintenance/ServiceMonitorView.vue')> =>
    import('../views/maintenance/ServiceMonitorView.vue')
)
/** 服务日志只在管理员查询时加载，普通媒体浏览不读取日志。 */
export const ServiceLogsView = defineAsyncComponent(
  (): Promise<typeof import('../views/maintenance/ServiceLogsView.vue')> =>
    import('../views/maintenance/ServiceLogsView.vue')
)
export const AttentionView = defineAsyncComponent(
  (): Promise<typeof import('../views/automation/AttentionView.vue')> => import('../views/automation/AttentionView.vue')
)
/** 内容任务和首页管理员摘要共享一个按需加载的视图。 */
export const ContentTasksView = defineAsyncComponent(
  (): Promise<typeof import('../views/content-tasks/ContentTasksView.vue')> => import('../views/content-tasks/ContentTasksView.vue')
)
export const AutoImportView = defineAsyncComponent(
  (): Promise<typeof import('../views/automation/AutoImportView.vue')> => import('../views/automation/AutoImportView.vue')
)
// 回收站只在管理员打开管理入口时加载，不影响常规媒体浏览。
export const RecycleBinView = defineAsyncComponent(
  (): Promise<typeof import('../views/recycle/RecycleBinView.vue')> => import('../views/recycle/RecycleBinView.vue')
)
// 个人合集页面与详情选择器按需加载，普通媒体列表不提前读取合集。
export const AlbumsView = defineAsyncComponent(
  (): Promise<typeof import('../views/albums/AlbumsView.vue')> => import('../views/albums/AlbumsView.vue')
)
