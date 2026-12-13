package collectionworker

import (
	"bytes"
	"compress/zlib"
	"encoding/base64"
	"errors"
	"strings"
)

// fixedBridgeProgram 压缩固定嵌入源码，给Windows解释器路径和参数预留命令行空间。
func fixedBridgeProgram(source string) (string, error) {
	var packed bytes.Buffer
	writer, err := zlib.NewWriterLevel(&packed, zlib.BestCompression)
	if err != nil {
		return "", errors.New("固定插件程序准备失败")
	}
	if _, err := writer.Write([]byte(compactFixedBridgeSource(source))); err != nil {
		return "", errors.New("固定插件程序准备失败")
	}
	if err := writer.Close(); err != nil {
		return "", errors.New("固定插件程序准备失败")
	}
	program := "import base64,zlib;exec(zlib.decompress(base64.b64decode('" + base64.StdEncoding.EncodeToString(packed.Bytes()) + "')))"
	if len(program) > 22000 {
		program = "import base64,zlib;exec(zlib.decompress(base64.b85decode('" + fixedBridgeBase85(packed.Bytes()) + "')))"
	}
	if len(program) > 24000 {
		return "", errors.New("固定插件程序超过命令预算，请检查分发构建")
	}
	return program, nil
}

// fixedBridgeBase85 使用Python固定RFC1924字母表，避免Windows命令中的引号和反斜杠膨胀。
func fixedBridgeBase85(data []byte) string {
	const alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~"
	var output strings.Builder
	for len(data) > 0 {
		count := min(4, len(data))
		var word uint32
		for index := 0; index < 4; index++ {
			word <<= 8
			if index < count {
				word |= uint32(data[index])
			}
		}
		var encoded [5]byte
		for index := 4; index >= 0; index-- {
			encoded[index] = alphabet[word%85]
			word /= 85
		}
		output.Write(encoded[:count+1])
		data = data[count:]
	}
	return output.String()
}

// compactFixedBridgeSource 仅精简固定源码的字符串外注释和独立单行文档字符串，保留原行号。
func compactFixedBridgeSource(source string) string {
	lines := strings.Split(source, "\n")
	// 发现多行字符串时保留全部原文，避免误删字符串中的内容。
	for _, line := range lines {
		for _, quote := range []string{"\"\"\"", "'''"} {
			if strings.Count(line, quote)%2 != 0 {
				return source
			}
		}
	}
	for index, line := range lines {
		trimmed := strings.TrimSpace(line)
		if strings.HasPrefix(trimmed, "#") || len(trimmed) >= 6 && (strings.HasPrefix(trimmed, "\"\"\"") && strings.HasSuffix(trimmed, "\"\"\"") || strings.HasPrefix(trimmed, "'''") && strings.HasSuffix(trimmed, "'''")) {
			lines[index] = ""
			continue
		}
		lines[index] = compactFixedBridgeLine(line)
	}
	return strings.Join(lines, "\n")
}

// compactFixedBridgeLine 只移除字符串外的注释；保持引号、转义及正则字面量原文。
func compactFixedBridgeLine(line string) string {
	var quote byte
	escaped := false
	for index := 0; index < len(line); index++ {
		char := line[index]
		if quote != 0 {
			if escaped {
				escaped = false
			} else if char == '\\' {
				escaped = true
			} else if char == quote {
				quote = 0
			}
		} else if char == '\'' || char == '"' {
			quote = char
		} else if char == '#' {
			return strings.TrimRight(line[:index], " \t\r")
		}
	}
	return line
}
