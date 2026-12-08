package app

import (
	"os"
	"path/filepath"
	"strings"
)

// recyclePage 持久化回收时每个普通文件的原始身份和索引版本。
type recyclePage struct {
	Name     string `json:"name"`     // 目录漫画内直属页名，单文件实体为空。
	Identity string `json:"identity"` // 打开句柄对应的卷与文件编号。
	Size     int64  `json:"size"`     // 入站时的实际文件字节数。
	ModTime  int64  `json:"modTime"`  // 入站时的纳秒修改时间。
}

// recyclePageMatches 核对文件仍为原清单身份及版本，避免删除新增或替换内容。
func recyclePageMatches(expected recyclePage, identity string, info os.FileInfo) bool {
	return expected.Identity == identity && expected.Size == info.Size() && expected.ModTime == info.ModTime().UnixNano()
}

// validateRecyclePayload 在恢复和永久清理前验证持久清单；部分清理只允许旧页缺失。
func validateRecyclePayload(root *os.Root, entry recycleEntry, partial bool) ([]recyclePage, error) {
	if len(entry.manifest) == 0 || len(entry.manifest) > 10000 {
		return nil, errRecycleUnsafe
	}
	if !entry.directory {
		if len(entry.manifest) != 1 || entry.manifest[0].Name != "" {
			return nil, errRecycleUnsafe
		}
		file, info, identity, err := openRecycleObject(root, entry.token, false)
		if err != nil {
			return nil, err
		}
		file.Close()
		if !recyclePageMatches(entry.manifest[0], identity, info) {
			return nil, errRecycleChanged
		}
		return entry.manifest, nil
	}
	expected := make(map[string]recyclePage, len(entry.manifest))
	for _, page := range entry.manifest {
		if page.Name == "" || page.Name == "." || filepath.Base(page.Name) != page.Name || strings.ContainsAny(page.Name, `/\`) || !isImage(page.Name) || page.Identity == "" || page.Size < 0 {
			return nil, errRecycleUnsafe
		}
		key := downloadPathKey(page.Name)
		if _, duplicate := expected[key]; duplicate {
			return nil, errRecycleUnsafe
		}
		expected[key] = page
	}
	current, _, _, err := recycleComicManifest(root, entry.token)
	if err != nil {
		return nil, err
	}
	if !partial && len(current) != len(expected) {
		return nil, errRecycleChanged
	}
	for _, page := range current {
		original, exists := expected[downloadPathKey(page.Name)]
		if !exists || original.Identity != page.Identity || original.Size != page.Size || original.ModTime != page.ModTime {
			return nil, errRecycleChanged
		}
	}
	return current, nil
}
