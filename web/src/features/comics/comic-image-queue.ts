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

/** 漫画图片读取的默认并发数，优先为 NAS 的其他请求保留资源。 */
export const defaultComicImageConcurrency: number = 1
/** 漫画图片读取并发允许的最小值，始终至少能读取一张图片。 */
export const minComicImageConcurrency: number = 1
/** 漫画图片读取并发上限，避免用户设置过高并发压满 NAS。 */
export const maxComicImageConcurrency: number = 3
/** 阅读工具栏显示的有界并发档位，与最小值和上限保持一致。 */
export const comicImageConcurrencyOptions: readonly number[] = [minComicImageConcurrency, minComicImageConcurrency + 1, maxComicImageConcurrency]
/** 当前运行中的原生图片请求，动态设置只限制后续请求启动。 */
const activeImages: Set<ComicImageEntry> = new Set<ComicImageEntry>()
/** 当前漫画图片请求并发上限，由阅读器的设备偏好动态更新。 */
let comicImageConcurrency: number = defaultComicImageConcurrency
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

/** 按并发上限启动等待图片，并优先选择显式当前页。 */
function pumpImages(): void {
  pumpQueued = false
  while (activeImages.size < comicImageConcurrency && pendingImages.length > 0) {
    const priorityIndex: number = pendingImages.findIndex((entry: ComicImageEntry): boolean => entry.eager)
    const selected: ComicImageEntry | undefined = pendingImages.splice(Math.max(0, priorityIndex), 1)[0]
    if (!selected) return
    const entry: ComicImageEntry = selected
    activeImages.add(entry)
    entry.started = true

    /** 清理原生监听并按真实完成结果释放当前读取槽位。 */
    function finish(loaded: boolean): void {
      if (entry.settled) return
      entry.settled = true
      entry.image.removeEventListener('load', onLoad)
      entry.image.removeEventListener('error', onError)
      activeImages.delete(entry)
      entry.image.loading = entry.eager ? 'eager' : 'lazy'
      try {
        if (entry.cancelled) entry.image.removeAttribute('src')
        else if (loaded) entry.loaded()
        else entry.failed()
      } finally { schedulePump() }
    }

    /** 图片真实读取完成，允许队列补充一个空闲槽位。 */
    function onLoad(): void { finish(true) }

    /** 图片真实读取失败，交由当前组件显示可重试提示。 */
    function onError(): void { finish(false) }

    entry.image.addEventListener('load', onLoad, { once: true })
    entry.image.addEventListener('error', onError, { once: true })
    // 近屏门控已由组件完成；许可后强制开始读取，防止原生懒加载占槽却不发请求。
    entry.image.loading = 'eager'
    entry.image.src = entry.url
  }
}

/** 更新漫画图片请求上限并立即调度新开放的读取槽位。 */
export function setComicImageConcurrency(concurrency: number): void {
  if (!Number.isInteger(concurrency) || concurrency < minComicImageConcurrency || concurrency > maxComicImageConcurrency) return
  if (comicImageConcurrency === concurrency) return
  comicImageConcurrency = concurrency
  schedulePump()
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
