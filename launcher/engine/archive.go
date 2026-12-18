package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"github.com/unknown321/datfpk/fpk"
	"github.com/unknown321/datfpk/qar"
	"github.com/unknown321/datfpk/util"
	"github.com/unknown321/hashing"
	"io"
	"os"
	"regexp"
	"sort"
	"strings"
	"unicode/utf8"
)

const maxManifest = 4 << 20

var standalone = regexp.MustCompile(`^/Assets/tpp/script/(lib/(Tpp|TppDefine|TppEnemy|TppMain|TppMission|TppPlayer|TppRevenge|DamageParameterTables|script_loader)|list/TppMissionList)\.lua$`)
var scene = regexp.MustCompile(`^/Assets/tpp/level/mission2/story/(s[0-9]{5})/([A-Za-z0-9_]+)\.lua$`)
var bundle = regexp.MustCompile(`^/Assets/tpp/pack/mission2/story/(s[0-9]{5})/(s[0-9]{5})_area([0-9]{2})?\.fpkd$`)

func allowed(ed edit) bool {
	if ed.Pack == "" {
		return standalone.MatchString(ed.Path)
	}
	s := scene.FindStringSubmatch(ed.Path)
	b := bundle.FindStringSubmatch(ed.Pack)
	return len(s) > 0 && len(b) > 0 && s[1] == b[1] && b[1] == b[2] && strings.HasPrefix(s[2], s[1]+"_")
}

type change struct {
	Offset, Delete int
	Add            []byte
}
type edit struct {
	Path, Pack, Old, New string
	Edits                []change
}

func hash(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	h := sha256.New()
	_, err = io.Copy(h, file)
	return fmt.Sprintf("%x", h.Sum(nil)), err
}
func sha(b []byte) string { return fmt.Sprintf("%x", sha256.Sum256(b)) }
func (ed edit) replace(src []byte) ([]byte, error) {
	in := bytes.ReplaceAll(src, []byte("\r\n"), []byte("\n"))
	if sha(in) != ed.Old {
		return nil, fmt.Errorf("Иная версия %s", ed.Path)
	}
	var out bytes.Buffer
	cursor := 0
	for _, c := range ed.Edits {
		end := c.Offset + c.Delete
		if c.Offset < cursor || c.Delete < 0 || end < c.Offset || end > len(in) {
			return nil, fmt.Errorf("Неверные границы в %s", ed.Path)
		}
		out.Write(in[cursor:c.Offset])
		out.Write(c.Add)
		cursor = end
	}
	out.Write(in[cursor:])
	if out.Len() == 0 || !utf8.Valid(out.Bytes()) || bytes.IndexByte(out.Bytes(), 0) >= 0 {
		return nil, fmt.Errorf("Повреждён текст сценария %s", ed.Path)
	}
	if sha(out.Bytes()) != ed.New {
		return nil, fmt.Errorf("Контрольная сумма %s не совпала", ed.Path)
	}
	return out.Bytes(), nil
}
func (ed edit) transform(data []byte) ([]byte, error) {
	if ed.Pack == "" {
		return ed.replace(data)
	}
	var p fpk.Fpk
	if err := p.Read(bytes.NewReader(data), false); err != nil {
		return nil, err
	}
	matches := 0
	for i, part := range p.Entries {
		if part.FilePath.Data != ed.Path {
			continue
		}
		next, err := ed.replace(part.Data)
		if err != nil {
			return nil, err
		}
		p.Entries[i].Data = next
		matches++
	}
	if matches != 1 {
		return nil, fmt.Errorf("Ожидался один сценарий %s, найдено %d", ed.Path, matches)
	}
	// Writing a package converts some entries in place. Compare the decoded bytes.
	expected := make([]string, len(p.Entries))
	for i, part := range p.Entries {
		expected[i] = sha(part.Data)
	}
	dst := util.NewByteArrayReaderWriter([]byte{})
	if err := p.Write(dst, "", false); err != nil {
		return nil, err
	}
	var check fpk.Fpk
	if err := check.Read(bytes.NewReader(dst.Bytes()), false); err != nil {
		return nil, err
	}
	if len(p.Entries) != len(check.Entries) || len(check.References) != len(p.References) {
		return nil, fmt.Errorf("Изменилась структура %s", ed.Pack)
	}
	for i, part := range p.Entries {
		found := check.Entries[i]
		if part.FilePath.Data != found.FilePath.Data || sha(found.Data) != expected[i] {
			return nil, fmt.Errorf("Ошибка проверки %s", ed.Pack)
		}
	}
	return dst.Bytes(), nil
}

type fingerprint struct {
	path    uint64
	content string
}

