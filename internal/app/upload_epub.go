package app

import (
	"archive/zip"
	"context"
	"encoding/xml"
	"fmt"
	"io"
	"net/url"
	"path"
	"strings"
	"unicode"
)

// uploadEPUBResource 保存书籍目录中与归档条目绑定的有界资源引用。
type uploadEPUBResource struct {
	name      string // 归档内规范路径。
	mediaType string // 目录声明的资源类型。
}

// walkUploadEPUBXML 逐令牌验证单根XML、深度及数量预算，不解析外部实体或加载整个文档树。
func walkUploadEPUBXML(ctx context.Context, entry *zip.File, maxBytes uint64, root xml.Name, visit func(xml.Token, []xml.Name) error) error {
	if entry == nil || entry.FileInfo().IsDir() || entry.UncompressedSize64 > maxBytes {
		return fmt.Errorf("EPUB书籍结构缺失或超过XML预算")
	}
	reader, err := entry.Open()
	if err != nil {
		return fmt.Errorf("EPUB书籍结构不可读取")
	}
	defer reader.Close()
	decoder := xml.NewDecoder(uploadContextReader{ctx, io.LimitReader(reader, int64(maxBytes)+1)})
	stack := []xml.Name{}
	roots := 0
	for count := 0; ; count++ {
		if count > 200000 {
			return fmt.Errorf("EPUB书籍结构超过XML令牌预算")
		}
		token, e := decoder.Token()
		if e == io.EOF {
			if roots != 1 || len(stack) != 0 {
				return fmt.Errorf("EPUB书籍结构XML不完整")
			}
			return nil
		}
		if e != nil {
			return fmt.Errorf("EPUB书籍结构XML无效")
		}
		switch value := token.(type) {
		case xml.StartElement:
			if len(stack) == 0 {
				roots++
				if roots != 1 || value.Name != root {
					return fmt.Errorf("EPUB书籍结构根元素无效")
				}
			}
			if len(stack) >= 64 {
				return fmt.Errorf("EPUB书籍结构嵌套超过64层")
			}
			seen := map[xml.Name]bool{}
			for _, attribute := range value.Attr {
				if seen[attribute.Name] {
					return fmt.Errorf("EPUB书籍结构含重复属性")
				}
				seen[attribute.Name] = true
			}
			stack = append(stack, value.Name)
		case xml.CharData:
			if len(stack) == 0 && strings.TrimSpace(string(value)) != "" {
				return fmt.Errorf("EPUB书籍结构含根外正文")
			}
		}
		if err = visit(token, stack); err != nil {
			return err
		}
		if _, ok := token.(xml.EndElement); ok {
			stack = stack[:len(stack)-1]
		}
	}
}

// uploadEPUBAttribute 只读取无命名空间的协议属性，避免同名扩展属性改变书籍引用。
func uploadEPUBAttribute(element xml.StartElement, name string) string {
	for _, attribute := range element.Attr {
		if attribute.Name.Space == "" && attribute.Name.Local == name {
			return attribute.Value
		}
	}
	return ""
}

// uploadEPUBReference 把目录中的相对URL绑定到现有本地归档资源，拒绝远程和越界引用。
func uploadEPUBReference(base, reference string, entries map[string]*zip.File) (string, error) {
	parsed, err := url.Parse(reference)
	if err != nil || reference == "" || parsed.IsAbs() || parsed.Host != "" || parsed.User != nil || parsed.Opaque != "" || parsed.RawQuery != "" || parsed.Fragment != "" || strings.HasPrefix(parsed.Path, "/") || strings.ContainsAny(parsed.Path, "\\:\x00") {
		return "", fmt.Errorf("EPUB书籍目录含非本地或无效资源引用")
	}
	for _, c := range parsed.Path {
		if unicode.IsControl(c) {
			return "", fmt.Errorf("EPUB书籍目录含控制字符")
		}
	}
	name := path.Join(path.Dir(base), parsed.Path)
	entry := entries[name]
	if parsed.Path == "" || name == ".." || strings.HasPrefix(name, "../") || entry == nil || entry.FileInfo().IsDir() {
		return "", fmt.Errorf("EPUB书籍目录引用了缺失或越界资源")
	}
	return name, nil
}

// validateUploadEPUBReadingDocument 完整检查书脊引用的XHTML或SVG，至少具有可阅读正文节点。
func validateUploadEPUBReadingDocument(ctx context.Context, entry *zip.File, mediaType string) error {
	root := xml.Name{Space: "http://www.w3.org/1999/xhtml", Local: "html"}
	if mediaType == "image/svg+xml" {
		root = xml.Name{Space: "http://www.w3.org/2000/svg", Local: "svg"}
	} else if mediaType != "application/xhtml+xml" {
		return fmt.Errorf("EPUB书脊正文类型不受支持")
	}
	bodyCount, content := 0, false
	err := walkUploadEPUBXML(ctx, entry, 32<<20, root, func(token xml.Token, stack []xml.Name) error {
		if start, ok := token.(xml.StartElement); ok {
			if root.Local == "svg" && len(stack) > 1 {
				content = true
			}
			if root.Local == "html" && start.Name.Local == "body" {
				if len(stack) != 2 || start.Name.Space != root.Space {
					return fmt.Errorf("EPUB正文body位置或命名空间无效")
				}
				bodyCount++
			}
			if len(stack) > 2 && stack[1] == (xml.Name{Space: root.Space, Local: "body"}) {
				content = true
			}
		}
		if text, ok := token.(xml.CharData); ok && len(stack) >= 2 && stack[1] == (xml.Name{Space: root.Space, Local: "body"}) && strings.TrimSpace(string(text)) != "" {
			content = true
		}
		return nil
	})
	if err != nil {
		return err
	}
	if !content || root.Local == "html" && bodyCount != 1 {
		return fmt.Errorf("EPUB书脊没有可阅读正文")
	}
	return nil
}

