import type { CollectionUAVSite } from './types'

/** 固定站点目录用于选择、会话域名提示及搜索能力区分。 */
export interface UAVSiteDefinition {
  /** 与后端白名单一致的站点键。 */ id: CollectionUAVSite
  /** 界面展示名称。 */ label: string
  /** 上游是否提供关键词搜索。 */ searchable: boolean
  /** 可选择镜像和绑定会话的确切域名。 */ hosts: readonly string[]
  /** 单视频规范链接示例。 */ example: string
}

/** 目录对应锁定上游注册表；兼容适配器不表示真实站点当前在线。 */
export const uavSites: readonly UAVSiteDefinition[] = [
  { id: 'jable', label: 'Jable', searchable: true, hosts: ['jable.tv', 'fs1.app'], example: 'https://jable.tv/videos/abc-123/' },
  { id: 'missav', label: 'MissAV', searchable: true, hosts: ['missav.ai', 'missav.ws', 'missav123.com', 'missav.live'], example: 'https://missav.ai/abc-123' },
  { id: 'hanime1', label: 'Hanime1', searchable: true, hosts: ['hanime1.me', 'www.hanime1.me'], example: 'https://hanime1.me/watch?v=123' },
  { id: 'huangguo', label: 'Huangguo（黄果）', searchable: true, hosts: ['huangguoai.com', 'www.huangguoai.com'], example: 'https://huangguoai.com/video/42/ep-3/' },
  { id: 'supjav', label: 'SupJav', searchable: true, hosts: ['supjav.com'], example: 'https://supjav.com/123.html' },
  { id: 'jableorg', label: 'Jable.org', searchable: false, hosts: ['www.jable.org'], example: 'https://www.jable.org/123.html' },
  { id: 'thisav', label: 'ThisAV', searchable: false, hosts: ['www.thisav.org'], example: 'https://www.thisav.org/123.html' },
  { id: 'pigav', label: 'PigAV', searchable: false, hosts: ['www.pigav.org'], example: 'https://www.pigav.org/123.html' },
  { id: 'porn5f', label: 'Porn5F', searchable: false, hosts: ['www.porn5f.org'], example: 'https://www.porn5f.org/123.html' },
  { id: 'tube85', label: '85Tube', searchable: false, hosts: ['www.85tube.org'], example: 'https://www.85tube.org/123.html' },
  { id: 'porn91', label: '91Porn', searchable: false, hosts: ['www.91porn.best'], example: 'https://www.91porn.best/123.html' },
  { id: 'pornbest', label: 'PornBest', searchable: false, hosts: ['www.pornbest.org'], example: 'https://www.pornbest.org/123' },
  { id: 'javdblive', label: 'JavDB.live', searchable: false, hosts: ['www.javdb.live'], example: 'https://www.javdb.live/123.html' },
  { id: 'hanimexyz', label: 'HAnime.xyz', searchable: false, hosts: ['www.hanime.xyz'], example: 'https://www.hanime.xyz/123.html' },
  { id: 'porntw', label: 'PornTW', searchable: false, hosts: ['www.porntw.com'], example: 'https://www.porntw.com/123.html' },
  { id: 'pornjp', label: 'PornJP', searchable: false, hosts: ['www.pornjp.org'], example: 'https://www.pornjp.org/123.html' },
  { id: 'pornhk', label: 'PornHK', searchable: false, hosts: ['www.pornhk.org'], example: 'https://www.pornhk.org/123.html' },
  { id: 'pornhoho', label: 'PornHoHo', searchable: false, hosts: ['www.pornhoho.com'], example: 'https://www.pornhoho.com/123.html' },
  { id: 'pornnvr', label: 'PornNVR', searchable: false, hosts: ['www.pornnvr.me'], example: 'https://www.pornnvr.me/123.html' },
  { id: 'video01', label: 'Video01', searchable: false, hosts: ['www.video01.org'], example: 'https://www.video01.org/mp4/123' },
  { id: 'pornlulu', label: 'PornLuLu', searchable: false, hosts: ['www.pornlulu.com'], example: 'https://www.pornlulu.com/v/123' },
  { id: 'mien321', label: 'MIEN321', searchable: false, hosts: ['www.mien321.cc'], example: 'https://www.mien321.cc/index.php/vodplay/123-1-1.html' },
  { id: 'aapp11', label: 'AApp11', searchable: false, hosts: ['www.aapp11.life'], example: 'https://www.aapp11.life/index.php/vod/play/id/123/sid/1/nid/1.html' },
  { id: 'seselah', label: 'Seselah', searchable: false, hosts: ['www.seselah.com'], example: 'https://www.seselah.com/v/123/video' },
  { id: 'xjishi', label: 'XJISHI', searchable: false, hosts: ['forum.xjishi.site'], example: 'https://forum.xjishi.site/detail.html?id=123' },
]

/** 从固定目录查找已知站点；类型约束保证调用者只能提交已注册键。 */
export function uavSiteDefinition(site: CollectionUAVSite): UAVSiteDefinition {
  const definition: UAVSiteDefinition | undefined = uavSites.find((entry: UAVSiteDefinition): boolean => entry.id === site)
  if (!definition) throw new Error('视频站点不受支持')
  return definition
}
