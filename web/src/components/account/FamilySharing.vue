<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { newPasswordHint, validNewPassword } from '../../utils/password'
import type { ManagedUser, User, UserRole } from '../../features/account/types'
import type { Library } from '../../features/library/types'
import PasswordInput from '../shared/PasswordInput.vue'

/** 管理员可见的共享库与实际登录身份。 */
interface Props { /** 当前存在的媒体库。 */ libraries: Library[]; /** 实际登录管理员。 */ currentUser: User }
const props = defineProps<Props>()
const emit = defineEmits<{ requireLogin: [message: string] }>()
const users = ref<ManagedUser[]>([])
const loading = ref<boolean>(false)
const busy = ref<boolean>(false)
const listError = ref<string>('')
const formError = ref<string>('')
const notice = ref<string>('')
const mustRefresh = ref<boolean>(false)
const formMode = ref<'create' | 'edit' | 'reset' | null>(null)
const target = ref<ManagedUser | null>(null)
const username = ref<string>('')
const role = ref<UserRole>('viewer')
const disabled = ref<boolean>(false)
const libraryIds = ref<number[]>([])
const password = ref<string>('')
const confirmation = ref<string>('')
const secretReset = ref<number>(0)
const primaryTarget = computed<boolean>((): boolean => target.value?.id === 1)
const formTitle = computed<string>((): string => formMode.value === 'create' ? '创建家庭账号' : formMode.value === 'edit' ? '编辑家庭账号' : '重置账号密码')
let active: boolean = true
let readID: number = 0
let readController: AbortController | null = null
let writeController: AbortController | null = null

/** 清除短期密码并重新挂载输入，连空密码的显隐状态也恢复隐藏。 */
function clearSecrets(): void { password.value = ''; confirmation.value = ''; secretReset.value++ }

/** 读取有界账号列表；冲突或网络结果不明后只刷新事实，不重放写操作。 */
async function loadUsers(): Promise<void> {
  readController?.abort()
  const requestID: number = ++readID
  const controller: AbortController = new AbortController()
  readController = controller
  loading.value = true
  listError.value = ''
  try {
    const result: { users: ManagedUser[] } = await api('/users', 'GET', undefined, controller.signal)
    if (!active || requestID !== readID) return
    users.value = result.users
    mustRefresh.value = false
  } catch (error: unknown) {
    if (active && requestID === readID && !isAbort(error)) listError.value = errorMessage(error)
  } finally { if (active && requestID === readID) loading.value = false }
}

/** 打开空白创建表单，默认只读且没有任何库授权。 */
function createForm(): void {
  closeForm()
  formMode.value = 'create'
  username.value = ''
  role.value = 'viewer'
  disabled.value = false
  libraryIds.value = []
}

/** 复制服务器最新资料，保持修改前修订与明确的授权库集合。 */
function editForm(user: ManagedUser, reset: boolean = false): void {
  closeForm()
  target.value = { ...user, libraryIds: [...user.libraryIds] }
  username.value = user.username
  role.value = user.role
  disabled.value = user.disabled
  libraryIds.value = [...user.libraryIds]
  formMode.value = reset ? 'reset' : 'edit'
}

/** 关闭内联表单，不将任何密码留到下一次操作。 */
function closeForm(): void {
  clearSecrets()
  formMode.value = null
  target.value = null
  formError.value = ''
  notice.value = ''
}