func readEdits(path, digest string) ([]edit, error) {
	if !validDigest(digest) {
		return nil, fmt.Errorf("Неверная контрольная сумма пакета")
	}
	if err := requireFile(path); err != nil {
		return nil, err
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, maxManifest+1))
	if err != nil {
		return nil, err
	}
	if len(data) > maxManifest {
		return nil, fmt.Errorf("Размер пакета превышает 4 МБ")
	}
	if sha(data) != digest {
		return nil, fmt.Errorf("Контрольная сумма пакета не совпала. Повторите загрузку")
	}
	return decodeEdits(data)
}

func decodeEdits(data []byte) ([]edit, error) {
	if len(data) == 0 || len(data) > maxManifest || !utf8.Valid(data) {
		return nil, fmt.Errorf("Недопустимый размер или формат пакета")
	}
	var edits []edit
	dec := json.NewDecoder(bytes.NewReader(data))
	dec.DisallowUnknownFields()
	if err := dec.Decode(&edits); err != nil || dec.Decode(new(any)) != io.EOF {
		return nil, fmt.Errorf("Некорректное описание обновления")
	}
	if len(edits) < 1 || len(edits) > 128 {
		return nil, fmt.Errorf("Неверное количество сценариев (%d)", len(edits))
	}
	for _, ed := range edits {
		if !allowed(ed) || !validDigest(ed.Old) || !validDigest(ed.New) || len(ed.Edits) < 1 || len(ed.Edits) > 8192 {
			return nil, fmt.Errorf("Неизвестный сценарий или формат правок")
		}
	}
	return edits, nil
}

func rebuild(source, tmp string, edits []edit) error {
	pending := map[uint64][]edit{}
	seen := map[[2]string]bool{}
	scripts := map[string]string{}
	for _, ed := range edits {
		name := ed.Pack
		if name == "" {
			name = ed.Path
		}
		slot := [2]string{ed.Pack, ed.Path}
		if ed.Path == "" || seen[slot] || len(ed.Edits) == 0 || ed.Old == ed.New {
			return fmt.Errorf("Недопустимая или повторная запись %s", ed.Path)
		}
		seen[slot] = true
		if digest, found := scripts[ed.Path]; found && digest != ed.New {
			return fmt.Errorf("Разные версии одного сценария %s", ed.Path)
		}
		scripts[ed.Path] = ed.New
		key := hashing.HashFileNameWithExtension(name)
		for _, other := range pending[key] {
			if other.Pack == "" || ed.Pack != other.Pack {
				return fmt.Errorf("Конфликт имён %s", name)
			}
		}
		pending[key] = append(pending[key], ed)
	}
	if len(scripts) < 1 || len(scripts) > 128 {
		return fmt.Errorf("Неверное количество уникальных сценариев (%d)", len(scripts))
	}
	original, err := os.Open(source)
	if err != nil {
		return err
	}
	defer original.Close()
	var q qar.Qar
	if err = q.Read(original); err != nil {
		return err
	}
	if len(q.Entries) != 941 {
		return fmt.Errorf("Неожиданный состав 00.dat")
	}
	expected := make([]fingerprint, len(q.Entries))
	for i := range q.Entries {
		entry := &q.Entries[i]
		key := entry.Header.PathHash
		entry.Header.NameHashForPacking = key
		if err = entry.ReadData(original); err != nil {
			return err
		}
		for _, ed := range pending[key] {
			entry.Data, err = ed.transform(entry.Data)
			if err != nil {
				return err
			}
		}
		delete(pending, key)
		if len(entry.Data) == 0 {
			return fmt.Errorf("Пустая запись %d", i)
		}
		expected[i] = fingerprint{key, sha(entry.Data)}
	}
	if len(pending) > 0 {
		var missing []string
		for _, group := range pending {
			for _, ed := range group {
				name := ed.Pack
				if name == "" {
					name = ed.Path
				}
				missing = append(missing, name)
			}
		}
		sort.Strings(missing)
		return fmt.Errorf("В 00.dat отсутствуют записи %s", strings.Join(missing, ", "))
	}
	out, err := os.OpenFile(tmp, os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	defer out.Close()
	if err = q.Write(out, "", false); err != nil {
		return err
	}
	if err = out.Sync(); err != nil {
		return err
	}
	if _, err = out.Seek(0, 0); err != nil {
		return err
	}
	var verify qar.Qar
	if err = verify.Read(out); err != nil {
		return err
	}
	if len(verify.Entries) != len(expected) {
		return fmt.Errorf("Размер таблицы изменился")
	}
	for i, entry := range verify.Entries {
		if err = entry.ReadData(out); err != nil {
			return err
		}
		if expected[i].path != entry.Header.PathHash || expected[i].content != sha(entry.Data) {
			return fmt.Errorf("Запись %d не прошла проверку", i)
		}
	}
	return out.Close()
}
