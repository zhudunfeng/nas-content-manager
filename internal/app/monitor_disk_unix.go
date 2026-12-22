//go:build linux || darwin || freebsd || openbsd || netbsd

package app

import (
	"fmt"

	"golang.org/x/sys/unix"
)

// readMonitorDisk 同时读取 Unix 总量、真实空闲与调用者可用量，不改变原可用空间检查逻辑。
func readMonitorDisk(path string) (uint64, uint64, uint64, error) {
	var stat unix.Statfs_t
	if err := unix.Statfs(path, &stat); err != nil {
		return 0, 0, 0, err
	}
	if stat.Bsize <= 0 || int64(stat.Bavail) < 0 {
		return 0, 0, 0, fmt.Errorf("文件系统容量计数无效")
	}
	block := uint64(stat.Bsize)
	if uint64(stat.Blocks) > ^uint64(0)/block || uint64(stat.Bfree) > ^uint64(0)/block || uint64(stat.Bavail) > ^uint64(0)/block {
		return 0, 0, 0, fmt.Errorf("文件系统容量超过可表示范围")
	}
	return uint64(stat.Blocks) * block, uint64(stat.Bfree) * block, uint64(stat.Bavail) * block, nil
}
