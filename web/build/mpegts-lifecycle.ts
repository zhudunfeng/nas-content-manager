import { createHash } from 'node:crypto'
import { readFileSync, realpathSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname } from 'node:path'
import type { OnLoadArgs, OnLoadResult, Plugin as EsbuildPlugin, PluginBuild } from 'esbuild'
import { normalizePath } from 'vite'
import type { Plugin } from 'vite'

/** 补丁只适用于已经核对源码的固定上游版本，升级必须重新审核。 */
const supportedVersion: string = '1.8.2'
/** npm 锁定包中原始 dist/mpegts.js 的完整字节摘要，变化时停止构建。 */
const upstreamSHA256: string = 'bda31748736a69cb610c2edf4623e633f1f4f47b5bda83668c8d287e51b0c3a8'
/** 唯一对应 SeekingHandler.destroy 的上游片段，不按压缩变量名猜测所有 destroy。 */
const destroyFragment: string = 'prototype.destroy=function(){this._idr_sample_list.clear()'
/** 销毁先废弃 seek 记录，使已排队的 poll 通过上游已有空值门禁退出。 */
const guardedDestroyFragment: string = 'prototype.destroy=function(){this._seek_request_record_clocktime=null,this._idr_sample_list.clear()'
/** 从当前构建模块定位锁定依赖，不依赖调用命令的工作目录。 */
const requireFromBuild: NodeJS.Require = createRequire(import.meta.url)
/** 依赖真实入口，生产转换与开发预构建必须处理同一个文件。 */
const entryPath: string = realpathSync(requireFromBuild.resolve('mpegts.js'))
/** 对路径分隔符做兼容后再精确匹配入口，不处理其他依赖或代理模块。 */
const normalizedEntryPath: string = normalizePath(entryPath)
/** 上游版本来源，运行时不导入带浏览器全局对象的播放器。 */
const packagePath: string = requireFromBuild.resolve('mpegts.js/package.json')

/** 同时核对版本、原始内容摘要和唯一替换点，任何漂移都明确终止构建。 */
export function patchMpegtsLifecycle(source: string): string {
  const metadata: unknown = JSON.parse(readFileSync(packagePath, 'utf8'))
  if (typeof metadata !== 'object' || metadata === null || !('version' in metadata) || metadata.version !== supportedVersion) {
    throw new Error('视频流兼容补丁拒绝未审核的 mpegts.js 版本，请重新核对上游销毁逻辑。')
  }
  const digest: string = createHash('sha256').update(source, 'utf8').digest('hex')
  if (digest !== upstreamSHA256 || source.split(destroyFragment).length !== 2) {
    throw new Error('视频流兼容补丁的上游摘要或销毁片段不匹配，已停止构建。')
  }
  return source.replace(destroyFragment, guardedDestroyFragment)
}

/** 校验磁盘上的固定依赖，即使本轮构建尚未访问按需视频分包也不跳过检查。 */
function verifyUpstream(): void {
  patchMpegtsLifecycle(readFileSync(entryPath, 'utf8'))
}

/** 在 Rollup 的 CommonJS 转换前，仅修复固定上游入口的销毁竞态。 */
export function mpegtsLifecyclePlugin(): Plugin {
  /** 记录生产构建是否确实转换入口，避免路径漂移时静默发布未修复代码。 */
  let transformed: boolean = false
  return {
    // 构建诊断名称同时描述补丁作用和固定版本。
    name: 'qiku-mpegts-1.8.2-seek-destroy',
    // 必须先于 CommonJS 改写压缩入口，才能执行精确片段校验。
    enforce: 'pre',
    // 开发依赖使用下面的 esbuild 预构建插件，保留正常 CJS 转换。
    apply: 'build',
    /** 每轮构建重置命中状态并在读取业务入口前检查依赖。 */
    buildStart(): void {
      transformed = false
      verifyUpstream()
    },
    /** 只转换依赖真实入口，虚拟模块和附加查询模块均不能误命中。 */
    transform(source: string, id: string): string | null {
      if (normalizePath(id) !== normalizedEntryPath) return null
      const patched: string = patchMpegtsLifecycle(source)
      transformed = true
      return patched
    },
    /** 已成功编译但没有命中入口时拒绝发布，要求重新审查依赖解析路径。 */
    buildEnd(error?: Error): void {
      if (!error && !transformed) throw new Error('视频流兼容补丁未命中锁定入口，已停止发布构建。')
    },
  }
}

/** 给开发依赖预构建提供相同校验和补丁，保持 mpegts.js 的 CJS 正常转换。 */
export function mpegtsLifecyclePrebundlePlugin(): EsbuildPlugin {
  return {
    // 开发和生产共用同一固定版本补丁标识，配置变化也会刷新 Vite 缓存。
    name: 'qiku-mpegts-1.8.2-seek-destroy',
    /** 注册精确依赖读取钩子，不修改 node_modules 中的任何字节。 */
    setup(build: PluginBuild): void {
      build.onStart(verifyUpstream)
      // 只读取包的正式 dist 入口，其他 CommonJS 依赖仍由 Vite/esbuild 处理。
      build.onLoad({ filter: /[\\/]mpegts\.js[\\/]dist[\\/]mpegts\.js$/ }, (args: OnLoadArgs): OnLoadResult | null => {
        if (normalizePath(realpathSync(args.path)) !== normalizedEntryPath) return null
        return {
          // 与生产转换使用同一实现，开发不能遗漏销毁门禁。
          contents: patchMpegtsLifecycle(readFileSync(args.path, 'utf8')),
          // 上游正式入口是 JavaScript，继续交给 esbuild 转换 CommonJS。
          loader: 'js',
          // 保留上游相对依赖的标准解析目录。
          resolveDir: dirname(args.path),
        }
      })
    },
  }
}
