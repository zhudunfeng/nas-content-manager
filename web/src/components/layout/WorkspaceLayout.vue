<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { formatSize, typeLabels } from '../../utils/format'
import { acquisitionNav, mobileNavigation, primaryNav, systemNav } from '../../routers/navigation'
import type { Navigation } from '../../routers/navigation'
import type { User } from '../../features/account/types'
import type { Stats } from '../../features/library/types'
import type { ViewName } from '../../routers/types'
import type { ContentType } from '../../types/media'
import DialogShell from '../shared/DialogShell.vue'
import Icon from '../shared/Icon.vue'

const props = defineProps<{
  /** 当前已登录用户。 */
  user: User
  /** 当前导航页面。 */
  view: ViewName
  /** 当前页面是否为内容目录。 */
  isContentView: boolean
  /** 当前主题。 */
  theme: 'dark' | 'light'
  /** 是否为管理员。 */
  isAdmin: boolean
  /** 当前活跃的扫描和衍生任务数。 */
  activeJobCount: number
  /** 各类型内容数量和存储容量。 */
  stats: Stats
  /** 当前页面标题。 */
  pageTitle: string
  /** 当前页面说明。 */
  pageDescription: string
  /** 已防抖的搜索词。 */
  debouncedSearch: string
  /** 当前视频浏览方式。 */
  videoMode: 'all' | 'series'
  /** 当前列表结果总数。 */
  total: number
  /** 媒体库信息读取错误。 */
  metadataError: string
  /** 当前页面读取错误。 */
  contentError: string
  /** 上传队列是否已挂载。 */
  uploadLoaded: boolean
  /** 上传面板是否显示。 */
  showUploads: boolean
  /** 读者模式下停用全局搜索快捷键。 */
  reading: boolean
}>()
const search = defineModel<string>('search', { required: true })
const emit = defineEmits<{
  navigate: [view: ViewName]
  logout: []
  'toggle-theme': []
  'add-library': []
  'open-uploads': []
  'refresh-view': []
  'refresh-metadata': []
  'retry-view': []
}>()
const showMoreNavigation = defineModel<boolean>('showMoreNavigation', { required: true })
const searchInput = ref<HTMLInputElement | null>(null)
const showSystemNavigation = ref<boolean>(false)
const mobileNav = computed<Navigation[]>((): Navigation[] => mobileNavigation(props.isAdmin))
const moreContentNav = computed<Navigation[]>((): Navigation[] => {
  const directViews: Set<ViewName> = new Set(mobileNav.value.map((entry: Navigation): ViewName => entry.id))
  return primaryNav.filter((entry: Navigation): boolean => !directViews.has(entry.id))
})
const activeSystemView = computed<boolean>(
  (): boolean => systemNav.some((entry: Navigation): boolean => entry.id === props.view)
)
const moreNavigationActive = computed<boolean>(
  (): boolean => !mobileNav.value.some((entry: Navigation): boolean => mobileViewActive(entry.id))
)

/** 漫画与小说作为阅读的子入口，保持手机导航的当前区域高亮。 */
function mobileViewActive(id: ViewName): boolean {
  return id === props.view || (id === 'reading' && (props.view === 'comic' || props.view === 'novel'))
}

/** 将桌面与移动导航动作交给应用路由。 */
function navigate(view: ViewName): void {
  emit('navigate', view)
}

/** 只读出可计数的媒体类型。 */
function navCount(id: ViewName): number {
  return id in typeLabels ? props.stats[id as ContentType] : 0
}

/** 提供搜索快捷键，同时保留阅读器的键盘控制。 */
function shortcut(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key === 'k' && !props.reading) {
    event.preventDefault()
    searchInput.value?.focus()
  }
}

onMounted((): void => document.addEventListener('keydown', shortcut))
onBeforeUnmount((): void => document.removeEventListener('keydown', shortcut))
watch((): ViewName => props.view, (): void => {
  if (activeSystemView.value) showSystemNavigation.value = true
}, { immediate: true })
</script>

