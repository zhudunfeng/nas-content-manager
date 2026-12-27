/** JMComic 搜索结果仅包含可展示的漫画信息。 */
export interface CollectionJMComicItem {
  /** 正整数字符串漫画编号。 */ albumId: string
  /** 纯文本标题。 */ title: string
  /** 有界纯文本标签。 */ tags: string[]
}
/** API 客户端实际支持的固定漫画排序。 */
export type CollectionJMComicOrder = 'mr' | 'mv' | 'mp' | 'tf'
/** API 客户端实际支持的固定搜索时间范围。 */
export type CollectionJMComicTime = 'a' | 't' | 'w' | 'm'
/** 只含编号、标题及页数的章节元信息。 */
export interface CollectionJMComicChapter {
  /** 规范正整数章节编号。 */ id: string
  /** 作为纯文本展示的章节标题。 */ title: string
  /** 章节元信息声明的图片数。 */ pageCount: number
}
/** 预览中已绑定的漫画章节选择。 */
export interface CollectionJMComicPreview {
  /** 规范漫画编号。 */ albumId: string
  /** 当前选中章节的总页数。 */ pageCount: number
  /** 与完整目录不同时提供的来源全本页数标注，不替代本次冻结目录。 */ reportedPageCount?: number
  /** 按上游顺序排列的完整章节目录。 */ chapters: CollectionJMComicChapter[]
  /** 本次预览绑定的有序章节编号。 */ selectedChapterIds: string[]
  /** 选中页数超过当前单任务预算，必须减少章节后重新预览。 */ overBudget?: boolean
  /** 本次预览及任务实际生效的页面上限。 */ maxPages?: number
}
/** 获取阶段的真实图片计数，不能代表发布或入库进度。 */
export interface CollectionJMComicProgress {
  /** 已通过图片校验的页数。 */ completedPages: number
  /** 本次选中章节的总页数。 */ totalPages: number
  /** 已校验页面的累计字节数，含安全复用页。 */ bytes: number
  /** 从已校验恢复记录复用的页数。 */ reusedPages: number
}

/** JMComic 每次只返回当前页，不在浏览器无限积累结果。 */
export interface CollectionJMComicPage {
  /** 本次实际查询。 */ query: string
  /** 一开始的页码。 */ page: number
  /** 上游已知结果总数。 */ total: number
  /** 上游提供的总页数；旧执行端缺省或返回零时视为未知。 */ totalPages?: number
  /** 是否可继续翻页。 */ hasNext: boolean
  /** 当前页漫画清单。 */ items: CollectionJMComicItem[]
}
/** 按需读取的预览封面，不包含上游地址。 */
export interface CollectionJMComicCover {
  /** 固定 JPEG 的标准 Base64，解码后最大 192 KiB。 */ jpeg: string
}

/** 单个漫画来源的完整目标地址和自动发现策略。 */
export interface JMComicAddresses {
  /** API 候选主机，支持主机端口，每组最多8个。 */ apiDomains: string[]
  /** 图片候选主机，每组最多8个。 */ imageDomains: string[]
  /** 网页候选主机，空列表使用跳转入口发现。 */ htmlDomains: string[]
  /** 获取最新 API 域名的完整 HTTPS 入口。 */ domainServerUrls: string[]
  /** 网页域名发现的完整 HTTPS 跳转入口。 */ redirectUrl: string
  /** 网页地址发布页的完整 HTTPS 入口。 */ publicationUrl: string
  /** 是否从配置入口更新 API 候选域名。 */ autoUpdateApi: boolean
  /** 是否接纳 API 设置响应中的最新图床。 */ autoUpdateImages: boolean
}
/** 最近一次通过执行端实际观察到的漫画地址，不替代保存配置。 */
export interface JMComicAddressStatus {
  /** 该次客户端实际使用的地址和策略快照。 */ addresses: JMComicAddresses
  /** 服务端记录此次观察的时间。 */ updatedAt: string
}
