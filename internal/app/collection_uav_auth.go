package app

import (
	"context"
	"slices"

	"nas-content-manager/internal/collectioncontract"
)

// collectionUAVOptions 是浏览器可提交的选择，不定义任何会话字段以强制拒绝秘密注入。
type collectionUAVOptions struct {
	AccessMode string `json:"accessMode,omitempty"` // 空或anonymous为匿名，auto按保存会话，authenticated要求会话。
	Mirror     string `json:"mirror,omitempty"`     // 空为自动镜像，否则固定精确域名。
	Route      string `json:"route,omitempty"`      // 空或auto自动回退，否则固定播放线路。
	Resolution string `json:"resolution,omitempty"` // 空或highest为最高画质，其他值由共享契约校验。
}

// privateOptions 构造不含秘密的私有选项副本，避免复用浏览器可变对象。
func (input *collectionUAVOptions) privateOptions() *collectioncontract.UAVOptions {
	if input == nil {
		return nil
	}
	return &collectioncontract.UAVOptions{AccessMode: input.AccessMode, Mirror: input.Mirror, Route: input.Route, Resolution: input.Resolution}
}

// collectionUAVAuth 读取与来源当前版本绑定的不可变域名会话快照。
func (a *App) collectionUAVAuth(ctx context.Context, source CollectionSource) ([]collectioncontract.UAVAuth, string, error) {
	if source.Kind != "uav" || len(source.UAVAuthHosts) == 0 {
		return nil, "", nil
	}
	var ref string
	if err := a.db.QueryRowContext(ctx, "SELECT private_ref FROM collection_external_connections WHERE source_id=? AND revision=?", source.ID, source.Revision).Scan(&ref); err != nil {
		return nil, "", collectionProblem(409, "视频来源会话已变化，请刷新来源配置")
	}
	private, err := a.readCollectionPrivate(ref)
	if err != nil || len(private.UAVAuth) != len(source.UAVAuthHosts) || collectioncontract.ValidateUAVAuth(private.UAVAuth) != nil {
		return nil, "", collectionProblem(503, "视频来源私密会话不可用，请重新填写或恢复独立秘密备份")
	}
	for _, entry := range private.UAVAuth {
		if !slices.Contains(source.UAVAuthHosts, entry.Host) {
			return nil, "", collectionProblem(503, "视频来源会话配置不一致，请重新保存")
		}
	}
	return private.UAVAuth, ref, nil
}

// prepareCollectionUAVAuth 先写新私密快照，再由调用者事务切换引用，失败不改变生效会话。
func (a *App) prepareCollectionUAVAuth(ctx context.Context, old CollectionSource, input collectionSourceInput) (string, []string, bool, error) {
	if input.Kind != "uav" {
		if input.UAVAuth != nil || input.ClearUAVAuth {
			return "", nil, false, collectionProblem(400, "只有视频插件来源可配置视频会话")
		}
		return "", nil, false, nil
	}
	if input.ClearUAVAuth && input.UAVAuth != nil {
		return "", nil, false, collectionProblem(400, "清空视频会话时不能同时填写替换列表")
	}
	if input.ClearUAVAuth {
		return "", nil, false, nil
	}
	if input.UAVAuth == nil {
		_, ref, err := a.collectionUAVAuth(ctx, old)
		return ref, slices.Clone(old.UAVAuthHosts), false, err
	}
	if err := collectioncontract.ValidateUAVAuth(input.UAVAuth); err != nil {
		return "", nil, false, collectionProblem(400, err.Error())
	}
	if len(input.UAVAuth) == 0 {
		return "", nil, false, nil
	}
	ref, err := newDownloadUUID()
	if err != nil {
		return "", nil, false, err
	}
	if err = a.writeCollectionPrivate(ref, collectionPrivate{UAVAuth: slices.Clone(input.UAVAuth)}); err != nil {
		return "", nil, false, err
	}
	hosts := make([]string, 0, len(input.UAVAuth))
	for _, entry := range input.UAVAuth {
		hosts = append(hosts, entry.Host)
	}
	slices.Sort(hosts)
	return ref, hosts, true, nil
}

// collectionUAVOptionsForSource 只注入当前站点及固定镜像的会话，匿名访问不读取秘密。
func (a *App) collectionUAVOptionsForSource(ctx context.Context, source CollectionSource, site string, input *collectionUAVOptions) (*collectioncontract.UAVOptions, error) {
	options := input.privateOptions()
	if err := collectioncontract.ValidateUAVOptions(site, options); err != nil {
		return nil, collectionProblem(400, err.Error())
	}
	if options == nil || options.AccessMode == "" || options.AccessMode == "anonymous" {
		return options, nil
	}
	auth, _, err := a.collectionUAVAuth(ctx, source)
	if err != nil {
		return nil, err
	}
	for _, entry := range auth {
		if slices.Contains(collectioncontract.UAVSiteHosts(site), entry.Host) && (options.Mirror == "" || entry.Host == options.Mirror) {
			options.Auth = append(options.Auth, entry)
		}
	}
	if options.AccessMode == "authenticated" && len(options.Auth) == 0 {
		return nil, collectionProblem(409, "所选视频站点或镜像尚未配置会话，请编辑来源填写或改用匿名模式")
	}
	return options, nil
}
