// Campaign Duo - Windows engine. Trust is established by the launcher before invoking this local helper.
package main

import (
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

const (
	base       = "96cb0344f062465ee88b27a9c158a7fb64c19b5c2b44a9e69eb3e48d5ed0a83a"
	dllHash    = "a43ec26b3fadcaf85937410ba5825b2228e58be200fc1d6ed3c7c499a1300fc5"
	serverHash = "d036d73f19388dda749e794a1b08c85250b9d48df2ed3f15d6c1e557dc939e95"
	backupName = "00.dat.duo020-before-021"
)

func validDigest(value string) bool {
	if len(value) != 64 || value != strings.ToLower(value) {
		return false
	}
	_, err := hex.DecodeString(value)
	return err == nil
}

func checkName(name string) error {
	switch strings.ToLower(name) {
	case "mgsvtpp.exe", "mgsvmgo.exe", "dynamite-server.exe", "dynamite-modernized-windows-amd64.exe", "campaignduomain.exe", "campaignduo021.exe":
		return fmt.Errorf("Сначала закройте %s", name)
	}
	return nil
}

// Only the process names are used. No shell is started and no processes are modified.
func assertClosed() error {
	h, err := syscall.CreateToolhelp32Snapshot(syscall.TH32CS_SNAPPROCESS, 0)
	if err != nil {
		return fmt.Errorf("Не удалось получить список программ. %w", err)
	}
	defer syscall.CloseHandle(h)
	var p syscall.ProcessEntry32
	p.Size = uint32(unsafe.Sizeof(p))
	err = syscall.Process32First(h, &p)
	if err != nil {
		return fmt.Errorf("Не удалось прочитать список программ. %w", err)
	}
	for {
		if err = checkName(syscall.UTF16ToString(p.ExeFile[:])); err != nil {
			return err
		}
		err = syscall.Process32Next(h, &p)
		if err == syscall.ERROR_NO_MORE_FILES {
			return nil
		}
		if err != nil {
			return fmt.Errorf("Ошибка чтения списка программ. %w", err)
		}
	}
}
func requireFile(name string) error {
	st, err := os.Lstat(name)
	if err != nil {
		return err
	}
	if !st.Mode().IsRegular() {
		return fmt.Errorf("Ожидался обычный файл %s", name)
	}
	return nil
}

func verify(name, want string) error {
	if err := requireFile(name); err != nil {
		return err
	}
	got, err := hash(name)
	if err != nil {
		return err
	}
	if !strings.EqualFold(got, want) {
		return fmt.Errorf("Другая версия %s. Требуется Campaign Duo 0.2.0 с основным сохранением", filepath.Base(name))
	}
	return nil
}

func dependencies(game string) error {
	if err := requireFile(filepath.Join(game, "mgsvtpp.exe")); err != nil {
		return fmt.Errorf("Выберите папку MGS_TPP с mgsvtpp.exe. %w", err)
	}
	if err := verify(filepath.Join(game, "dinput8.dll"), dllHash); err != nil {
		return err
	}
	return verify(filepath.Join(game, "dynamite", "dynamite-server.exe"), serverHash)
}

func copyNew(src, dst string) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	defer out.Close()
	if _, err = io.Copy(out, in); err != nil {
		return err
	}
	if err = out.Sync(); err != nil {
		return err
	}
	return out.Close()
}

type request struct {
	op, game, expected, current, manifest, digest string
	entries                                       []edit
	result                                        string
}

func parseArgs(args []string) (request, error) {
	var r request
	switch {
	case len(args) == 2 && args[0] == "check":
	case len(args) == 3 && args[0] == "restore":
		r.expected = base
		r.current = args[2]
	case len(args) == 6 && args[0] == "apply":
		r.manifest, r.expected, r.current, r.digest = args[2], args[3], args[4], args[5]
		if !validDigest(r.digest) || r.expected == base || r.manifest == "" {
			return r, fmt.Errorf("Для обновления требуется проверенный пакет")
		}
	default:
		return r, fmt.Errorf("Откройте лаунчер Campaign Duo для управления модом")
	}
	r.op = args[0]
	if args[1] == "" {
		return r, fmt.Errorf("Выберите папку MGS_TPP")
	}
	var err error
	r.game, err = filepath.Abs(args[1])
	if err != nil {
		return r, err
	}
	if len(filepath.VolumeName(r.game)) != 2 || strings.Contains(r.game[2:], ":") {
		return r, fmt.Errorf("Выберите локальную папку MGSV")
	}
	if r.op != "check" && (!validDigest(r.current) || !validDigest(r.expected)) {
		return r, fmt.Errorf("Нет контрольных сумм для этой версии мода")
	}
	return r, nil
}

