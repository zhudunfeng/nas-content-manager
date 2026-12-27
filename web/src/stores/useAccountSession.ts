import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, errorMessage, isAbort } from '../utils/api'
import { newPasswordHint, validNewPassword } from '../utils/password'
import { bindSessionUser, broadcastSessionChange, invalidateSession, sessionChangeKey, sessionGeneration } from './session'
import type { User } from '../features/account/types'

/** 启动接口返回的账户与初始化状态。 */
interface Status {
  /** 是否需要创建管理员。 */
  setupRequired: boolean
  /** 当前会话。 */
  user: User | null
  /** 应用版本。 */
  version: string
}

interface SessionOptions {
  /** 已认证后的页面和数据初始化。 */
  initialize: () => Promise<void>
  /** 账号失效后清理目录、页面和上传状态。 */
  resetWorkspace: () => void
  /** 显示用户可见的帐号操作反馈。 */
  notify: (message: string) => void
}

/** 管理应用启动、登录、注销和跨标签页会话。 */
export function useAccountSession({ initialize, resetWorkspace, notify }: SessionOptions) {
  const status = ref<Status>({ setupRequired: false, user: null, version: '' })
  const starting = ref<boolean>(true)
  const startupError = ref<string>('')
  const authBusy = ref<boolean>(false)
  const authError = ref<string>('')
  const username = ref<string>('')
  const password = ref<string>('')
  const passwordConfirm = ref<string>('')

  const user = computed<User | null>((): User | null => status.value.user)
  let statusController: AbortController | null = null

  /** 读取登录状态，首次设置和会话恢复共用入口。 */
  async function boot(): Promise<void> {
    starting.value = true
    startupError.value = ''
    statusController?.abort()
    statusController = new AbortController()
    try {
      status.value = await api<Status>('/status', 'GET', undefined, statusController.signal)
      bindSessionUser(status.value.user?.id ?? null)
      if (status.value.user) await initialize()
    } catch (error: unknown) { if (!isAbort(error)) startupError.value = errorMessage(error) }
    finally { starting.value = false }
  }

  /** 创建首个管理员或登录已有账户。 */
  async function authenticate(): Promise<void> {
    if (authBusy.value) return
    let generation: number = sessionGeneration()
    authError.value = ''
    const usernameLength: number = Array.from(username.value.trim()).length
    const passwordBytes: number = new TextEncoder().encode(password.value).byteLength
    if (usernameLength < 2 || usernameLength > 40) { authError.value = '用户名需要 2–40 个字符'; return }
    if (status.value.setupRequired && password.value !== passwordConfirm.value) { authError.value = '两次输入的密码不一致'; return }
    // 新规则只用于创建账户，已有账户继续使用原密码登录。
    if (status.value.setupRequired && !validNewPassword(password.value)) { authError.value = newPasswordHint; return }
    if (!status.value.setupRequired && passwordBytes > 72) { authError.value = '密码不能超过 72 个 UTF-8 字节'; return }
    authBusy.value = true
    try {
      const result = await api<{ user: User }>(status.value.setupRequired ? '/setup' : '/login', 'POST', { username: username.value.trim(), password: password.value })
      invalidateSession()
      generation = sessionGeneration()
      broadcastSessionChange()
      status.value.user = result.user
      bindSessionUser(result.user.id)
      status.value.setupRequired = false
      password.value = ''
      passwordConfirm.value = ''
      console.info('账号会话已建立')
      await initialize()
    } catch (error: unknown) { if (!isAbort(error) && generation === sessionGeneration()) authError.value = errorMessage(error) }
    finally { if (generation === sessionGeneration()) { authBusy.value = false; password.value = ''; passwordConfirm.value = '' } }
  }

  /** 退出账户并停止轮询，媒体仍保存在原目录。 */
  async function logout(): Promise<void> {
    // 在 Cookie 被撤销前先禁止阅读器继续排队，防止迟到进度转入后续登录账号。
    invalidateSession()
    const generation: number = sessionGeneration()
    try {
      await api('/logout', 'POST')
      if (generation !== sessionGeneration()) return
      broadcastSessionChange()
      expireSession()
      notify('已安全退出')
    } catch (error: unknown) {
      // 旧退出请求即使迟到失败，也不能清空其他标签页切换后建立的新账号。
      if (generation !== sessionGeneration()) return
      expireSession()
      if (!isAbort(error)) notify('退出结果尚未确认，请重新登录确认账号状态')
    }
  }

  /** 会话失效时释放私有状态并显示登录界面。 */
  function expireSession(): void {
    invalidateSession()
    status.value.user = null
    bindSessionUser(null)
    authBusy.value = false
    password.value = ''
    passwordConfirm.value = ''
    resetWorkspace()
    statusController?.abort()
  }

  /** 账号敏感操作成功时复用原会话清理，并在登录页提示实际结果。 */
  function accountRequiresLogin(message: string): void {
    broadcastSessionChange()
    expireSession()
    notify(message)
  }

  /** 其他标签页切换共享 Cookie 后立即清空本页旧账号，等待明确重新登录。 */
  function crossTabSession(event: StorageEvent): void {
    if (event.key === sessionChangeKey) { expireSession(); notify('另一个标签页已切换账号，请重新登录') }
  }

  onMounted((): void => {
    void boot()
    window.addEventListener('session-expired', expireSession)
    window.addEventListener('storage', crossTabSession)
  })
  onBeforeUnmount((): void => {
    statusController?.abort()
    window.removeEventListener('session-expired', expireSession)
    window.removeEventListener('storage', crossTabSession)
  })

  return { status, user, starting, startupError, username, password, passwordConfirm, authBusy, authError, boot, authenticate, logout, accountRequiresLogin }
}
