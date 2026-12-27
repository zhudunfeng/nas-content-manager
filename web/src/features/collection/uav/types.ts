/** UAV 固定搜索站点与上游仅链接兼容适配器。 */
export type CollectionUAVSite = 'jable' | 'missav' | 'hanime1' | 'huangguo' | 'supjav' | 'jableorg' | 'thisav' | 'pigav' | 'porn5f' | 'tube85' | 'porn91' | 'pornbest' | 'javdblive' | 'hanimexyz' | 'porntw' | 'pornjp' | 'pornhk' | 'pornhoho' | 'pornnvr' | 'video01' | 'pornlulu' | 'mien321' | 'aapp11' | 'seselah' | 'xjishi'
/** UAV 访问模式沿用有效浏览器会话，不表示账号密码登录。 */
export type CollectionUAVAccessMode = 'anonymous' | 'authenticated' | 'auto'
/** SupJav 命名线路，自动模式允许在候选间有界回退。 */
export type CollectionUAVRoute = 'auto' | 'EVS' | 'FST' | 'VAS' | 'LUC' | 'VOE' | 'TV' | 'ST'
/** 上游提供的画质偏好，数值表示选择不高于目标的可用画质。 */
export type CollectionUAVResolution = 'highest' | 'lowest' | '1080' | '720' | '480' | '360'
/** 浏览器只提交公开选择，认证秘密由主服务私有注入。 */
export interface CollectionUAVOptions {
  /** 匿名、使用已保存会话或自动选择。 */ accessMode?: CollectionUAVAccessMode
  /** 已审核固定站点域名，省略表示自动镜像。 */ mirror?: string
  /** SupJav 命名线路，省略表示自动。 */ route?: CollectionUAVRoute
  /** 画质偏好，省略表示最高。 */ resolution?: CollectionUAVResolution
}
/** 仅在来源保存时写入的浏览器会话，不用于任何读取响应。 */
export interface CollectionUAVAuth {
  /** 会话绑定的固定确切域名。 */ host: string
  /** 浏览器 cf_clearance 值或同名 Cookie，不能携带其他 Cookie。 */ cookie: string
  /** 获取该会话时浏览器的 User-Agent。 */ userAgent: string
}
/** UAV 只向浏览器公开选择所需的有界元数据。 */
export interface CollectionUAVItem {
  /** 当前站点内的视频编号。 */ videoId: string
  /** 纯文本视频标题。 */ title: string
  /** 上游提供的时长文本，空值表示未知。 */ duration: string
}
/** UAV 只返回当前页，不伪造上游未知总数。 */
export interface CollectionUAVPage {
  /** 本次实际选择的固定站点。 */ site: CollectionUAVSite
  /** 本次实际关键词。 */ query: string
  /** 从一开始的页码。 */ page: number
  /** 是否可继续翻页。 */ hasNext: boolean
  /** 当前页视频元数据。 */ items: CollectionUAVItem[]
}

/** UAV 视频获取进度阶段，独立于最终发布和入库状态。 */
export type CollectionUAVProgressStage = 'resolving' | 'downloading' | 'remuxing' | 'validating' | 'ready'
/** UAV 下载器提供的真实字节或分片进度快照。 */
export interface CollectionUAVProgress {
  /** 当前视频获取阶段。 */ stage: CollectionUAVProgressStage
  /** 当前候选播放线路尝试次数。 */ attempt: number
  /** 下载器已报告的字节数，不能替代任务最终产物字节。 */ downloadedBytes: number
  /** 只有下载器报告精确总量时填写，未知为零。 */ totalBytes: number
  /** 已完成的分片编号计数，未知为零。 */ completedFragments: number
  /** 下载器报告的分片总数，未知为零。 */ totalFragments: number
  /** 本次快照的UTC时间。 */ updatedAt: string
}
