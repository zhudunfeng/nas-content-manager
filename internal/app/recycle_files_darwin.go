package app

import (
	"fmt"
	"os"

	"golang.org/x/sys/unix"
)

// recycleIdentity 记录卷与 inode，拒绝具有多个硬链接的普通文件。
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

// recycleRename 使用已打开父目录和排他标志进行同卷移动。
func recycleRename(from *os.File, old string, to *os.File, next string) error {
	return unix.RenameatxNp(int(from.Fd()), old, int(to.Fd()), next, unix.RENAME_EXCL)
}
