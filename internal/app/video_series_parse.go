package app

import (
	"path"
	"regexp"
	"strconv"
	"strings"
)

// videoEpisodeMarker 仅匹配明确季集或集号，不将日期、画质与作品编号作为集号。
var videoEpisodeMarker = regexp.MustCompile(`(?i)s([0-9]{1,3})[ ._-]*e([0-9]{1,4})|([0-9]{1,3})x([0-9]{1,4})|第([0-9零〇一二两三四五六七八九十百千]{1,8})季[ ._-]*第?([0-9零〇一二两三四五六七八九十百千]{1,8})集`)

// videoSingleEpisodeMarker 补充识别有剧名或季目录上下文的E02、EP02及第02集。
var videoSingleEpisodeMarker = regexp.MustCompile(`(?i)ep?([0-9]{1,4})|第([0-9零〇一二两三四五六七八九十百千]{1,8})集`)

// videoSeasonDirectory 识别明确季目录，用于第02集这类不含季号的文件名。
var videoSeasonDirectory = regexp.MustCompile(`(?i)^(?:season[ ._-]*|s)([0-9]{1,3})$|^第([0-9零〇一二两三四五六七八九十百千]{1,8})季$`)

// videoReleaseGroup 删除题名前的发行组标签，不将其作为同库归组身份。
var videoReleaseGroup = regexp.MustCompile(`^\s*(?:\[[^\]]{1,120}\]|【[^】]{1,120}】)\s*`)

// videoExtraEpisodeMarker 识别中文范围和无分隔追加集号，防止多集合并文件被自动当成单集。
var videoExtraEpisodeMarker = regexp.MustCompile(`(?i)(?:[0-9]+x[0-9]+x[0-9]+|ep?[0-9]+\s*[-~+&,/]\s*[0-9]+|第[零〇一二两三四五六七八九十百千0-9]+\s*[-~至、,&/+]\s*[零〇一二两三四五六七八九十百千0-9]+集)`)

// parsedVideoEpisode 保存一次保守命名识别的结果，不构成文件发布或访问授权。
type parsedVideoEpisode struct {
	Title   string // 从文件、目录或已冻结下载意图得到的剧名。
	Season  int    // 明确季号或默认第一季。
	Episode int    // 确定的单集编号。
}

