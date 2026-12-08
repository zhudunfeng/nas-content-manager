/** 原生漫画图片的一次同源读取请求。 */
interface ComicImageRequest {
  /** 获得调度许可后才设置 src 的实际图片节点。 */
  image: HTMLImageElement
  /** 服务端提供的原始鉴权图片地址。 */
  url: string
  /** 显式当前页优先于仅接近视口的页面。 */
  eager: boolean
  /** 当前节点实际读取成功后的业务回调。 */
  loaded: () => void
  /** 当前节点实际读取失败后的业务回调。 */
  failed: () => void
}

/** 允许组件调整优先级或取消本节点尚未开始的读取。 */
export interface ComicImageTicket {
  /** 更新当前页优先级，不重启已经开始的原生请求。 */
  setPriority: (eager: boolean) => void
  /** 取消排队或屏蔽已卸载节点的迟到回调。 */
  cancel: () => void
}

/** 队列内部保存的请求生命周期。 */
interface ComicImageEntry extends ComicImageRequest {
  /** 卸载后禁止业务回调，活跃请求仍须等待原生完成事件。 */
  cancelled: boolean
  /** 已实际设置原生图片地址，不能通过卸载提前释放槽位。 */
  started: boolean
  /** load/error 只允许结算一次。 */
  settled: boolean
}

/** 同一模块只保留一个活跃图片，为服务端其他阅读操作留出槽位。 */
let activeImage: ComicImageEntry | null = null
/** 单组最多挂载1000页，每个节点至多持有一个队列条目。 */
const pendingImages: ComicImageEntry[] = []
/** 同一轮挂载先收集全部请求，再优先选择显式目标页。 */
let pumpQueued: boolean = false

/** 将调度合并到微任务，避免挂载顺序抢占当前页的优先级。 */
function schedulePump(): void {
  if (pumpQueued) return
  pumpQueued = true
  queueMicrotask(pumpImages)
}

/** 仅在前一个原生请求真正结束后启动下一张图片。 */
function pumpImages(): void {
  pumpQueued = false
  if (activeImage !== null || pendingImages.length === 0) return
  const priorityIndex: number = pendingImages.findIndex((entry: ComicImageEntry): boolean => entry.eager)
  const selected: ComicImageEntry | undefined = pendingImages.splice(Math.max(0, priorityIndex), 1)[0]
  if (!selected) return
  const entry: ComicImageEntry = selected
  activeImage = entry
  entry.started = true

  /** 清理原生监听并按真实完成结果释放唯一读取槽位。 */
  function finish(loaded: boolean): void {
    if (entry.settled) return
    entry.settled = true
    entry.image.removeEventListener('load', onLoad)
    entry.image.removeEventListener('error', onError)
    activeImage = null
    entry.image.loading = entry.eager ? 'eager' : 'lazy'
    try {
      if (entry.cancelled) entry.image.removeAttribute('src')
      else if (loaded) entry.loaded()
      else entry.failed()
    } finally { schedulePump() }
  }

  /** 图片真实读取完成，允许下一次原生读取。 */
  function onLoad(): void { finish(true) }

  /** 图片真实读取失败，交由当前组件显示可重试提示。 */
  function onError(): void { finish(false) }

  entry.image.addEventListener('load', onLoad, { once: true })
  entry.image.addEventListener('error', onError, { once: true })
  // 近屏门控已由组件完成；许可后强制开始读取，防止原生懒加载占槽却不发请求。
  entry.image.loading = 'eager'
  entry.image.src = entry.url
}

/** 为一个真实图片节点排队，不预取副本、不转换 Blob，也不重复赋值地址。 */
export function enqueueComicImage(request: ComicImageRequest): ComicImageTicket {
  const entry: ComicImageEntry = { ...request, cancelled: false, started: false, settled: false }
  pendingImages.push(entry)
  schedulePump()

  /** 当前页改变时同步队列优先级，已完成节点仅更新原生提示属性。 */
  function setPriority(eager: boolean): void {
    entry.eager = eager
    if (entry.settled && !entry.cancelled) entry.image.loading = eager ? 'eager' : 'lazy'
    schedulePump()
  }

  /** 删除未开始的请求；活跃节点保留 src，等待真实 load/error 后才清理。 */
  function cancel(): void {
    if (entry.cancelled) return
    entry.cancelled = true
    if (!entry.started) {
      const index: number = pendingImages.indexOf(entry)
      if (index >= 0) pendingImages.splice(index, 1)
      entry.image.removeAttribute('src')
    } else if (entry.settled) entry.image.removeAttribute('src')
  }

  return { setPriority, cancel }
}
