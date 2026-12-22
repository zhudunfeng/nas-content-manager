//go:build windows

package app

import "golang.org/x/sys/windows"

// readMonitorDisk 通过现有 Windows 系统接口同时读取调用者可见总容量、真实空闲与可用容量。
func readMonitorDisk(path string) (uint64, uint64, uint64, error) {
	pointer, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return 0, 0, 0, err
	}
	var available, total, free uint64
	err = windows.GetDiskFreeSpaceEx(pointer, &available, &total, &free)
	return total, free, available, err
}