<template>
  <div class="app-shell">
    <a href="#main-content" class="skip-link">跳转到主要内容</a>
    <aside class="sidebar">
      <button class="brand brand-button" aria-label="栖库首页" @click="navigate('home')">
        <div class="brand-mark"><Icon name="comic" :size="26" /></div>
        <span>栖库<small>QIKU</small></span>
      </button>
      <nav class="workspace-nav" aria-label="主要导航">
        <span class="nav-caption">浏览</span>
        <button
          v-for="entry in primaryNav"
          :key="entry.id"
          class="nav-item"
          :aria-label="entry.label"
          :title="entry.label"
          :class="{ active: view === entry.id }"
          :aria-current="view === entry.id ? 'page' : undefined"
          @click="navigate(entry.id)"
        >
          <Icon :name="entry.icon" /><span>{{ entry.label }}</span
          ><small v-if="navCount(entry.id)">{{ navCount(entry.id).toLocaleString() }}</small>
        </button>
      </nav>
      <nav v-if="isAdmin" class="workspace-nav workspace-nav-separated" aria-label="获取与任务">
        <span class="nav-caption">获取与任务</span>
        <button
          v-for="entry in acquisitionNav"
          :key="entry.id"
          class="nav-item"
          :aria-label="entry.label"
          :title="entry.label"
          :class="{ active: view === entry.id }"
          :aria-current="view === entry.id ? 'page' : undefined"
          @click="navigate(entry.id)"
        >
          <Icon :name="entry.icon" /><span>{{ entry.label }}</span>
        </button>
      </nav>
      <nav v-if="isAdmin" class="workspace-nav workspace-nav-separated" aria-label="系统管理">
        <button
          type="button"
          class="nav-item system-nav-toggle"
          aria-label="系统管理"
          title="系统管理"
          aria-controls="workspace-system-nav"
          :aria-expanded="showSystemNavigation"
          :class="{ active: activeSystemView && !showSystemNavigation }"
          @click="showSystemNavigation = !showSystemNavigation"
        >
          <Icon name="settings" /><span>系统管理</span><Icon class="system-nav-chevron" name="chevron" :size="14" />
        </button>
        <div v-show="showSystemNavigation" id="workspace-system-nav" class="system-nav-items">
          <button
            v-for="entry in systemNav"
            :key="entry.id"
            class="nav-item"
            :aria-label="entry.label"
            :title="entry.label"
            :class="{ active: view === entry.id }"
            :aria-current="view === entry.id ? 'page' : undefined"
            @click="navigate(entry.id)"
          >
            <Icon :name="entry.icon" /><span>{{ entry.label }}</span>
            <small v-if="entry.id === 'jobs' && activeJobCount" class="task-count">{{ activeJobCount }}</small>
          </button>
        </div>
      </nav>
      <div class="sidebar-bottom">
        <div class="local-badge">
          <Icon name="storage" />
          <div>
            <span>私有内容库</span
            ><small>{{ stats.total.toLocaleString() }} 个内容 · {{ formatSize(stats.totalSize) }}</small>
          </div>
          <span class="status-dot" />
        </div>
        <button
          class="nav-item"
          aria-label="设置"
          title="设置"
          :aria-current="view === 'settings' ? 'page' : undefined"
          :class="{ active: view === 'settings' }"
          @click="navigate('settings')"
        >
          <Icon name="settings" /><span>设置</span>
        </button>
        <div class="profile-row">
          <span class="avatar">{{ user.username.slice(0, 1).toUpperCase() }}</span>
          <div>
            <strong>{{ user.username }}</strong
            ><small>{{ isAdmin ? '空间管理员' : '只读成员' }}</small>
          </div>
          <button class="icon-button" aria-label="退出登录" @click="emit('logout')">
            <Icon name="logout" :size="18" />
          </button>
        </div>
      </div>
    </aside>
    <div class="main-column">
      <header class="topbar">
        <button class="mobile-brand" aria-label="返回首页" @click="navigate('home')">
          <Icon name="comic" :size="24" />栖库</button
        ><label class="search-field"
          ><Icon name="search" /><input
            ref="searchInput"
            v-model="search"
            aria-label="搜索内容、文件名或标签"
            placeholder="搜索内容、文件名或标签…" /><kbd>⌘ / Ctrl K</kbd
          ><button v-if="search" class="search-clear icon-button" aria-label="清除搜索" @click="search = ''">
            <Icon name="close" :size="16" /></button
        ></label>
        <div class="topbar-actions">
          <button
            class="icon-button"
            :aria-label="`切换到${theme === 'dark' ? '浅色' : '深色'}主题`"
            @click="emit('toggle-theme')"
          >
            <Icon :name="theme === 'dark' ? 'sun' : 'moon'" /></button
          ><button
            class="icon-button mobile-manage"
            :aria-label="isAdmin ? '媒体库与设置' : '账号设置'"
            @click="navigate(isAdmin && view !== 'libraries' ? 'libraries' : 'settings')"
          >
            <Icon name="settings" /></button
          ><button v-if="isAdmin" class="primary-button add-top" aria-label="添加媒体库" @click="emit('add-library')">
            <Icon name="plus" /><span>添加媒体库</span>
          </button>
        </div>
      </header>
      <main id="main-content" class="main-content" tabindex="-1">
        <div class="page-heading">
          <div>
            <h1>{{ pageTitle }}<span v-if="view === 'home' && !debouncedSearch" class="heading-dot">.</span></h1>
            <p v-if="view !== 'home' || debouncedSearch">{{ pageDescription }}</p>
          </div>
          <div class="page-heading-actions">
            <button
              v-if="isAdmin && (uploadLoaded || ['video', 'comic', 'novel', 'image', 'libraries'].includes(view))"
              class="secondary-button"
              aria-haspopup="dialog"
              :aria-expanded="showUploads"
              @click="emit('open-uploads')"
            >
              <Icon name="upload" />本地上传</button
            ><button
              v-if="['libraries', 'jobs', 'settings'].includes(view)"
              class="secondary-button"
              @click="emit('refresh-view')"
            >
              <Icon name="refresh" />刷新</button
            ><span
              v-else-if="isContentView && view !== 'reading' && stats.total && (view !== 'video' || videoMode === 'all')"
              class="collection-count"
              >{{ total.toLocaleString() }} {{ view === 'comic' ? '部漫画' : '个内容' }}</span
            >
          </div>
        </div>
        <div v-if="isAdmin && activeJobCount && view !== 'jobs'" class="scan-banner" role="status">
          <span class="loader" /><span
            >{{ activeJobCount }} 个后台任务正在处理<span class="desktop-only"> · 新内容会陆续出现在媒体库</span></span
          ><button class="text-button" @click="navigate('jobs')">查看任务<Icon name="chevron" :size="16" /></button>
        </div>
        <p v-if="metadataError" class="error-box content-error" role="alert">
          <Icon name="warning" />媒体库信息暂未加载：{{ metadataError
          }}<button class="text-button" @click="emit('refresh-metadata')">重试</button>
        </p>
        <p v-if="contentError" class="error-box content-error" role="alert">
          <Icon name="warning" />{{ contentError }}<button class="text-button" @click="emit('retry-view')">重试</button>
        </p>
        <slot />
        <footer class="page-footer">
          <span>栖库 · 你的私人内容空间</span><span>内容在本地，故事在继续。</span>
          <div class="mobile-settings-links">
            <button class="text-button" @click="navigate('favorites')">收藏</button>
            <button class="text-button" @click="navigate('settings')">设置</button>
          </div>
        </footer>
      </main>
    </div>
    <nav class="bottom-nav" aria-label="手机主要导航">
      <button
        v-for="entry in mobileNav"
        :key="entry.id"
        :class="{ active: mobileViewActive(entry.id) }"
        :aria-current="view === entry.id ? 'page' : mobileViewActive(entry.id) ? 'location' : undefined"
        @click="navigate(entry.id)"
      >
        <Icon :name="entry.icon" :size="21" /><span>{{ entry.label }}</span></button
      ><button
        :class="{ active: moreNavigationActive }"
        aria-label="更多内容与管理"
        aria-haspopup="dialog"
        :aria-expanded="showMoreNavigation"
        @click="showMoreNavigation = true"
      >
        <Icon name="more" :size="21" /><span>更多</span>
      </button>
    </nav>
  </div>
  <DialogShell v-if="showMoreNavigation" title="浏览与管理" @close="showMoreNavigation = false">
    <nav class="more-navigation" aria-label="全部内容与管理导航">
      <h3>浏览</h3>
      <div class="more-content-types">
        <button
          v-for="entry in moreContentNav"
          :key="entry.id"
          :class="{ active: view === entry.id }"
          :aria-current="view === entry.id ? 'page' : undefined"
          @click="navigate(entry.id)"
        >
          <Icon :name="entry.icon" :size="24" /><span>{{ entry.label }}</span>
        </button>
      </div>
      <div v-if="isAdmin" class="more-management">
        <h3>获取与任务</h3>
        <button v-for="entry in acquisitionNav" :key="entry.id" :aria-current="view === entry.id ? 'page' : undefined" @click="navigate(entry.id)">
          <Icon :name="entry.icon" /><span>{{ entry.label }}</span><Icon name="chevron" :size="16" />
        </button>
      </div>
      <div class="more-management">
        <h3>{{ isAdmin ? '系统管理' : '账号' }}</h3>
        <template v-if="isAdmin">
          <button v-for="entry in systemNav" :key="entry.id" :aria-current="view === entry.id ? 'page' : undefined" @click="navigate(entry.id)">
            <Icon :name="entry.icon" /><span>{{ entry.label }}</span><Icon name="chevron" :size="16" />
          </button>
        </template>
        <button :aria-current="view === 'settings' ? 'page' : undefined" @click="navigate('settings')">
          <Icon name="settings" /><span>设置</span><Icon name="chevron" :size="16" />
        </button>
      </div>
    </nav>
  </DialogShell>
</template>

<style scoped>
.sidebar > .brand { margin-bottom: 24px; }
.workspace-nav { flex: 0 0 auto; }
.workspace-nav .nav-caption { display: block; margin: 0 14px 6px; }
.workspace-nav .nav-item { min-height: 44px; padding-block: 9px; margin-bottom: 2px; }
.workspace-nav-separated { border-top: 1px solid var(--line); margin-top: 12px; padding-top: 12px; }
.system-nav-items { padding-left: 10px; }
.system-nav-chevron { color: var(--faint); }
.system-nav-toggle[aria-expanded='true'] .system-nav-chevron { transform: rotate(90deg); }
.sidebar-bottom { padding-top: 18px; }
.more-navigation h3 { color: var(--muted); font-size: 12px; margin-bottom: 8px; }
.more-navigation .more-management > button[aria-current='page'] { background: var(--accent-soft); color: var(--accent); }

@media (max-width: 900px) {
  .sidebar { overflow-y: auto; }
  .workspace-nav .nav-caption, .system-nav-chevron { display: none; }
  .system-nav-items { padding-left: 0; }
}

@media (max-width: 700px) {
  .bottom-nav > button { font-size: 11px; }
  .more-content-types > button { min-height: 64px; gap: 7px; }
}
</style>