func (r *request) action(closed func() error) error {
	op, game := r.op, r.game
	if op == "apply" {
		edits, err := readEdits(r.manifest, r.digest)
		if err != nil {
			return fmt.Errorf("Не удалось прочитать пакет. %w", err)
		}
		r.entries = edits
	}
	for _, dir := range []string{filepath.Join(game, "master"), filepath.Join(game, "master", "0"), filepath.Join(game, "dynamite")} {
		st, err := os.Lstat(dir)
		if err != nil || !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("Не найдена обычная папка %s. Проверьте установку мода 0.2.0", filepath.Base(dir))
		}
	}
	root := filepath.Join(game, "master", "0")
	live := filepath.Join(root, "00.dat")
	back := filepath.Join(root, backupName)
	if op != "check" {
		if err := closed(); err != nil {
			return err
		}
	}
	if err := dependencies(game); err != nil {
		return err
	}
	if err := requireFile(live); err != nil {
		return err
	}
	if op != "check" {
		lock := filepath.Join(root, "duo.install.lock")
		fd, err := os.OpenFile(lock, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			return fmt.Errorf("Не удалось заблокировать установку. Проверьте другой установщик. %w", err)
		}
		fd.Close()
		defer os.Remove(lock)
	}
	state, err := hash(live)
	if err != nil {
		return err
	}
	if op != "check" && state != r.current {
		return fmt.Errorf("Файл 00.dat изменился. Повторите проверку версии")
	}
	_, err = os.Lstat(back)
	missing := os.IsNotExist(err)
	if !missing || state != base {
		if err = verify(back, base); err != nil {
			return fmt.Errorf("Не удалось проверить резервную копию 0.2.0. %w", err)
		}
	}
	r.result = state
	if op == "check" || state == r.expected {
		return nil
	}
	temp, err := os.MkdirTemp(root, "duo021-")
	if err != nil {
		return err
	}
	defer os.Remove(temp)
	fresh := filepath.Join(temp, "00.dat.new")
	defer os.Remove(fresh)
	target := base
	if op == "apply" {
		if missing {
			snap := filepath.Join(temp, "00.dat.orig")
			defer os.Remove(snap)
			if err = copyNew(live, snap); err != nil {
				return err
			}
			if err = verify(snap, base); err != nil {
				return err
			}
			// MoveFile without a replace flag never overwrites an existing snapshot.
			from, err := syscall.UTF16PtrFromString(snap)
			if err != nil {
				return err
			}
			to, err := syscall.UTF16PtrFromString(back)
			if err != nil {
				return err
			}
			if err = syscall.MoveFile(from, to); err != nil {
				return fmt.Errorf("Не удалось сохранить копию. %w", err)
			}
		}

		if err = rebuild(back, fresh, r.entries); err != nil {
			return err
		}
		target = r.expected
	} else {
		if err = copyNew(back, fresh); err != nil {
			return err
		}
	}
	if err = verify(fresh, target); err != nil {
		return err
	}
	if err = verify(back, base); err != nil {
		return err
	}
	if err = verify(live, state); err != nil {
		return err
	}
	if err = dependencies(game); err != nil {
		return err
	}
	if err = closed(); err != nil {
		return err
	}
	// Both names are on the same volume. Never delete or truncate the live file.
	if err = os.Rename(fresh, live); err != nil {
		return err
	}
	if err = verify(live, target); err != nil {
		return fmt.Errorf("Ошибка итоговой проверки. Не запускайте игру. %w", err)
	}
	r.result = target
	return nil
}

func run(args []string) (value string, err error) {
	defer func() {
		if recover() != nil {
			value = ""
			err = fmt.Errorf("Ошибка при обработке архива мода. Выполните проверку версии")
		}
	}()
	r, err := parseArgs(args)
	if err != nil {
		return "", err
	}
	if err = r.action(assertClosed); err != nil {
		return "", err
	}
	return r.result, nil
}
func main() {
	value, err := run(os.Args[1:])
	if err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
	fmt.Println(value)
}