/** 只提交一次明确操作，冲突或结果未知时要求刷新并重新打开表单。 */
async function submit(): Promise<void> {
  if (busy.value || mustRefresh.value || !formMode.value) return
  formError.value = ''
  notice.value = ''
  const mode: 'create' | 'edit' | 'reset' = formMode.value
  const selected: ManagedUser | null = target.value
  const name: string = username.value.trim()
  if (mode !== 'reset' && (Array.from(name).length < 2 || Array.from(name).length > 40)) { formError.value = '用户名需要 2–40 个字符'; return }
  if (mode !== 'edit') {
    if (!validNewPassword(password.value)) { formError.value = newPasswordHint; return }
    if (password.value !== confirmation.value) { formError.value = '两次输入的密码不一致'; return }
  }
  if (mode !== 'create' && !selected) return
  const controller: AbortController = new AbortController()
  writeController = controller
  busy.value = true
  readController?.abort()
  readID++
  loading.value = false
  try {
    if (mode === 'create') {
      await api('/users', 'POST', { username: name, password: password.value, role: role.value, libraryIds: role.value === 'admin' ? [] : libraryIds.value }, controller.signal)
    } else if (selected && mode === 'edit') {
      await api(`/users/${selected.id}`, 'PATCH', { username: name, role: role.value, disabled: disabled.value, libraryIds: role.value === 'admin' ? [] : libraryIds.value, revision: selected.revision }, controller.signal)
    } else if (selected) {
      await api(`/users/${selected.id}/password`, 'POST', { newPassword: password.value, revision: selected.revision }, controller.signal)
    }
    if (!active) return
    clearSecrets()
    if (selected?.id === props.currentUser.id) { emit('requireLogin', '本账号资料已更新，旧会话已退出，请重新登录'); return }
    closeForm()
    notice.value = mode === 'create' ? '家庭账号已创建。请将初始密码安全地告知本人。' : mode === 'reset' ? '密码已重置，该账号全部旧会话已退出。' : '账号与库授权已保存，该账号需要重新登录。'
    console.info('家庭共享账号操作已完成')
    await loadUsers()
  } catch (error: unknown) {
    if (!active || isAbort(error)) return
    formError.value = errorMessage(error)
    if (!(error instanceof ApiError) || error.status >= 500 || error.status === 409) {
      mustRefresh.value = true
      formError.value += '。请先刷新账号列表确认结果，再重新打开表单；不会自动重复提交。'
    }
  } finally {
    clearSecrets()
    if (active) { busy.value = false; writeController = null }
  }
}

onMounted((): void => { void loadUsers() })
onBeforeUnmount((): void => { active = false; readID++; readController?.abort(); writeController?.abort(); clearSecrets() })
</script>

<template>
  <section class="settings-panel family-sharing" aria-labelledby="family-sharing-title">
    <div class="family-heading"><h2 id="family-sharing-title">家庭共享</h2><button type="button" class="secondary-button" :disabled="loading || busy" @click="closeForm(); loadUsers()">刷新账号</button></div>
    <p class="muted family-intro">由管理员创建家庭账号，按媒体库分配访问权限。收藏、标签与播放阅读进度各自保存。</p>
    <p class="field-hint">只读成员可以浏览、播放和下载获授权的原文件，不能修改媒体库或系统设置。修改账号、授权或密码后，该账号所有会话都会退出。</p>
    <p v-if="listError" class="error-box" role="alert">{{ listError }}</p>
    <p v-if="loading" class="muted" role="status">正在读取家庭账号…</p>
    <div class="family-users" :aria-busy="loading">
      <article v-for="user in users" :key="user.id" class="family-user" :data-user-id="user.id">
        <div class="family-user-copy"><strong>{{ user.username }}<span v-if="user.id === currentUser.id">（当前账号）</span></strong><p>{{ user.id === 1 ? '主管理员' : user.role === 'admin' ? '管理员' : '只读成员' }} · {{ user.disabled ? '已停用' : '已启用' }} · {{ user.role === 'admin' ? '全部媒体库' : `已授权 ${user.libraryIds.length} 个媒体库` }}</p></div>
        <div class="family-actions"><button type="button" class="secondary-button" :disabled="busy || loading || mustRefresh" :aria-label="`编辑账号：${user.username}`" @click="editForm(user)">编辑</button><button type="button" class="text-button" :disabled="busy || loading || mustRefresh" :aria-label="`重置密码：${user.username}`" @click="editForm(user, true)">重置密码</button></div>
      </article>
    </div>
    <button v-if="!formMode" type="button" class="primary-button family-create" :disabled="loading || busy || mustRefresh || users.length >= 64" @click="createForm">创建家庭账号</button>
    <p v-if="users.length >= 64" class="field-hint">家庭账号数量已达 64 个上限。</p>
    <form v-if="formMode" class="family-form" :aria-label="formTitle" @submit.prevent="submit">
      <div class="family-heading"><h3>{{ formTitle }}<template v-if="target">：{{ target.username }}</template></h3><button type="button" class="text-button" :disabled="busy" @click="closeForm">取消</button></div>
      <p v-if="target?.id === currentUser.id" class="field-hint">正在修改当前登录账号；保存成功后需要重新登录。</p>
      <template v-if="formMode !== 'reset'">
        <label for="family-username">用户名</label><input id="family-username" v-model="username" required minlength="2" maxlength="40" autocomplete="off" :disabled="busy || mustRefresh" />
        <label for="family-role">角色</label><select id="family-role" v-model="role" :disabled="busy || mustRefresh || primaryTarget"><option value="viewer">只读成员</option><option value="admin">管理员</option></select>
        <p v-if="primaryTarget" class="field-hint">主管理员保留本机离线找回能力，不能停用或降级。</p>
        <label v-if="formMode === 'edit'" class="family-check"><input id="family-disabled" v-model="disabled" type="checkbox" :disabled="busy || mustRefresh || primaryTarget" /><span>停用此账号，禁止登录</span></label>
        <fieldset v-if="role === 'viewer'" :disabled="busy || mustRefresh"><legend>授权媒体库</legend><p v-if="!libraries.length" class="field-hint">当前没有媒体库，可以先创建账号，添加媒体库后再授权。</p><label v-for="library in libraries" :key="library.id" class="family-check"><input v-model="libraryIds" type="checkbox" :value="library.id" :aria-label="`授权媒体库：${library.name}`" /><span>{{ library.name }}</span></label><p class="field-hint">未勾选任何媒体库时，该成员无法看到内容。以后新增的媒体库也需要单独授权。</p></fieldset>
        <p v-else class="field-hint">管理员可访问全部媒体库，并可管理家庭账号、系统设置与任务。</p>
      </template>
      <template v-if="formMode !== 'edit'">
        <label for="family-password">{{ formMode === 'reset' ? '新密码' : '初始密码' }}</label><PasswordInput :key="`password-${secretReset}`" id="family-password" v-model="password" autocomplete="new-password" :secret-label="formMode === 'reset' ? '新密码' : '初始密码'" required maxlength="72" :disabled="busy || mustRefresh" aria-describedby="family-password-hint" />
        <p id="family-password-hint" class="field-hint">{{ newPasswordHint }}</p>
        <label for="family-password-confirm">确认密码</label><PasswordInput :key="`confirmation-${secretReset}`" id="family-password-confirm" v-model="confirmation" autocomplete="new-password" secret-label="确认密码" required maxlength="72" :disabled="busy || mustRefresh" aria-describedby="family-password-hint" />
      </template>
      <p v-if="formError" class="error-box" role="alert">{{ formError }}</p>
      <button type="submit" class="primary-button" :disabled="busy || mustRefresh">{{ busy ? '正在保存…' : formMode === 'create' ? '创建账号' : formMode === 'edit' ? '保存账号与授权' : '确认重置密码' }}</button>
    </form>
    <p v-if="notice" class="family-notice" role="status">{{ notice }}</p>
  </section>
