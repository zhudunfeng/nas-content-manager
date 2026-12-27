<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import Icon from '../../components/shared/Icon.vue'
import { formatSize } from '../../utils/format'
import type { User } from '../../features/account/types'
import type { Library, Settings } from '../../features/library/types'
import type { ViewName } from '../../routers/types'

// 账户、家庭共享和回收站表单在设置页打开时加载。
const AccountSecurity = defineAsyncComponent(
  (): Promise<typeof import('../../components/account/AccountSecurity.vue')> =>
    import('../../components/account/AccountSecurity.vue')
)
const FamilySharing = defineAsyncComponent(
  (): Promise<typeof import('../../components/account/FamilySharing.vue')> =>
    import('../../components/account/FamilySharing.vue')
)
const RecycleSettings = defineAsyncComponent(
  (): Promise<typeof import('../../components/recycle/RecycleSettings.vue')> =>
    import('../../components/recycle/RecycleSettings.vue')
)
// 清理配置由设置页按需加载，仅在管理员会话中挂载。
const CleanupSettings = defineAsyncComponent(
  (): Promise<typeof import('../../components/maintenance/CleanupSettings.vue')> =>
    import('../../components/maintenance/CleanupSettings.vue')
)

defineProps<{
  /** 当前已登录账号。 */
  user: User
  /** 是否可以访问全局设置。 */
  isAdmin: boolean
  /** 当前账号可用的媒体库。 */
  libraries: Library[]
  /** 服务端返回的配置状态。 */
  settings: Settings | null
  /** 当前服务版本。 */
  version: string
  /** 当前显示主题。 */
  theme: 'dark' | 'light'
}>()
const emit = defineEmits<{
  navigate: [view: ViewName]
  'require-login': [message: string]
  'toggle-theme': []
  logout: []
}>()
</script>

<template>
  <div class="settings-layout">
    <section v-if="isAdmin" class="settings-panel">
      <h2>能力与自动化</h2>
      <p class="muted">统一配置获取能力，持续导入成品，并集中处理阻塞。</p>
      <div class="automation-actions">
        <button class="secondary-button" @click="emit('navigate', 'capabilities')">能力设置</button
        ><button class="secondary-button" @click="emit('navigate', 'attention')">需要处理</button
        ><button class="secondary-button" @click="emit('navigate', 'auto-import')">自动入库</button>
      </div>
    </section>
    <FamilySharing
      v-if="isAdmin"
      :libraries="libraries"
      :current-user="user"
      @require-login="emit('require-login', $event)"
    />
    <RecycleSettings v-if="isAdmin" />
    <CleanupSettings v-if="isAdmin" />
    <AccountSecurity @require-login="emit('require-login', $event)" />
    <section v-if="!isAdmin" class="settings-panel">
      <h2>我的共享权限</h2>
      <p class="muted">只读成员 · {{ libraries.length }} 个获授权媒体库</p>
      <p class="field-hint">
        可以浏览、播放、下载获授权内容，并维护自己的收藏、标签与进度。需要更多媒体库时，请联系管理员分配权限。
      </p>
    </section>
    <section v-if="isAdmin" class="settings-panel">
      <div class="section-heading">
        <h2>空间与存储</h2>
        <span class="status-pill">{{ settings?.version || version }}</span>
      </div>
      <dl class="settings-list">
        <div>
          <dt>业务数据目录</dt>
          <dd>{{ settings?.dataDir || '正在读取…' }}</dd>
        </div>
        <div>
          <dt>允许访问的媒体目录</dt>
          <dd>
            <span v-for="root in settings?.mediaRoots || []" :key="root" class="path-line">{{ root }}</span>
          </dd>
        </div>
        <div>
          <dt>自动扫描间隔</dt>
          <dd>{{ settings?.scanIntervalMinutes }} 分钟</dd>
        </div>
        <div>
          <dt>衍生缓存上限</dt>
          <dd>{{ formatSize(settings?.cacheMaxBytes || 0) }}</dd>
        </div>
        <div>
          <dt>FFmpeg / ffprobe</dt>
          <dd>
            {{ settings?.ffmpegAvailable ? 'FFmpeg 可用' : 'FFmpeg 不可用' }} ·
            {{ settings?.ffprobeAvailable ? 'ffprobe 可用' : 'ffprobe 不可用' }}
          </dd>
        </div>
      </dl>
      <p class="field-hint">以上参数在部署环境变量中配置。业务数据库应保存在 NAS 本地磁盘，媒体可来自只读挂载。</p>
    </section>
    <section v-if="isAdmin" class="settings-panel backup-panel">
      <div class="backup-icon"><Icon name="storage" :size="30" /></div>
      <h2>为收藏留一份备份</h2>
      <p>下载数据库一致性快照，保留账户、媒体索引、收藏、标签与阅读进度。原始媒体需要另外备份。</p>
      <a class="primary-button" href="/api/backup" download><Icon name="download" />下载数据备份</a>
      <p class="field-hint">恢复步骤：停止应用 → 保留当前数据 → 替换备份数据库 → 重启并扫描。详细说明见项目 README。</p>
    </section>
    <section class="settings-panel">
      <h2>外观与账户</h2>
      <div class="setting-row">
        <div>
          <strong>应用主题</strong>
          <p class="muted">默认跟随系统，也可以固定选择。</p>
        </div>
        <button class="secondary-button" @click="emit('toggle-theme')">
          <Icon :name="theme === 'dark' ? 'sun' : 'moon'" />切换到{{ theme === 'dark' ? '浅色' : '深色' }}
        </button>
      </div>
      <div class="setting-row">
        <div>
          <strong>{{ user.username }}</strong>
          <p class="muted">{{ isAdmin ? '空间管理员' : '只读家庭成员' }}</p>
        </div>
        <button class="secondary-button" @click="emit('logout')"><Icon name="logout" />退出账户</button>
      </div>
    </section>
    <section class="settings-panel">
      <h2>首版格式与能力</h2>
      <ul class="capability-list">
        <li>
          <Icon name="video" /><span
            >MP4 等使用 Range 按需播放，FLV/TS 支持浏览器流式解封装；TS
            解封装仅顺播，编码兼容性取决于浏览器，暂不含转码。</span
          >
        </li>
        <li>
          <Icon name="music" /><span
            >MP3、M4A、AAC、FLAC、OGG、OPUS、WAV 与
            AIF/AIFF，支持内嵌封面与续播；编码兼容性取决于浏览器，暂不含转码。</span
          >
        </li>
        <li><Icon name="image" /><span>常见 JPEG、PNG、WebP 图片预览与后台缩略图。</span></li>
        <li><Icon name="comic" /><span>图片目录与 CBZ，支持自然页序、双页和连续滚动。</span></li>
        <li><Icon name="novel" /><span>UTF-8 / GB18030 TXT 与无 DRM EPUB。EPUB 限 64 MiB，书籍脚本禁用。</span></li>
      </ul>
    </section>
  </div>
</template>
