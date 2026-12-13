package collectionworker

import (
	"bytes"
	"compress/zlib"
	"encoding/base64"
	"errors"
)

// fixedBridgeProgram 压缩固定嵌入源码，给Windows解释器路径和参数预留命令行空间。
func fixedBridgeProgram(source string) (string, error) {
	var packed bytes.Buffer
	writer, err := zlib.NewWriterLevel(&packed, zlib.BestCompression)
	if err != nil {
		return "", errors.New("固定插件程序准备失败")
	}
	if _, err := writer.Write([]byte(source)); err != nil {
		return "", errors.New("固定插件程序准备失败")
	}
	if err := writer.Close(); err != nil {
		return "", errors.New("固定插件程序准备失败")
	}
	program := "import base64,zlib;exec(zlib.decompress(base64.b64decode('" + base64.StdEncoding.EncodeToString(packed.Bytes()) + "')))"
	if len(program) > 24000 {
		return "", errors.New("固定插件程序超过命令预算，请检查分发构建")
	}
	return program, nil
}
