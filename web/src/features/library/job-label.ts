/** 转换后台状态为稳定的中文标签。 */
export function jobLabel(value: string): string {
  return ({ queued: '等待中', running: '处理中', completed: '已完成', failed: '失败', cancelled: '已取消', scanning: '扫描中', ready: '可用', idle: '就绪', offline: '离线' } as Record<string, string>)[value] || value
}
