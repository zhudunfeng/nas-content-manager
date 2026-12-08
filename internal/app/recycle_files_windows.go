package app

import (
	"fmt"
	"os"
	"path/filepath"

	"golang.org/x/sys/windows"
)

// recycleIdentity 记录实际卷编号和文件编号，拒绝替换及具有多个硬链接的普通文件。
func recycleIdentity(file *os.File, unique bool) (string, error) {
	var info windows.ByHandleFileInformation
	if err := windows.GetFileInformationByHandle(windows.Handle(file.Fd()), &info); err != nil {
		return "", err
	}
	if info.FileAttributes&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 ||
		unique && info.FileAttributes&windows.FILE_ATTRIBUTE_DIRECTORY == 0 && info.NumberOfLinks != 1 {
		return "", errRecycleUnsafe
	}
	return fmt.Sprintf("%x:%x:%x", info.VolumeSerialNumber, info.FileIndexHigh, info.FileIndexLow), nil
}

// recycleRename 核对两个父目录仍为原句柄，使用不覆盖且不复制的 Win32 写穿移动。
func recycleRename(from *os.File, old string, to *os.File, next string) error {
	for _, directory := range []*os.File{from, to} {
		opened, err := directory.Stat()
		current, currentErr := os.Lstat(directory.Name())
		if err != nil || currentErr != nil || isSnapshotReparsePoint(current) || !os.SameFile(opened, current) {
			return errRecycleUnsafe
		}
	}
	source, err := windows.UTF16PtrFromString(filepath.Join(from.Name(), old))
	if err != nil {
		return err
	}
	target, err := windows.UTF16PtrFromString(filepath.Join(to.Name(), next))
	if err != nil {
		return err
	}
	return windows.MoveFileEx(source, target, windows.MOVEFILE_WRITE_THROUGH)
}
