<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { enqueueComicImage, type ComicImageTicket } from '../../features/comics/comic-image-queue'
import type { ComicPage } from '../../features/comics/types'

/** 漫画单页显示所需数据。 */
interface Props {
  /** 当前漫画页及其同源图片地址。 */
  page: ComicPage
  /** 全书总页数，页码仍按全书序号显示。 */
  total: number
  /** 显式当前页立即排队并优先读取。 */
  eager: boolean
}

const props = defineProps<Props>()
const emit = defineEmits<{ loaded: []; failed: [] }>()
/** 当前实际显示的图片节点。 */
const image = ref<HTMLImageElement | null>(null)
/** 只有当前节点真实加载成功才撤销连续阅读占位。 */
const imageLoaded = ref<boolean>(false)
/** 重试目录返回新页面对象时替换节点，旧活跃请求独立完成。 */
const imageRevision = ref<number>(0)
/** 近屏预读距离，避免300页分组同时启动原生请求。 */
const preloadMargin: string = '600px 0px'
/** 当前节点的近屏观察器，卸载或重试时必须断开。 */
let observer: IntersectionObserver | null = null
/** 每个当前图片节点只允许排队一次。 */
let ticket: ComicImageTicket | null = null
/** 节点替换期间禁止把新页面请求绑定到旧图片节点。 */
let ready: boolean = false
/** 卸载后拒绝异步节点重建和迟到的业务回调。 */
let mounted: boolean = false
/** 多次快速重试时只允许最后一次初始化新节点。 */
let revision: number = 0

/** 将近屏页或显式目标页交给共享单槽队列。 */
function requestImage(): void {
  if (!ready || !mounted || ticket !== null || image.value === null) return
  ticket = enqueueComicImage({ image: image.value, url: props.page.url, eager: props.eager, loaded: pageLoaded, failed: pageFailed })
}

/** 当前节点实际加载成功后解除占位，并让父阅读器重新对齐目标页。 */
function pageLoaded(): void {
  if (!mounted || !ready) return
  imageLoaded.value = true
  emit('loaded')
}

/** 将当前节点真实读取失败交给父阅读器的中文错误与重试入口。 */
function pageFailed(): void {
  if (!mounted || !ready) return
  console.warn('漫画页面读取失败，可在阅读器中重试')
  emit('failed')
}

/** 在真实阅读滚动容器中观察近屏图片，显式目标不等待观察回调。 */
function observeImage(): void {
  if (!mounted || image.value === null) return
  ready = true
  observer = new IntersectionObserver((entries: IntersectionObserverEntry[]): void => {
    if (entries.some((entry: IntersectionObserverEntry): boolean => entry.isIntersecting)) {
      observer?.disconnect()
      observer = null
      requestImage()
    }
  }, { root: image.value.closest('.reader-body'), rootMargin: preloadMargin })
  observer.observe(image.value)
  if (props.eager) requestImage()
}

/** 停止观察和排队，活跃请求由共享队列等待实际完成后清理。 */
function releaseImage(): void {
  ready = false
  observer?.disconnect()
  observer = null
  ticket?.cancel()
  ticket = null
}

/** 目录重试创建独立图片节点，避免用新 src 中断旧活跃请求并误释放槽位。 */
async function resetImage(): Promise<void> {
  const currentRevision: number = ++revision
  releaseImage()
  imageLoaded.value = false
  imageRevision.value++
  await nextTick()
  if (mounted && currentRevision === revision) observeImage()
}

watch((): ComicPage => props.page, (): void => { void resetImage() })
watch((): boolean => props.eager, (eager: boolean): void => {
  ticket?.setPriority(eager)
  if (eager) requestImage()
})
onMounted((): void => { mounted = true; observeImage() })
onBeforeUnmount((): void => { mounted = false; revision++; releaseImage() })
</script>

<template>
  <div class="comic-page-image">
    <img :key="imageRevision" ref="image" :class="{ 'comic-image-loaded': imageLoaded }" :alt="`第 ${page.index + 1} 页：${page.name}`" loading="lazy" decoding="async" />
    <span class="comic-page-number" aria-hidden="true">{{ page.index + 1 }} / {{ total }}</span>
  </div>
</template>
