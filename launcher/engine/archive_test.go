package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const referenceHash = "f3424a9a3b33c590d9ca82cb6ea759c468f32c01d4fd40392ab3544a3e9b6aa4"
const referenceEdits = "e3d77d62d9f419a3520218c4554626601ebd315ceb3eda39313e271659245f72"

func TestProcessList(t *testing.T) {
	if checkName("explorer.exe") != nil {
		t.Fatal("false positive")
	}
	for _, p := range []string{"MGSVTPP.EXE", "mgsvmgo.exe", "dynamite-server.exe", "dynamite-modernized-windows-amd64.exe", "CampaignDuoMain.exe", "CampaignDuo021.exe"} {
		if checkName(p) == nil {
			t.Fatal("missed", p)
		}
	}
}
func TestInvalidManifest(t *testing.T) {
	for _, data := range [][]byte{nil, []byte("[]"), []byte("{}"), []byte("[null]"), []byte("[{\"Shell\":\"no\"}]"), []byte("[{}] []"), make([]byte, maxManifest+1)} {
		if _, err := decodeEdits(data); err == nil {
			t.Fatal("invalid input accepted")
		}
	}
	for _, name := range []string{"../bad.lua", "/Assets/tpp/script/lib/../../Tpp.lua", "/Assets/tpp/script/lib/Tpp.lua.exe", "/Assets/tpp/script/lib/Tpp.lua/", "/Assets/tpp/script/lib/extra.lua", "/Assets/tpp/level/mission2/story/s10030/s10030_sequence.lua"} {
		if allowed(edit{Path: name}) {
			t.Fatal(name)
		}
	}
	invalid := edit{Pack: "/Assets/tpp/pack/mission2/story/s10030/s10031_area.fpkd", Path: "/Assets/tpp/level/mission2/story/s10030/s10030_sequence.lua"}
	if allowed(invalid) {
		t.Fatal("mismatched pack")
	}
	local := filepath.Join(t.TempDir(), "edits.json")
	data := make([]byte, maxManifest+1)
	if err := os.WriteFile(local, data, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := readEdits(local, sha(data)); err == nil || !strings.Contains(err.Error(), "4 МБ") {
		t.Fatal("oversized", err)
	}
}
func TestBadArgs(t *testing.T) {
	for _, args := range [][]string{{}, {"check", ""}, {"check", "foo", "bar"}, {"restore", "game", "123"}, {"apply", "game", "file", referenceHash, base}, {"apply", "game", "file", base, base, referenceEdits}, {"apply", "game", "file", referenceHash, strings.ToUpper(base), referenceEdits}} {
		if _, err := parseArgs(args); err == nil {
			t.Fatal("bad args accepted", args)
		}
	}
}
func TestEdits(t *testing.T) {
	input := []byte("ab\r\ncd")
	e := edit{Path: "fixture", Old: sha([]byte("ab\ncd")), New: sha([]byte("aX\ncd")), Edits: []change{{Offset: 1, Delete: 1, Add: []byte("X")}}}
	out, err := e.replace(input)
	if err != nil || string(out) != "aX\ncd" {
		t.Fatal(err)
	}
	if _, err = e.replace([]byte("wrong")); err == nil {
		t.Fatal("accepted different file")
	}
	e.Edits[0].Offset = -1
	if _, err = e.replace(input); err == nil {
		t.Fatal("accepted negative offset")
	}
}

// Only the temporary fixture is writable. The source path is read-only throughout.
func TestMockInstall(t *testing.T) {
	parent := os.Getenv("DUO_GAME")
	manifest := os.Getenv("DUO_EDITS")
	if parent == "" && manifest == "" {
		t.Skip("Set DUO_GAME and DUO_EDITS for the mock installation")
	}
	fixture := filepath.Join(parent, "master", "0", "00.dat")
	if err := verify(fixture, base); err != nil {
		t.Fatal(err)
	}
	if err := dependencies(parent); err != nil {
		t.Fatal(err)
	}
	if _, err := readEdits(manifest, base); err == nil {
		t.Fatal("manifest hash not checked")
	}
	if _, err := readEdits(manifest, referenceEdits); err != nil {
		t.Fatal(err)
	}
	game := filepath.Join(t.TempDir(), "MGS_TPP")
	root := filepath.Join(game, "master", "0")
	for _, p := range []string{root, filepath.Join(game, "dynamite")} {
		if err := os.MkdirAll(p, 0700); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(game, "mgsvtpp.exe"), nil, 0600); err != nil {
		t.Fatal(err)
	}
	for _, s := range []string{"dinput8.dll", "dynamite/dynamite-server.exe", "master/0/00.dat"} {
		if err := copyNew(filepath.Join(parent, s), filepath.Join(game, s)); err != nil {
			t.Fatal(err)
		}
	}
	live := filepath.Join(root, "00.dat")
	back := filepath.Join(root, backupName)
	allow := func() error { return nil }
	state := base
	action := func(game, op string, closed func() error) error {
		args := []string{op, game}
		switch op {
		case "apply":
			args = append(args, manifest, referenceHash, state, referenceEdits)
		case "restore":
			args = append(args, state)
		}
		req, err := parseArgs(args)
		if err != nil {
			return err
		}
		if err = req.action(closed); err != nil {
			return err
		}
		want := state
		if op == "apply" {
			want = referenceHash
		}
		if op == "restore" {
			want = base
		}
		if req.result != want {
			return fmt.Errorf("wrong output %s", req.result)
		}
		state = want
		return nil
	}
	bad, err := parseArgs([]string{"restore", game, referenceHash})
	if err != nil {
		t.Fatal(err)
	}
	if err = bad.action(allow); err == nil {
		t.Fatal("wrong current digest accepted")
	}
	reject := func() error { return fmt.Errorf("busy") }
	if err := action(game, "apply", reject); err == nil || err.Error() != "busy" {
		t.Fatal("busy test", err)
	}
	if _, err := os.Lstat(back); !os.IsNotExist(err) {
		t.Fatal("unexpected snapshot")
	}
	if err := os.WriteFile(back, []byte("bad"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := action(game, "apply", allow); err == nil || !strings.Contains(err.Error(), "резервную") {
		t.Fatal("bad snapshot", err)
	}
	if err := os.Remove(back); err != nil {
		t.Fatal(err)
	}
	for _, op := range []string{"check", "apply", "check", "apply", "restore", "check", "restore"} {
		if err := action(game, op, allow); err != nil {
			t.Fatal(op, err)
		}
		if op == "check" {
			continue
		}
		target := base
		if op == "apply" {
			target = referenceHash
		}
		if err := verify(live, target); err != nil {
			t.Fatal(err)
		}
		if err := verify(back, base); err != nil {
			t.Fatal(err)
		}
	}
	if err := dependencies(game); err != nil {
		t.Fatal(err)
	}
	entries, err := os.ReadDir(root)
	if err != nil || len(entries) != 2 {
		t.Fatal("extra files", entries, err)
	}
	if err = verify(fixture, base); err != nil {
		t.Fatal(err)
	}
}
