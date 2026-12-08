//go:build !linux && !windows && !darwin

package app

import "os"

// recycleIdentity 在尚未支持持久文件身份的平台拒绝破坏性操作。
func recycleIdentity(file *os.File, unique bool) (string, error) { return "", errRecycleUnsafe }

// recycleRename 在没有受支持排他重命名的平台拒绝移动。
func recycleRename(from *os.File, old string, to *os.File, next string) error {
	return errRecycleUnsafe
}