// validateUploadEPUBPackage 验证原阅读器会选择的主OPF、清单、书脊与每个唯一正文文档。
func validateUploadEPUBPackage(ctx context.Context, entries map[string]*zip.File) error {
	const opfSpace = "http://www.idpf.org/2007/opf"
	const containerSpace = "urn:oasis:names:tc:opendocument:xmlns:container"
	packagePath := ""
	rootfiles, rootfileGroups := 0, 0
	err := walkUploadEPUBXML(ctx, entries["META-INF/container.xml"], 1<<20, xml.Name{Space: containerSpace, Local: "container"}, func(token xml.Token, stack []xml.Name) error {
		start, ok := token.(xml.StartElement)
		if !ok {
			return nil
		}
		if start.Name.Local == "rootfiles" {
			if len(stack) != 2 || start.Name.Space != containerSpace {
				return fmt.Errorf("EPUB容器rootfiles位置或命名空间无效")
			}
			rootfileGroups++
		}
		if start.Name.Local != "rootfile" {
			return nil
		}
		// 原阅读器选择全文第一个rootfile，因此不能忽略提前出现的非规范同名节点。
		if len(stack) != 3 || stack[1] != (xml.Name{Space: containerSpace, Local: "rootfiles"}) || start.Name.Space != containerSpace {
			return fmt.Errorf("EPUB容器rootfile位置或命名空间无效")
		}
		rootfiles++
		if rootfiles == 1 {
			var e error
			packagePath, e = uploadEPUBReference("container.xml", uploadEPUBAttribute(start, "full-path"), entries)
			if e != nil || !strings.HasSuffix(strings.ToLower(packagePath), ".opf") || uploadEPUBAttribute(start, "media-type") != "application/oebps-package+xml" {
				return fmt.Errorf("EPUB主容器未指向有效书籍目录")
			}
		}
		return nil
	})
	if err != nil {
		return err
	}
	if packagePath == "" || rootfileGroups != 1 {
		return fmt.Errorf("EPUB缺少主书籍目录")
	}
	resources := map[string]uploadEPUBResource{}
	resourcePaths := map[string]bool{}
	spine := []string{}
	metadataCount, manifestCount, spineCount := 0, 0, 0
	err = walkUploadEPUBXML(ctx, entries[packagePath], 1<<20, xml.Name{Space: opfSpace, Local: "package"}, func(token xml.Token, stack []xml.Name) error {
		start, ok := token.(xml.StartElement)
		if !ok {
			return nil
		}
		switch start.Name.Local {
		case "metadata", "manifest", "spine":
			// 原阅读器按全文首个同名节点读取，所有关键节点必须唯一且位于package直属位置。
			if len(stack) != 2 || start.Name.Space != opfSpace {
				return fmt.Errorf("EPUB主目录关键节点位置或命名空间无效")
			}
			if start.Name.Local == "metadata" {
				metadataCount++
			}
			if start.Name.Local == "manifest" {
				manifestCount++
			}
			if start.Name.Local == "spine" {
				spineCount++
			}
		case "item":
			if len(stack) != 3 || stack[1] != (xml.Name{Space: opfSpace, Local: "manifest"}) || start.Name.Space != opfSpace {
				return fmt.Errorf("EPUB资源项目位置或命名空间无效")
			}
		case "itemref":
			if len(stack) != 3 || stack[1] != (xml.Name{Space: opfSpace, Local: "spine"}) || start.Name.Space != opfSpace {
				return fmt.Errorf("EPUB阅读书脊项目位置或命名空间无效")
			}
		}
		if len(stack) == 3 && stack[1] == (xml.Name{Space: opfSpace, Local: "manifest"}) && start.Name.Local == "item" {
			id := uploadEPUBAttribute(start, "id")
			mediaType := uploadEPUBAttribute(start, "media-type")
			name, e := uploadEPUBReference(packagePath, uploadEPUBAttribute(start, "href"), entries)
			if e != nil || id == "" || len(id) > 512 || len(strings.Fields(id)) != 1 || mediaType == "" || resources[id].name != "" || resourcePaths[name] {
				return fmt.Errorf("EPUB资源清单编号、类型或引用无效")
			}
			resources[id] = uploadEPUBResource{name, mediaType}
			resourcePaths[name] = true
		}
		if len(stack) == 3 && stack[1] == (xml.Name{Space: opfSpace, Local: "spine"}) && start.Name.Local == "itemref" {
			spine = append(spine, uploadEPUBAttribute(start, "idref"))
		}
		return nil
	})
	if err != nil {
		return err
	}
	if metadataCount != 1 || manifestCount != 1 || spineCount != 1 || len(resources) == 0 || len(spine) == 0 || len(resources) > 5000 || len(spine) > 5000 {
		return fmt.Errorf("EPUB缺少有效资源清单或阅读书脊")
	}
	checked := map[string]bool{}
	for _, id := range spine {
		resource := resources[id]
		if resource.name == "" {
			return fmt.Errorf("EPUB书脊引用了不存在的清单编号")
		}
		if !checked[resource.name] {
			if err = validateUploadEPUBReadingDocument(ctx, entries[resource.name], resource.mediaType); err != nil {
				return err
			}
			checked[resource.name] = true
		}
	}
	return nil
}
