//go:build linux

package app

import (
	"bufio"
	"io"
	"os"
	"strconv"
	"strings"
)

const monitorProcLimit = 64 << 10 // 系统 proc 文本只读六十四 KiB，拒绝异常无限输出。

// readMonitorSystem 有界读取当前 Linux 命名空间中的系统累计 CPU 和可用内存。
func readMonitorSystem() (monitorRawSystem, []string) {
	result := monitorRawSystem{}
	warnings := []string{}
	cpu, err := os.Open("/proc/stat")
	if err == nil {
		reader := bufio.NewScanner(io.LimitReader(cpu, monitorProcLimit))
		if reader.Scan() {
			result.CPU = parseMonitorLinuxCPU(reader.Text())
		}
		if cpu.Close() != nil || reader.Err() != nil {
			result.CPU.Valid = false
		}
	}
	if !result.CPU.Valid {
		warnings = append(warnings, "当前运行环境的 CPU 计数不可用，使用率保持未知")
	}
	memory, err := os.Open("/proc/meminfo")
	if err == nil {
		data, readErr := io.ReadAll(io.LimitReader(memory, monitorProcLimit+1))
		closeErr := memory.Close()
		if readErr == nil && closeErr == nil && len(data) <= monitorProcLimit {
			result.MemoryTotal, result.MemoryAvailable, result.MemoryValid = parseMonitorLinuxMemory(string(data))
		}
	}
	if !result.MemoryValid {
		warnings = append(warnings, "当前运行环境的总内存或可用内存不可用，未用进程堆冒充系统内存")
	}
	return result, warnings
}

// parseMonitorLinuxCPU 读取总 CPU 的前八项累计时间，避免 guest 与 guest_nice 被重复相加。
func parseMonitorLinuxCPU(line string) monitorCPUCount {
	fields := strings.Fields(line)
	if len(fields) < 5 || fields[0] != "cpu" {
		return monitorCPUCount{}
	}
	result := monitorCPUCount{}
	for index := 1; index < min(len(fields), 9); index++ {
		value, err := strconv.ParseUint(fields[index], 10, 64)
		if err != nil || value > ^uint64(0)-result.Total {
			return monitorCPUCount{}
		}
		result.Total += value
		if index == 4 || index == 5 {
			result.Idle += value
		}
	}
	result.Valid = result.Total > 0 && result.Idle <= result.Total
	return result
}

// parseMonitorLinuxMemory 只接受系统提供的 MemAvailable，不把 MemFree 错当完整可用量。
func parseMonitorLinuxMemory(data string) (uint64, uint64, bool) {
	var total, available uint64
	foundTotal, foundAvailable := false, false
	for line := range strings.Lines(data) {
		fields := strings.Fields(line)
		if len(fields) == 0 || fields[0] != "MemTotal:" && fields[0] != "MemAvailable:" {
			continue
		}
		if len(fields) != 3 || fields[2] != "kB" {
			return 0, 0, false
		}
		value, err := strconv.ParseUint(fields[1], 10, 64)
		if err != nil || value > ^uint64(0)/1024 {
			return 0, 0, false
		}
		if fields[0] == "MemTotal:" {
			if foundTotal {
				return 0, 0, false
			}
			total, foundTotal = value*1024, true
		} else {
			if foundAvailable {
				return 0, 0, false
			}
			available, foundAvailable = value*1024, true
		}
	}
	return total, available, foundTotal && foundAvailable && total > 0 && available <= total
}
