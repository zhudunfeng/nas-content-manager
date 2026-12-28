package app

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
)

// uploadSessionMarker 是会话目录内只由服务端创建的持久身份标记名称。
const uploadSessionMarker = ".qiku-upload-session.json"

// uploadSessionOwner 冻结会话及三个工作目录的真实身份，重命名替换不能仅凭相同UUID接管。
type uploadSessionOwner struct {
	Version     int               `json:"version"`     // 会话归属标记格式版本。
	UploadID    string            `json:"uploadId"`    // 原服务端会话编号。
	Root        string            `json:"root"`        // 原上传根的目录身份。
	Directories map[string]string `json:"directories"` // 会话根和固定工作目录的真实身份。
}

// uploadDirectoryIdentity 通过固定根与打开句柄核验目录身份，不接受链接和重解析点。
func (m *uploadManager) uploadDirectoryIdentity(name string) (string, error) {
	if err := uploadCheckParents(m.root, name); err != nil {
		return "", err
	}
	before, err := m.root.Lstat(name)
	if err != nil || !before.IsDir() || isSnapshotReparsePoint(before) {
		return "", fmt.Errorf("上传工作目录身份不可确认")
	}
	directory, err := m.root.Open(name)
	if err != nil {
		return "", err
	}
	defer directory.Close()
	after, err := directory.Stat()
	if err != nil || !os.SameFile(before, after) {
		return "", fmt.Errorf("上传工作目录已替换")
	}
	return recycleIdentity(directory, false)
}

// prepareStaging 首次独占创建工作目录并同步冻结身份，存在的未知会话目录不会被接管。
func (m *uploadManager) prepareStaging(u Upload) error {
	base := "staging/" + u.ID
	if _, err := m.root.Lstat(base); err == nil {
		return m.checkStagingOwner(u)
	} else if !os.IsNotExist(err) {
		return fmt.Errorf("上传会话目录不可读取")
	}
	if err := m.root.Mkdir(base, 0700); err != nil {
		return fmt.Errorf("上传会话目录不能独占创建")
	}
	owner := uploadSessionOwner{Version: 1, UploadID: u.ID, Root: u.rootIdentity, Directories: map[string]string{}}
	for _, relative := range []string{"", "parts", "receiving", "prepared"} {
		name := base
		if relative != "" {
			name += "/" + relative
			if err := m.root.Mkdir(name, 0700); err != nil {
				return fmt.Errorf("上传工作子目录不能独占创建")
			}
		}
		identity, err := m.uploadDirectoryIdentity(name)
		if err != nil {
			return err
		}
		owner.Directories[relative] = identity
	}
	data, err := json.Marshal(owner)
	if err != nil {
		return err
	}
	marker, err := m.root.OpenFile(base+"/"+uploadSessionMarker, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return fmt.Errorf("上传会话身份标记不能独占创建")
	}
	_, err = marker.Write(data)
	err = errors.Join(err, marker.Sync(), marker.Close())
	if err == nil {
		err = syncUploadDirectory(m.root, base)
	}
	if err == nil {
		err = syncUploadDirectory(m.root, "staging")
	}
	return err
}

// checkStagingOwner 每次写入、整理或删除前核对持久身份，成品发布后允许prepared已被整体移动。
func (m *uploadManager) checkStagingOwner(u Upload) error {
	base := "staging/" + u.ID
	name := base + "/" + uploadSessionMarker
	if err := uploadCheckParents(m.root, name); err != nil {
		return err
	}
	info, err := m.root.Lstat(name)
	if err != nil || !info.Mode().IsRegular() || isSnapshotReparsePoint(info) || info.Size() > 4096 {
		return fmt.Errorf("上传会话归属标记缺失或身份发生变化")
	}
	marker, err := m.openRegular(name, info.Size())
	if err != nil {
		return fmt.Errorf("上传会话归属标记不可确认")
	}
	data, err := io.ReadAll(io.LimitReader(marker, 4097))
	marker.Close()
	var owner uploadSessionOwner
	if err != nil || len(data) > 4096 || json.Unmarshal(data, &owner) != nil || owner.Version != 1 || owner.UploadID != u.ID || owner.Root != u.rootIdentity || len(owner.Directories) != 4 {
		return fmt.Errorf("上传会话归属标记无效")
	}
	for _, relative := range []string{"", "parts", "receiving", "prepared"} {
		directory := base
		if relative != "" {
			directory += "/" + relative
		}
		if relative == "prepared" && (u.State == "publishing" || u.State == "published" || u.Stage == "publishing") {
			if _, err = m.root.Lstat(directory); os.IsNotExist(err) {
				continue
			}
		}
		identity, e := m.uploadDirectoryIdentity(directory)
		if e != nil || owner.Directories[relative] == "" || owner.Directories[relative] != identity {
			return fmt.Errorf("上传会话或工作目录身份已替换，已停止操作")
		}
	}
	return nil
}

// clearPrepared 在归属校验后只删除自有合并内容，保留冻结的prepared目录身份供重启核对。
func (m *uploadManager) clearPrepared(u Upload) error {
	if err := m.stagingOwned(u); err != nil {
		return err
	}
	base := "staging/" + u.ID + "/prepared"
	directory, err := m.root.Open(base)
	if err != nil {
		return err
	}
	defer directory.Close()
	for {
		entries, e := directory.ReadDir(256)
		if e != nil && e != io.EOF {
			return e
		}
		for _, entry := range entries {
			if err = m.root.RemoveAll(base + "/" + entry.Name()); err != nil {
				return err
			}
		}
		if e == io.EOF || len(entries) == 0 {
			if err = syncUploadDirectory(m.root, base); err != nil {
				return err
			}
			_, err = m.app.db.ExecContext(m.app.ctx, "DELETE FROM upload_file_outputs WHERE file_id IN (SELECT id FROM upload_files WHERE upload_id=?)", u.ID)
			return err
		}
	}
}
