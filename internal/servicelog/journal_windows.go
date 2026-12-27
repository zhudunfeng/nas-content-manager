//go:build windows

package servicelog

import (
	"os"
	"syscall"
)

// journalReparsePoint 拒绝所有Windows重解析点，包括仍报告普通文件模式的去重文件。
func journalReparsePoint(info os.FileInfo) bool {
	data, ok := info.Sys().(*syscall.Win32FileAttributeData)
	return !ok || data.FileAttributes&syscall.FILE_ATTRIBUTE_REPARSE_POINT != 0
}
