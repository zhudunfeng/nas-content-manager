<script setup lang="ts">
import Icon from '../../components/shared/Icon.vue'
import PasswordInput from '../../components/shared/PasswordInput.vue'
import { newPasswordHint } from '../../utils/password'

defineProps<{
  /** 当前是否需要初始化管理员。 */
  setupRequired: boolean
  /** 当前显示主题。 */
  theme: 'dark' | 'light'
  /** 登录或创建账户请求正在进行。 */
  authBusy: boolean
  /** 登录表单错误反馈。 */
  authError: string
}>()
const emit = defineEmits<{ 'toggle-theme': []; authenticate: [] }>()
const username = defineModel<string>('username', { required: true })
const password = defineModel<string>('password', { required: true })
const passwordConfirm = defineModel<string>('passwordConfirm', { required: true })
</script>

<template>
  <div class="auth-page">
    <button
      class="icon-button auth-theme"
      :aria-label="`切换到${theme === 'dark' ? '浅色' : '深色'}主题`"
      @click="emit('toggle-theme')"
    >
      <Icon :name="theme === 'dark' ? 'sun' : 'moon'" />
    </button>
    <div class="auth-story">
      <div class="brand">
        <div class="brand-mark"><Icon name="comic" :size="28" /></div>
        <span>栖库<small>QIKU</small></span>
      </div>
      <div class="auth-art" aria-hidden="true">
        <div class="art-frame art-video"><Icon name="play" :size="42" /><span>光影</span></div>
        <div class="art-frame art-book">
          <span>在文字里<br />遇见远方。</span><Icon name="novel" :size="32" />
        </div>
        <div class="art-frame art-photo">
          <svg viewBox="0 0 240 180">
            <circle cx="175" cy="48" r="20" fill="currentColor" opacity=".5" />
            <path d="m0 150 70-85 62 66 30-35 78 84H0Z" fill="currentColor" opacity=".25" />
            <path d="m0 180 100-90 90 90Z" fill="currentColor" opacity=".3" />
          </svg>
        </div>
      </div>
      <h1>给喜欢的内容，<br />一个自己的家。</h1>
      <p>视频、音乐、照片、漫画与小说。<br />一处收藏，随时继续。</p>
      <div class="auth-note"><span class="status-dot" />本地存储 · 私人空间</div>
    </div>
    <main class="auth-main">
      <form class="auth-form" @submit.prevent="emit('authenticate')">
        <span class="eyebrow">{{ setupRequired ? '让我们开始' : '欢迎回来' }}</span>
        <h2>{{ setupRequired ? '创建你的内容空间' : '登录栖库' }}</h2>
        <p class="muted">
          {{ setupRequired ? '先创建管理员，然后选择已挂载的媒体目录。' : '登录后，继续喜欢的影像、旋律与文字。' }}
        </p>
        <ol v-if="setupRequired" class="setup-steps">
          <li class="active"><span>1</span>创建账户</li>
          <li><span>2</span>添加目录</li>
          <li><span>3</span>开始浏览</li>
        </ol>
        <label
          >用户名<input
            v-model="username"
            required
            minlength="2"
            maxlength="40"
            autocomplete="username"
            autofocus
            placeholder="输入你的用户名"
        /></label>
        <div class="auth-password-field">
          <label for="auth-password">密码</label
          ><PasswordInput
            id="auth-password"
            v-model="password"
            required
            minlength="1"
            maxlength="72"
            :autocomplete="setupRequired ? 'new-password' : 'current-password'"
            :placeholder="setupRequired ? '大小写字母 + 数字 + 特殊字符' : '输入密码'"
            :aria-describedby="setupRequired ? 'new-password-hint' : undefined"
          />
        </div>
        <p v-if="setupRequired" id="new-password-hint" class="field-hint">{{ newPasswordHint }}</p>
        <div v-if="setupRequired" class="auth-password-field">
          <label for="auth-password-confirm">确认密码</label
          ><PasswordInput
            id="auth-password-confirm"
            v-model="passwordConfirm"
            secret-label="确认密码"
            required
            minlength="1"
            maxlength="72"
            autocomplete="new-password"
            placeholder="再次输入密码"
          />
        </div>
        <p v-if="authError" class="error-box" role="alert">{{ authError }}</p>
        <button type="submit" class="primary-button auth-submit" :disabled="authBusy">
          {{ authBusy ? '正在连接…' : setupRequired ? '创建并进入' : '进入内容空间' }}<Icon name="arrow" />
        </button>
        <p class="auth-footnote">
          {{
            setupRequired
              ? '账户与索引保存在 NAS 本地，不需要注册云端账号。'
              : '账户保存在 NAS 本地，请妥善保管密码和数据库备份。'
          }}
        </p>
      </form>
      <p class="auth-copyright">栖库 QIKU <span>·</span> 让收藏成为日常</p>
    </main>
  </div>
</template>

<style scoped>
.auth-password-field {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin-bottom: 22px;
  font-size: 13px;
}
/* 密码规则紧随输入框，并与下一项确认密码保留完整字段间距。 */
.auth-password-field + .field-hint {
  margin: -10px 0 22px;
}
</style>
