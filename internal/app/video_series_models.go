package app

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"strings"
	"unicode"
	"unicode/utf8"
)

const (
	maxVideoSeriesTitle  = 160  // 剧集标题最多160个Unicode字符。
	maxVideoEpisodeTitle = 240  // 单集补充标题最多240个Unicode字符。
	maxVideoSeason       = 999  // 季号范围0至999，0表示特别篇。
	maxVideoEpisode      = 9999 // 单集编号范围1至9999。
)

// VideoSeries 表示同一媒体库内共享的剧集资料，所有统计均应用实时媒体权限。
type VideoSeries struct {
	ID           int64  `json:"id"`           // 剧集唯一编号。
	LibraryID    int64  `json:"libraryId"`    // 所属视频媒体库。
	Title        string `json:"title"`        // 管理员确认或自动识别的剧集名称。
	Revision     int64  `json:"revision"`     // 名称修改的并发修订。
	EpisodeCount int64  `json:"episodeCount"` // 当前可见且未缺失的分集文件数量。
	SeasonCount  int64  `json:"seasonCount"`  // 当前可见的不同季数量。
	CoverURL     string `json:"coverUrl"`     // 第一个可见分集的鉴权封面地址。
	UpdatedAt    string `json:"updatedAt"`    // UTC最近剧集或归属变更时间。
}

// VideoEpisode 是原视频内容的公开分集元数据，个人观看进度仍由原item承载。
type VideoEpisode struct {
	SeriesID       int64  `json:"seriesId"`       // 所属剧集编号。
	SeriesTitle    string `json:"seriesTitle"`    // 所属剧集展示名称。
	SeasonNumber   int    `json:"seasonNumber"`   // 季号，0表示特别篇。
	EpisodeNumber  int    `json:"episodeNumber"`  // 季内集号。
	EpisodeTitle   string `json:"episodeTitle"`   // 可选的单集补充标题。
	MetadataSource string `json:"metadataSource"` // auto自动识别或manual人工确认。
}

// VideoSeason 汇总某剧集下可见分集的季号与数量，详情正文另行分页。
type VideoSeason struct {
	SeasonNumber int   `json:"seasonNumber"` // 季号，0表示特别篇。
	EpisodeCount int64 `json:"episodeCount"` // 当前可见分集文件数量。
}

// DownloadSeries 是下载添加时冻结的可选剧名和季号，不按文件索引猜测集号。
type DownloadSeries struct {
	Title        string `json:"title"`        // 明确指定的剧集名称。
	SeasonNumber int    `json:"seasonNumber"` // 对该任务识别出的单集使用的季号。
}

// UnmarshalJSON 严格解析两项必填字段，拒绝重复、未知、缺失、空值和非整数季号。
func (series *DownloadSeries) UnmarshalJSON(data []byte) error {
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return errors.New("剧集下载参数格式无效")
	}
	seen := map[string]bool{}
	var value DownloadSeries
	for decoder.More() {
		keyToken, readErr := decoder.Token()
		key, valid := keyToken.(string)
		if readErr != nil || !valid || seen[key] {
			return errors.New("剧集下载参数字段重复或无效")
		}
		seen[key] = true
		var raw json.RawMessage
		if decoder.Decode(&raw) != nil || bytes.Equal(bytes.TrimSpace(raw), []byte("null")) {
			return errors.New("剧集下载参数不能为空")
		}
		switch key {
		case "title":
			err = json.Unmarshal(raw, &value.Title)
		case "seasonNumber":
			err = json.Unmarshal(raw, &value.SeasonNumber)
		default:
			return errors.New("剧集下载参数包含未知字段")
		}
		if err != nil {
			return errors.New("剧集下载参数类型无效")
		}
	}
	if _, err = decoder.Token(); err != nil || !seen["title"] || !seen["seasonNumber"] {
		return errors.New("请提供完整剧名与季号")
	}
	if _, err = decoder.Token(); err != io.EOF {
		return errors.New("剧集下载参数存在尾随内容")
	}
	*series = value
	return nil
}

// cleanVideoTitle 统一裁剪并折叠空白，限制Unicode长度且拒绝控制字符。
func cleanVideoTitle(value string, limit int, allowEmpty bool) (string, bool) {
	if !utf8.ValidString(value) {
		return "", false
	}
	for _, character := range value {
		if unicode.IsControl(character) {
			return "", false
		}
	}
	value = strings.Join(strings.Fields(value), " ")
	length := utf8.RuneCountInString(value)
	return value, length <= limit && (allowEmpty || length > 0)
}

// normalizeDownloadSeries 验证并复制冻结归组意图，省略字段保持普通下载兼容。
func normalizeDownloadSeries(series *DownloadSeries, contentType string) (*DownloadSeries, error) {
	if series == nil {
		return nil, nil
	}
	title, valid := cleanVideoTitle(series.Title, maxVideoSeriesTitle, false)
	if contentType != "video" || !valid || series.SeasonNumber < 0 || series.SeasonNumber > maxVideoSeason {
		return nil, errors.New("仅视频下载可指定剧集，剧名需为1至160字，季号需为0至999")
	}
	return &DownloadSeries{Title: title, SeasonNumber: series.SeasonNumber}, nil
}

// sameDownloadSeries 比较已接受与重复请求的不可变归组意图，省略和明确填写不能混用。
func sameDownloadSeries(first *DownloadSeries, second *DownloadSeries) bool {
	return first == nil && second == nil || first != nil && second != nil && *first == *second
}
