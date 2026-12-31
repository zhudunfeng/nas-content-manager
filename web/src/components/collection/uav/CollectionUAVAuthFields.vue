<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { uavSites } from '../../../features/collection/uav/uav'
import type { UAVSiteDefinition } from '../../../features/collection/uav/uav'
import type { CollectionUAVAuth } from '../../../features/collection/uav/types'
import PasswordInput from '../../shared/PasswordInput.vue'

/** 会话只写编辑器仅接收已保存的公开域名状态。 */
interface Props {
  /** 已保存会话的域名，不含任何旧 Cookie 或 User-Agent。 */ savedHosts: string[]
  /** 保存时禁止修改会话。 */ disabled: boolean
}
const props = defineProps<Props>()
const action = defineModel<'keep' | 'replace' | 'clear'>('action', { required: true })
const auth = defineModel<CollectionUAVAuth[]>('auth', { required: true })
const secretReset = ref<number>(0)
const hosts = computed<string[]>((): string[] => [...new Set(uavSites.flatMap((site: UAVSiteDefinition): string[] => [...site.hosts]))])

/** 切换编辑意图即清空临时秘密，并重建输入使掩码恢复隐藏。 */
function resetDraft(): void {
  for (const entry of auth.value) { entry.cookie = ''; entry.userAgent = '' }
  secretReset.value += 1
  // v-model回写经父组件更新后才可读取，必须一次提交完整新数组。
  const host: string | undefined = props.savedHosts.find((value: string): boolean => hosts.value.includes(value)) || hosts.value[0]
  auth.value = action.value === 'replace' && host ? [{ host, cookie: '', userAgent: '' }] : []
}
/** 添加新的固定域名会话，禁止重复域名并保持有界列表。 */
function addSession(): void {
  if (props.disabled || action.value !== 'replace') return
  const host: string | undefined = props.savedHosts.find((value: string): boolean => !auth.value.some((entry: CollectionUAVAuth): boolean => entry.host === value)) || hosts.value.find((value: string): boolean => !auth.value.some((entry: CollectionUAVAuth): boolean => entry.host === value))
  if (host && auth.value.length < 32) auth.value = [...auth.value, { host, cookie: '', userAgent: '' }]
}
/** 删除草稿条目前清空秘密，剩余输入重新隐藏。 */
function removeSession(index: number): void {
  if (props.disabled) return
  const entry: CollectionUAVAuth | undefined = auth.value[index]
  if (entry) { entry.cookie = ''; entry.userAgent = '' }
  auth.value.splice(index, 1)
  secretReset.value += 1
}
/** 域名变化要求重新提供匹配的 Cookie 和浏览器指纹。 */
function changeHost(entry: CollectionUAVAuth): void {
  entry.cookie = ''
  entry.userAgent = ''
  secretReset.value += 1
}
watch(action, resetDraft, { flush: 'sync' })
</script>

<template>
  <details class="collection-advanced">
    <summary>可选：浏览器会话认证</summary>
    <div class="collection-advanced-fields">
      <p class="field-hint">在浏览器打开对应域名并完成站点验证，再填写该域名的 cf_clearance 和当时的 User-Agent。验证所用浏览器与 UAV 执行端需使用相同网络出口。会话过期后请重新验证并更新。保存后只显示已配置域名。</p>
      <p class="field-hint" role="status">{{ savedHosts.length ? `已保存会话：${savedHosts.join('、')}` : '尚未配置浏览器会话。' }}</p>
      <label>会话配置<select v-model="action" :disabled="disabled"><option value="keep">{{ savedHosts.length ? '保留已保存会话' : '保持匿名，不配置会话' }}</option><option value="replace">{{ savedHosts.length ? '替换全部会话' : '添加浏览器会话' }}</option><option v-if="savedHosts.length" value="clear">清空全部已保存会话</option></select><span class="field-hint">替换时请重新填写要保留的全部域名；留在“保留”不会更改原会话。</span></label>
      <p v-if="action === 'clear'" class="collection-warning">保存后清空此来源的全部会话；新的搜索与预览将需要匿名访问或重新配置会话。</p>
      <template v-if="action === 'replace'">
        <article v-for="(entry, index) in auth" :key="`${secretReset}-${index}`" class="collection-preview-row uav-session-row">
          <label :for="`uav-auth-host-${index}`">会话域名 {{ index + 1 }}<select :id="`uav-auth-host-${index}`" v-model="entry.host" :disabled="disabled" @change="changeHost(entry)"><option v-for="host in hosts" :key="host" :value="host" :disabled="auth.some((other: CollectionUAVAuth, otherIndex: number): boolean => otherIndex !== index && other.host === host)">{{ host }}</option></select></label>
          <div class="collection-secret-field"><label :for="`uav-auth-cookie-${index}`">cf_clearance Cookie {{ index + 1 }}</label><PasswordInput :id="`uav-auth-cookie-${index}`" v-model="entry.cookie" secret-label="会话 Cookie" required maxlength="2061" :disabled="disabled" autocomplete="new-password" spellcheck="false" :aria-describedby="`uav-auth-cookie-hint-${index}`" placeholder="cf_clearance=有效值" /><span :id="`uav-auth-cookie-hint-${index}`" class="field-hint">仅填写 cf_clearance=值，不粘贴其他 Cookie 或分号。</span></div>
          <label :for="`uav-auth-agent-${index}`">浏览器 User-Agent {{ index + 1 }}<input :id="`uav-auth-agent-${index}`" v-model="entry.userAgent" required maxlength="512" :disabled="disabled" autocomplete="off" spellcheck="false" placeholder="获取此 Cookie 时浏览器的 User-Agent" /><span class="field-hint">必须和会话来源浏览器一致；不会在保存后重新显示。</span></label>
          <button class="text-button collection-self-start" type="button" :disabled="disabled" @click="removeSession(index)">移除此会话</button>
        </article>
        <button class="secondary-button collection-self-start" type="button" :disabled="disabled || auth.length >= 32 || auth.length >= hosts.length" @click="addSession">添加域名会话</button>
      </template>
    </div>
  </details>
</template>

<style scoped>
.collection-secret-field { display: flex; flex-direction: column; gap: 9px; min-width: 0; font-weight: 500; }
.uav-session-row { gap: 14px; }
</style>
