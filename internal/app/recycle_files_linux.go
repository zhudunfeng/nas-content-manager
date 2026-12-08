package app

import (
	"fmt"
	"os"

	"golang.org/x/sys/unix"
)

// recycleIdentity 记录真实文件系统及 inode，防止失联后误操作换挂载的同名对象。
func recycleIdentity(file *os.File, unique bool) (string, error) {
	var stat unix.Stat_t
	if err := unix.Fstat(int(file.Fd()), &stat); err != nil {
		return "", err
	}
	if unique && stat.Mode&unix.S_IFMT == unix.S_IFREG && stat.Nlink != 1 {
		return "", errRecycleUnsafe
	}
	return fmt.Sprintf("%x:%x", stat.Dev, stat.Ino), nil
}

// recycleRename 使用两个已打开的目录句柄，同卷且禁止覆盖，失败时不复制。
func recycleRename(from *os.File, old string, to *os.File, next string) error {
	return unix.Renameat2(int(from.Fd()), old, int(to.Fd()), next, unix.RENAME_NOREPLACE)
}
