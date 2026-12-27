import type { ViewName } from './types'

export interface Navigation {
  /** 页面标识。 */
  id: ViewName
  /** 显示名称。 */
  label: string
  /** 线性图标。 */
  icon: string
}

/** 桌面浏览入口，阅读页聚合漫画和小说的个人进度。 */
export const primaryNav: Navigation[] = [
  { id: 'home', label: '首页', icon: 'home' },
  { id: 'video', label: '视频', icon: 'video' },
  { id: 'reading', label: '阅读', icon: 'book' },
  { id: 'comic', label: '漫画', icon: 'comic' },
  { id: 'novel', label: '小说', icon: 'novel' },
  { id: 'image', label: '图片', icon: 'image' },
  { id: 'music', label: '音乐', icon: 'music' },
  { id: 'favorites', label: '我的收藏', icon: 'heart' },
  { id: 'albums', label: '我的合集', icon: 'albums' },
]

/** 管理员日常获取及处理任务的入口。 */
export const acquisitionNav: Navigation[] = [
  { id: 'content-tasks', label: '内容任务', icon: 'jobs' },
  { id: 'collection', label: '资源收集', icon: 'collection' },
  { id: 'downloads', label: '下载中心', icon: 'download' },
  { id: 'attention', label: '需要处理', icon: 'warning' },
  { id: 'auto-import', label: '自动入库', icon: 'folder' },
]

/** 媒体库、后台索引、配置和运维诊断统一归入系统管理。 */
export const systemNav: Navigation[] = [
  { id: 'libraries', label: '媒体库', icon: 'folder' },
  { id: 'recycle-bin', label: '回收站', icon: 'trash' },
  { id: 'jobs', label: '后台任务', icon: 'jobs' },
  { id: 'capabilities', label: '能力设置', icon: 'settings' },
  { id: 'monitor', label: '服务监控', icon: 'monitor' },
  { id: 'logs', label: '服务日志', icon: 'logs' },
]
const adminNavigation: Navigation[] = [...acquisitionNav, ...systemNav]
const allNavigation: Navigation[] = [
  ...primaryNav,
  ...adminNavigation,
  { id: 'settings', label: '设置', icon: 'settings' },
]

/** 手机底栏按角色提供四个入口，其余页面放在更多导航中。 */
export function mobileNavigation(admin: boolean): Navigation[] {
  const ids: ViewName[] = ['home', 'video', 'reading', admin ? 'content-tasks' : 'image']
  return allNavigation.filter((entry: Navigation): boolean => ids.includes(entry.id))
}

export const descriptions: Record<ViewName, string> = {
  home: '喜欢的影像、音乐与文字，都在这里。',
  video: '把好故事，留给属于自己的时间。',
  reading: '继续阅读，并浏览你的漫画与小说。',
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
  return admin || !adminNavigation.some((entry: Navigation): boolean => entry.id === target)
}

/** 判断当前页面是否使用共享的媒体目录。 */
export function isCatalogView(view: ViewName): boolean {
  return view !== 'albums' && primaryNav.some((entry: Navigation): boolean => entry.id === view)
}

/** 读取已注册的哈希页面，保留页内锚点。 */
export function hashView(hash: string): ViewName | undefined {
  return allNavigation.find((entry: Navigation): boolean => `#${entry.id}` === hash)?.id
}

/** 解析当前页面的导航标题。 */
export function viewLabel(view: ViewName): string {
  return allNavigation.find((entry: Navigation): boolean => entry.id === view)?.label || '内容库'
}