</template>

<style scoped>
.family-sharing { min-width: 0; }
.family-sharing button { min-width: 44px; min-height: 44px; }
.family-heading, .family-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.family-intro { margin: 14px 0 10px; line-height: 1.7; }
.family-users { display: grid; gap: 12px; margin-top: 20px; }
.family-user { padding: 16px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px; border: 1px solid var(--line); border-radius: 8px; min-width: 0; }
.family-user-copy { min-width: 0; flex: 1 1 170px; }
.family-user strong, .family-form h3 { font-size: 14px; overflow-wrap: anywhere; }
.family-user p { margin-top: 8px; font-size: 12px; line-height: 1.7; color: var(--muted); }
.family-actions { justify-content: flex-start; }
.family-actions button, .family-check { min-height: 44px; }
.family-create { margin-top: 20px; }
.family-form { display: grid; gap: 13px; margin-top: 24px; padding-top: 24px; border-top: 1px solid var(--line); min-width: 0; }
.family-form > label { font-size: 13px; }
.family-form > input, .family-form > select { width: 100%; min-width: 0; min-height: 44px; }
.family-form > button { justify-self: start; }
.family-form fieldset { min-width: 0; margin: 0; padding: 14px; border: 1px solid var(--line); border-radius: 8px; }
.family-form legend { padding: 0 6px; font-size: 13px; }
.family-check { display: flex; flex-direction: row; align-items: center; justify-content: flex-start; gap: 10px; margin: 0; cursor: pointer; }
.family-check input { width: 18px; height: 18px; min-width: 18px; accent-color: var(--accent); }
.family-check span { overflow-wrap: anywhere; font-size: 13px; line-height: 1.6; }
.family-notice { margin-top: 18px; color: var(--accent); line-height: 1.7; font-size: 13px; }
@media (max-width: 700px) { .family-user { padding: 13px; } .family-form fieldset { padding: 10px; } }
</style>
