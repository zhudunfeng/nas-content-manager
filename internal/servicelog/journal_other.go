//go:build !windows

package servicelog

import "os"

// journalReparsePoint 用文件模式识别非Windows上的符号链接。
func journalReparsePoint(info os.FileInfo) bool {
	return info.Mode()&os.ModeSymlink != 0
}
