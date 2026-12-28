/** 转换后台状态为稳定的中文标签。 */
export function jobLabel(value: string): string {
  return ({ queued: '等待中', running: '处理中', completed: '已完成', failed: '失败', cancelled: '已取消', scanning: '扫描中', ready: '可用', idle: '就绪', offline: '离线' } as Record<string, string>)[value] || value
}

/** 转换后台任务类型为稳定的中文标签。 */
export function jobTypeLabel(value: string): string {
  return ({ scan: '目录扫描', enrich: '衍生处理', transcode: 'AVI 转 MP4' } as Record<string, string>)[value] || '后台任务'
}
