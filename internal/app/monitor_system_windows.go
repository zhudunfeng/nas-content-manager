//go:build windows

package app

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	monitorKernel32           = windows.NewLazySystemDLL("kernel32.dll")        // 仅从系统目录装载固定的 Windows 内核接口。
	monitorGetSystemTimes     = monitorKernel32.NewProc("GetSystemTimes")       // 读取系统累计空闲、内核和用户 CPU 时间。
	monitorGlobalMemoryStatus = monitorKernel32.NewProc("GlobalMemoryStatusEx") // 读取系统物理内存总量和可用量。
)

// monitorWindowsMemory 匹配 Windows MEMORYSTATUSEX 固定布局，仅用于受信系统调用。
type monitorWindowsMemory struct {
	Length                   uint32 // 当前结构字节数，调用前必须设置。
	MemoryLoad               uint32 // 系统报告的内存负载百分比，本实现不将近似值代替实际字节。
	TotalPhysical            uint64 // 总物理内存字节。
	AvailablePhysical        uint64 // 当前可用物理内存字节。
	TotalPageFile            uint64 // 系统或进程提交限制，不作为物理内存展示。
	AvailablePageFile        uint64 // 可提交字节，不作为物理内存展示。
	TotalVirtual             uint64 // 进程虚拟地址空间总量，不作为系统内存展示。
	AvailableVirtual         uint64 // 进程虚拟地址空间可用量，不作为系统内存展示。
	AvailableExtendedVirtual uint64 // 保留字段，按系统布局保留。
}

// readMonitorSystem 通过固定系统 API 读取 Windows 环境资源，不执行命令或访问用户凭据。
func readMonitorSystem() (monitorRawSystem, []string) {
	result := monitorRawSystem{}
	warnings := []string{}
	if monitorGetSystemTimes.Find() == nil {
		var idle, kernel, user windows.Filetime
		ok, _, _ := monitorGetSystemTimes.Call(uintptr(unsafe.Pointer(&idle)), uintptr(unsafe.Pointer(&kernel)), uintptr(unsafe.Pointer(&user)))
		if ok != 0 {
			kernelTime, userTime := monitorWindowsTime(kernel), monitorWindowsTime(user)
			if userTime <= ^uint64(0)-kernelTime {
				// Windows内核时间已包含空闲时间，总量只需内核加用户，不能再加一次idle。
				result.CPU = monitorCPUCount{Total: kernelTime + userTime, Idle: monitorWindowsTime(idle), Valid: true}
				result.CPU.Valid = result.CPU.Total > 0 && result.CPU.Idle <= result.CPU.Total
			}
		}
	}
	if !result.CPU.Valid {
		warnings = append(warnings, "当前运行环境的 CPU 计数不可用，使用率保持未知")
	}
	if monitorGlobalMemoryStatus.Find() == nil {
		memory := monitorWindowsMemory{}
		memory.Length = uint32(unsafe.Sizeof(memory))
		ok, _, _ := monitorGlobalMemoryStatus.Call(uintptr(unsafe.Pointer(&memory)))
		if ok != 0 && memory.TotalPhysical > 0 && memory.AvailablePhysical <= memory.TotalPhysical {
			result.MemoryTotal, result.MemoryAvailable, result.MemoryValid = memory.TotalPhysical, memory.AvailablePhysical, true
		}
	}
	if !result.MemoryValid {
		warnings = append(warnings, "当前运行环境的总内存或可用内存不可用，未用进程堆冒充系统内存")
	}
	return result, warnings
}

// monitorWindowsTime 将两个三十二位 FILETIME 字段无损组合为六十四位累计时间。
func monitorWindowsTime(value windows.Filetime) uint64 {
	return uint64(value.HighDateTime)<<32 | uint64(value.LowDateTime)
}
