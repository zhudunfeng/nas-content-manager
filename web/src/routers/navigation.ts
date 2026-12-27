import type { ViewName } from './types'

export interface Navigation {
  /** 页面标识。 */
  id: ViewName
  /** 显示名称。 */
  label: string
  /** 线性图标。 */
  icon: string
}

export const primaryNav: Navigation[] = [
  { id: 'home', label: '首页', icon: 'home' },
  { id: 'video', label: '视频', icon: 'video' },
  { id: 'music', label: '音乐', icon: 'music' },
  { id: 'image', label: '图片', icon: 'image' },
  { id: 'comic', label: '漫画', icon: 'comic' },
  { id: 'novel', label: '小说', icon: 'novel' },
]

/** 手机底栏保留四个常用入口，其余通过原生对话框访问。 */
export const mobileNav: Navigation[] = primaryNav.filter((entry: Navigation): boolean =>
  ['home', 'video', 'music', 'image'].includes(entry.id)
)

export const secondaryNav: Navigation[] = [
  { id: 'favorites', label: '我的收藏', icon: 'heart' },
  { id: 'albums', label: '我的合集', icon: 'albums' },
  { id: 'libraries', label: '媒体库', icon: 'folder' },
  { id: 'recycle-bin', label: '回收站', icon: 'trash' },
  { id: 'collection', label: '资源收集', icon: 'collection' },
  { id: 'downloads', label: '下载中心', icon: 'download' },
  { id: 'content-tasks', label: '内容任务', icon: 'jobs' },
  { id: 'attention', label: '需要处理', icon: 'warning' },
  { id: 'auto-import', label: '自动入库', icon: 'folder' },
  { id: 'capabilities', label: '能力设置', icon: 'settings' },
  { id: 'monitor', label: '服务监控', icon: 'monitor' },
  { id: 'logs', label: '服务日志', icon: 'logs' },
  { id: 'jobs', label: '后台任务', icon: 'jobs' },
]
const allNavigation: Navigation[] = [
  ...primaryNav,
  ...secondaryNav,
  { id: 'settings', label: '设置', icon: 'settings' },
]

export const descriptions: Record<ViewName, string> = {
  home: '喜欢的影像、音乐与文字，都在这里。',
  video: '把好故事，留给属于自己的时间。',
  image: '那些值得留下的日常，随时重温。',
  comic: '翻开下一页，走进另一个世界。',
  novel: '让文字慢下来，让阅读继续。',
  music: '让熟悉的旋律，陪伴此刻的日常。',
  favorites: '不必再找，喜欢的都收在这里。',
  albums: '把相关的漫画、视频与图片，按自己的习惯放在一起。',
  libraries: '连接你的内容目录，其余交给栖库。',
  collection: '发现、获取与入库，让每一份喜欢都有来处。',
  downloads: '从下载到收藏，让喜欢的内容有序归位。',
  'content-tasks': '查看获取与入库进度，处理问题，打开已入库的内容。',
  jobs: '索引与封面在后台处理，浏览不必等待。',
  settings: '你的内容空间，由你掌握。',
  capabilities: '一次配置，查看实际能力与生效状态。',
  monitor: '服务是否就绪、空间还剩多少，在这里一眼看清。',
  logs: '把近期运行记录汇集在一起，沿着请求找到问题。',
  attention: '将阻塞、确认和恢复，放在同一个入口。',
  'auto-import': '完成目录持续观察，成品核验后自动归位。',
  'recycle-bin': '在保留期内恢复文件，或清空回收站以释放空间。',
}

/** 判断已认证角色是否可以进入指定页面。 */
export function canNavigate(target: ViewName, admin: boolean): boolean {
  return (
    admin ||
    !secondaryNav.some(
      (entry: Navigation): boolean => entry.id === target && entry.id !== 'favorites' && entry.id !== 'albums'
    )
  )
}

/** 判断当前页面是否使用共享的媒体目录。 */
export function isCatalogView(view: ViewName): boolean {
  return primaryNav.some((entry: Navigation): boolean => entry.id === view) || view === 'favorites'
}

/** 读取已注册的哈希页面，保留页内锚点。 */
export function hashView(hash: string): ViewName | undefined {
  return allNavigation.find((entry: Navigation): boolean => `#${entry.id}` === hash)?.id
}

/** 解析当前页面的导航标题。 */
export function viewLabel(view: ViewName): string {
  return allNavigation.find((entry: Navigation): boolean => entry.id === view)?.label || '内容库'
}