// parseVideoOrdinal 将有限阿拉伯数字或常见中文数字转换为非负整数，拒绝无意义数词序列。
func parseVideoOrdinal(value string) (int, bool) {
	if number, err := strconv.Atoi(value); err == nil {
		return number, number >= 0
	}
	digits := map[rune]int{'零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
	units := map[rune]int{'十': 10, '百': 100, '千': 1000}
	total, digit, lastUnit, hasDigit := 0, 0, 10000, false
	for _, char := range value {
		if next, ok := digits[char]; ok {
			if hasDigit && digit != 0 {
				return 0, false
			}
			digit, hasDigit = next, true
			continue
		}
		unit, ok := units[char]
		if !ok || unit >= lastUnit {
			return 0, false
		}
		if !hasDigit {
			if unit != 10 || total != 0 {
				return 0, false
			}
			digit = 1
		}
		total += digit * unit
		digit, hasDigit, lastUnit = 0, false, unit
	}
	if value == "" {
		return 0, false
	}
	return total + digit, true
}

// videoMarkerBoundary 确保ASCII标记不是作品编号或另一段数字的一部分，中文可直接紧邻标记。
func videoMarkerBoundary(value string, start int, end int) bool {
	if start > 0 {
		previous := value[start-1]
		if previous >= '0' && previous <= '9' || previous >= 'A' && previous <= 'Z' || previous >= 'a' && previous <= 'z' {
			return false
		}
	}
	if end < len(value) {
		next := value[end]
		if next >= '0' && next <= '9' || next >= 'A' && next <= 'Z' || next >= 'a' && next <= 'z' {
			return false
		}
	}
	return true
}

// cleanAutomaticSeriesTitle 清理明确季集前缀及常见发行组，不删除剧名中的中文与年份。
func cleanAutomaticSeriesTitle(value string) string {
	for {
		clean := videoReleaseGroup.ReplaceAllString(value, "")
		if clean == value {
			break
		}
		value = clean
	}
	value = strings.NewReplacer(".", " ", "_", " ").Replace(value)
	value = strings.Trim(value, " -[]【】()（）")
	title, valid := cleanVideoTitle(value, maxVideoSeriesTitle, false)
	if !valid {
		return ""
	}
	return title
}

// videoDirectoryContext 由最近的有效剧名目录和明确季目录补全分集上下文，跳过UUID与受管泛目录。
func videoDirectoryContext(relative string) (string, int, bool) {
	parts := strings.Split(path.Dir(relative), "/")
	season, hasSeason := 1, false
	for index := len(parts) - 1; index >= 0; index-- {
		part := parts[index]
		if part == "." || part == "" || validDownloadUUID(part) {
			continue
		}
		if matches := videoSeasonDirectory.FindStringSubmatch(part); matches != nil {
			number := matches[1]
			if number == "" {
				number = matches[2]
			}
			if parsed, valid := parseVideoOrdinal(number); valid && parsed <= maxVideoSeason {
				season, hasSeason = parsed, true
			}
			continue
		}
		switch strings.ToLower(part) {
		case "video", "videos", "complete", "media", "视频", "下载":
			continue
		}
		// 季包目录只取明确季标记之前的剧名，不将画质与Season后缀拼进身份。
		if marker := regexpVideoSeasonSuffix.FindStringSubmatchIndex(part); marker != nil {
			if !hasSeason {
				for group := 2; group <= 4; group += 2 {
					if marker[group] >= 0 {
						if parsed, valid := parseVideoOrdinal(part[marker[group]:marker[group+1]]); valid && parsed <= maxVideoSeason {
							season, hasSeason = parsed, true
						}
						break
					}
				}
			}
			part = part[:marker[0]]
		}
		if title := cleanAutomaticSeriesTitle(part); title != "" {
			return title, season, hasSeason
		}
	}
	return "", season, hasSeason
}

// regexpVideoSeasonSuffix 清除剧名目录末尾的明确季标记，避免每季建立不同剧集。
var regexpVideoSeasonSuffix = regexp.MustCompile(`(?i)[ ._-]+(?:s([0-9]{1,3})|season[ ._-]*([0-9]{1,3}))(?:$|[ ._-])`)

// parseVideoEpisodeName 只接受一个明确单集标记，ambiguous使来源标题回退也不能掩盖多集歧义。
func parseVideoEpisodeName(value string) (parsedVideoEpisode, bool, bool) {
	if collectionMultiEpisode.MatchString(value) || videoExtraEpisodeMarker.MatchString(value) {
		return parsedVideoEpisode{}, false, true
	}
	matches := videoEpisodeMarker.FindAllStringSubmatchIndex(value, 3)
	if len(matches) > 1 {
		return parsedVideoEpisode{}, false, true
	}
	if len(matches) == 1 {
		match := matches[0]
		if !videoMarkerBoundary(value, match[0], match[1]) {
			return parsedVideoEpisode{}, false, false
		}
		// 完整季集标记之外再出现独立集号时，不能静默忽略冲突的前缀或后缀。
		for _, extra := range videoSingleEpisodeMarker.FindAllStringIndex(value, -1) {
			if (extra[0] < match[0] || extra[1] > match[1]) && videoMarkerBoundary(value, extra[0], extra[1]) {
				return parsedVideoEpisode{}, false, true
			}
		}
		seasonText, episodeText := "", ""
		for group := 2; group <= 10; group += 4 {
			if match[group] >= 0 {
				seasonText, episodeText = value[match[group]:match[group+1]], value[match[group+2]:match[group+3]]
				break
			}
		}
		season, sOK := parseVideoOrdinal(seasonText)
		episode, eOK := parseVideoOrdinal(episodeText)
		if !sOK || !eOK || season > maxVideoSeason || episode < 1 || episode > maxVideoEpisode {
			return parsedVideoEpisode{}, false, true
		}
		return parsedVideoEpisode{Title: cleanAutomaticSeriesTitle(value[:match[0]]), Season: season, Episode: episode}, true, false
	}
	matches = videoSingleEpisodeMarker.FindAllStringSubmatchIndex(value, 3)
	validMatches := [][]int{}
	for _, match := range matches {
		if videoMarkerBoundary(value, match[0], match[1]) {
			validMatches = append(validMatches, match)
		}
	}
	if len(validMatches) != 1 {
		return parsedVideoEpisode{}, false, len(validMatches) > 1
	}
	match := validMatches[0]
	number := ""
	for group := 2; group <= 4; group += 2 {
		if match[group] >= 0 {
			number = value[match[group]:match[group+1]]
			break
		}
	}
	episode, valid := parseVideoOrdinal(number)
	if !valid || episode < 1 || episode > maxVideoEpisode {
		return parsedVideoEpisode{}, false, true
	}
	return parsedVideoEpisode{Title: cleanAutomaticSeriesTitle(value[:match[0]]), Season: 1, Episode: episode}, true, false
}

// identifyVideoEpisode 按冻结下载意图、明确文件名、已验证来源标题和季目录组合出唯一分集。
func identifyVideoEpisode(relative string, sourceTitle string, binding *DownloadSeries) (parsedVideoEpisode, bool) {
	name := strings.TrimSuffix(path.Base(relative), path.Ext(relative))
	parsed, found, ambiguous := parseVideoEpisodeName(name)
	if ambiguous {
		return parsedVideoEpisode{}, false
	}
	if !found && sourceTitle != "" {
		parsed, found, ambiguous = parseVideoEpisodeName(sourceTitle)
	}
	if !found || ambiguous {
		return parsedVideoEpisode{}, false
	}
	directoryTitle, directorySeason, hasSeason := videoDirectoryContext(relative)
	if !videoEpisodeMarker.MatchString(name) && hasSeason {
		parsed.Season = directorySeason
	}
	if parsed.Title == "" {
		parsed.Title = directoryTitle
	}
	if binding != nil {
		parsed.Title, parsed.Season = binding.Title, binding.SeasonNumber
	}
	if parsed.Title == "" {
		return parsedVideoEpisode{}, false
	}
	return parsed, true
}
