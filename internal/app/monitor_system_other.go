//go:build !linux && !windows

package app

// readMonitorSystem 在未实现的平台保持系统指标未知，仍允许查看服务与进程指标。
func readMonitorSystem() (monitorRawSystem, []string) {
	return monitorRawSystem{}, []string{"当前平台暂不支持系统 CPU 与内存采集，仍可查看服务状态、进程堆和可读取的存储容量"}
}
