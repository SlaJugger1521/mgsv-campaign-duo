using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace Duo
{
    internal static class Game
    {
        private static readonly StringComparer Paths = StringComparer.OrdinalIgnoreCase;
        private static readonly string[] Apps = { "287700", "311340" };
        private static readonly string[] BusyNames = {
            "mgsvtpp", "mgsvmgo", "dynamite-server", "dynamite-modernized-windows-amd64",
            "CampaignDuo", "CampaignDuoMain", "CampaignDuo021"
        };

        private static string LocalPath(string value)
        {
            if (String.IsNullOrWhiteSpace(value)) return null;
            value = value.Trim().Trim('"').Replace('/', '\\');
            if (!Regex.IsMatch(value, @"^[A-Za-z]:\\") || value.IndexOf(':', 2) != -1) return null;
            string path = Path.GetFullPath(value);
            DriveType drive = new DriveInfo(path.Substring(0, 3)).DriveType;
            if (drive != DriveType.Fixed && drive != DriveType.Removable && drive != DriveType.Ram) return null;
            return path.Length > 3 ? path.TrimEnd('\\') : path;
        }

        private static void AddSteam(List<string> roots, string path)
        {
            try
            {
                string root = LocalPath(path);
                if (root == null) return;
                if (Paths.Equals(Path.GetFileName(root), "steam.exe")) root = Path.GetDirectoryName(root);
                if (File.Exists(Path.Combine(root, "steam.exe")) && !roots.Exists(p => Paths.Equals(p, root)))
                    roots.Add(root);
            }
            catch (Exception) { }
        }

        private static List<string> SteamRoots()
        {
            var roots = new List<string>();
            foreach (string key in new[] {
                @"HKEY_CURRENT_USER\Software\Valve\Steam", @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam",
                @"HKEY_LOCAL_MACHINE\SOFTWARE\Valve\Steam" })
                foreach (string name in new[] { "SteamPath", "SteamExe", "InstallPath" })
                    try { AddSteam(roots, Registry.GetValue(key, name, null) as string); } catch (Exception) { }
            if (roots.Count == 0)
            {
                foreach (Process item in Process.GetProcessesByName("steam"))
                    using (item)
                        try { AddSteam(roots, item.MainModule.FileName); } catch (Exception) { }
                AddSteam(roots, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam"));
                AddSteam(roots, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Steam"));
            }
            return roots;
        }

        private static string FindInLibrary(string folder)
        {
            string apps = Path.Combine(folder, "steamapps");
            string name = "MGS_TPP";
            string acf = Path.Combine(apps, "appmanifest_287700.acf");
            if (File.Exists(acf))
            {
                foreach (string line in File.ReadLines(acf))
                {
                    Match m = Regex.Match(line, @"^\s*""installdir""\s*""([^""/\\:]+)""", RegexOptions.IgnoreCase);
                    if (m.Success && m.Groups[1].Value != "." && m.Groups[1].Value != "..")
                        name = m.Groups[1].Value;
                }
            }
            foreach (string sub in new[] { name, "MGS_TPP" })
            {
                string path = Path.Combine(apps, "common", sub);
                if (File.Exists(Path.Combine(path, "mgsvtpp.exe"))) return path;
            }
            return null;
        }

        internal static string Find()
        {
            foreach (string root in SteamRoots())
            {
                try
                {
                    string game = FindInLibrary(root);
                    if (game != null) return game;
                }
                catch (Exception) { }
                foreach (string sub in new[] { "steamapps", "config" })
                {
                    try
                    {
                        foreach (string line in File.ReadLines(Path.Combine(root, sub, "libraryfolders.vdf")))
                        {
                            Match m = Regex.Match(line, @"^\s*""(?:path|[0-9]+)""\s*""([A-Za-z]:[^""]+)""", RegexOptions.IgnoreCase);
                            if (!m.Success) continue;
                            try
                            {
                                string lib = LocalPath(m.Groups[1].Value.Replace(@"\\", @"\"));
                                if (lib == null || Paths.Equals(root, lib)) continue;
                                string game = FindInLibrary(lib);
                                if (game != null) return game;
                            }
                            catch (Exception) { }
                        }
                    }
                    catch (Exception) { }
                }
            }
            return null;
        }

        internal static bool IsRunning()
        {
            foreach (string name in BusyNames)
            {
                Process[] found = Process.GetProcessesByName(name);
                foreach (Process p in found) p.Dispose();
                if (found.Length != 0) return true;
            }
            return false;
        }

        internal static string Hash(string path)
        {
            using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 131072, FileOptions.SequentialScan))
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }

        private static Dictionary<string, string> Config(string game)
        {
            var cfg = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            string section = "";
            string path = Path.Combine(game, "dynamite", "dynamite.ini");
            if (!File.Exists(path)) throw new InvalidDataException("Нет dynamite.ini. Проверьте установку Campaign Duo 0.2.0.");
            foreach (string raw in File.ReadLines(path, Encoding.UTF8))
            {
                string line = raw.Trim();
                if (line.Length == 0 || line[0] == ';' || line[0] == '#') continue;
                if (line[0] == '[' && line.EndsWith("]"))
                {
                    section = line.Substring(1, line.Length - 2).Trim();
                    continue;
                }
                int at = line.IndexOf('=');
                if (at < 1) continue;
                string key = section + "." + line.Substring(0, at).Trim();
                if (cfg.ContainsKey(key)) throw new InvalidDataException("В dynamite.ini повторяется настройка " + key + ".");
                cfg.Add(key, line.Substring(at + 1).Trim().Trim('"'));
            }
            return cfg;
        }

        private static string Get(Dictionary<string, string> cfg, string key)
        {
            string value;
            return cfg.TryGetValue(key, out value) ? value : "";
        }

        internal static string Role(string game)
        {
            try
            {
                string role = Get(Config(game), "Coop.Host");
                if (role == "true") return "Хост";
                if (role == "false") return "Гость";
            }
            catch (Exception) { }
            return "Не настроено";
        }

        private static void Plain(string path, bool directory)
        {
            FileAttributes attr = File.GetAttributes(path);
            if ((attr & FileAttributes.ReparsePoint) != 0 || ((attr & FileAttributes.Directory) != 0) != directory)
                throw new InvalidDataException("Ссылка или неподходящий тип файла в пути «" + Path.GetFileName(path) + "». Копирование остановлено.");
        }

        private static void WalkPath(string path, bool create)
        {
            string root = Path.GetPathRoot(path);
            string current = root;
            foreach (string part in path.Substring(root.Length).Split(new char[] { '\\' }, StringSplitOptions.RemoveEmptyEntries))
            {
                current = Path.Combine(current, part);
                if (create && !Directory.Exists(current)) Directory.CreateDirectory(current);
                Plain(current, true);
            }
        }

        private static string Account(Dictionary<string, string> cfg, List<string> roots)
        {
            const string wrong = "В dynamite.ini проверьте AccountDir. Нужна папка вашего профиля Steam\\userdata\\<номер>.";
            string path = LocalPath(Get(cfg, "Dynamite.AccountDir"));
            if (path == null) throw new InvalidDataException(wrong);
            string id = Path.GetFileName(path);
            uint number;
            if (!UInt32.TryParse(id, NumberStyles.None, CultureInfo.InvariantCulture, out number) || number == 0 ||
                number.ToString(CultureInfo.InvariantCulture) != id ||
                !roots.Exists(root => Paths.Equals(Path.Combine(root, "userdata", id), path)))
                throw new InvalidDataException(wrong);
            if (!Directory.Exists(path)) throw new InvalidDataException(wrong);
            WalkPath(path, false);
            foreach (string app in Apps)
            {
                string dir = Path.Combine(path, app);
                if (!Directory.Exists(dir)) throw new InvalidDataException("В профиле нет папки " + app + ". Проверьте аккаунт и синхронизацию Steam.");
                Plain(dir, true);
            }
            return path;
        }

        internal static string Warning(string game)
        {
            try
            {
                string path = LocalPath(game);
                if (path == null || !File.Exists(Path.Combine(path, "mgsvtpp.exe"))) return "Выберите папку MGS_TPP с файлом mgsvtpp.exe.";
                foreach (string rel in new[] { @"master\0\00.dat", "dinput8.dll", @"dynamite\dynamite-server.exe" })
                    if (!File.Exists(Path.Combine(path, rel))) return "Нет " + rel + ". Нужна установленная версия Campaign Duo 0.2.0.";
                var cfg = Config(path);
                string role = Get(cfg, "Coop.Host");
                if (role != "true" && role != "false") return "Проверьте Host в секции [Coop] файла dynamite.ini.";
                string sid = Get(cfg, "Coop.HostSteamID");
                ulong id;
                if (!cfg.ContainsKey("Coop.HostSteamID") || (role == "false" &&
                    (sid.Length != 17 || !UInt64.TryParse(sid, NumberStyles.None, CultureInfo.InvariantCulture, out id) ||
                    id < 0x0110000100000000UL || id > 0x01100001FFFFFFFFUL)))
                    return "В dynamite.ini укажите HostSteamID в разделе [Coop]. Гостю нужны 17 цифр SteamID64 хоста.";
                if (Get(cfg, "Dynamite.Installed") != "true" || Get(cfg, "Dynamite.UseLocalMasterServer") != "true" ||
                    Get(cfg, "MasterServer.URL") != "http://127.0.0.1:6667/tppstm/gate")
                    return "Проверьте настройки локального сервера Turned Co-op в dynamite.ini.";
                string account = Account(cfg, SteamRoots());
                string remote = Path.Combine(account, "311340", "remote");
                string local = Path.Combine(account, "287700", "local");
                if (!Directory.Exists(remote) || !Directory.Exists(local)) return "Основное сохранение не найдено. Проверьте аккаунт Steam и AccountDir.";
                Plain(remote, true);
                Plain(local, true);
                if (!File.Exists(Path.Combine(remote, "TPP_GAME_DATA")) ||
                    (!File.Exists(Path.Combine(local, "TPP_GAME_DATA0")) && !File.Exists(Path.Combine(local, "TPP_GAME_DATA1"))))
                    return "Не найдено основное сохранение. Проверьте аккаунт Steam и AccountDir.";
                return null;
            }
            catch (InvalidDataException ex) { return ex.Message; }
            catch (Exception) { return "Не удалось прочитать настройки игры. Проверьте путь к игре и dynamite.ini."; }
        }

        private static void Scan(string source, string rel, Dictionary<string, string> manifest, string destination)
        {
            string current = Path.Combine(source, rel);
            Plain(current, true);
            if (destination != null) WalkPath(Path.Combine(destination, rel), true);
            foreach (string item in Directory.EnumerateFileSystemEntries(current))
            {
                FileAttributes attr = File.GetAttributes(item);
                if ((attr & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidDataException("Найдена ссылка в сохранениях. Копирование остановлено.");
                string name = Path.Combine(rel, Path.GetFileName(item));
                if ((attr & FileAttributes.Directory) != 0)
                {
                    Scan(source, name, manifest, destination);
                    continue;
                }
                string hash = Hash(item);
                if (destination != null)
                {
                    string copy = Path.Combine(destination, name);
                    File.Copy(item, copy, false);
                    Plain(copy, false);
                    if (Hash(copy) != hash) throw new InvalidDataException("Файл изменился. Дождитесь окончания синхронизации Steam.");
                }
                manifest.Add(name, hash);
            }
        }

        private static string CopyAccount(string source, string outputRoot)
        {
            string parent = Path.Combine(outputRoot, Path.GetFileName(source));
            WalkPath(parent, true);
            string name = DateTime.Now.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture) + "-" + Guid.NewGuid().ToString("N").Substring(0, 12);
            string stage = Path.Combine(parent, name + ".partial");
            string final = Path.Combine(parent, name);
            WalkPath(stage, true);
            var files = new Dictionary<string, string>(Paths);
            var after = new Dictionary<string, string>(Paths);
            foreach (string app in Apps)
            {
                int before = files.Count;
                Scan(source, app, files, stage);
                if (files.Count == before) throw new InvalidDataException("Папка " + app + " пуста. Проверьте синхронизацию Steam.");
            }
            foreach (string app in Apps) Scan(source, app, after, null);
            const string changed = "Сохранения изменились. Дождитесь синхронизации Steam и повторите попытку.";
            if (files.Count != after.Count) throw new InvalidDataException(changed);
            var list = new List<string>(files.Keys);
            list.Sort(Paths);
            using (var stream = new FileStream(Path.Combine(stage, "SHA256.txt"), FileMode.CreateNew, FileAccess.Write))
            using (var writer = new StreamWriter(stream, new UTF8Encoding(false)))
            {
                foreach (string relative in list)
                {
                    string h;
                    if (!after.TryGetValue(relative, out h) || h != files[relative]) throw new InvalidDataException(changed);
                    writer.WriteLine(h + "  " + relative);
                }
            }
            Directory.Move(stage, final);
            return final;
        }

        internal static string Backup(string game)
        {
            try
            {
                string path = LocalPath(game);
                if (path == null || !File.Exists(Path.Combine(path, "mgsvtpp.exe"))) throw new InvalidDataException("Проверьте папку MGS_TPP.");
                string source = Account(Config(path), SteamRoots());
                string local = LocalPath(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData));
                if (local == null) throw new InvalidDataException("Не найдена локальная папка AppData.");
                string dest = Path.Combine(local, "MGSV-Campaign-Duo", "Backups");
                if (dest.StartsWith(source + "\\", StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Папка резервных копий не должна находиться внутри userdata.");
                return CopyAccount(source, dest);
            }
            catch (InvalidDataException) { throw; }
            catch (Exception ex) { throw new IOException("Не удалось сохранить копию. Проверьте свободное место и доступ к файлам. " + ex.Message, ex); }
        }
    }
}
