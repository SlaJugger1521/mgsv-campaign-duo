using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Reflection;
using System.Diagnostics;
using System.Text;
using System.Text.RegularExpressions;
using System.Net;
using System.Linq;
using System.Threading.Tasks;
using System.Globalization;
using System.IO.Compression;
namespace Duo {
    internal class Release {
        internal int Seq;
        internal string Hash, Version, Note, Checksum;
        internal byte[] Data, Envelope;
        internal static Release Parse(byte[] raw) {
            if(raw.Length<520 || raw.Length>6000000 || raw.Any(x=>x>127)) throw Bad();
            var text=Encoding.ASCII.GetString(raw);
            var lines=text.Split('\n');
            if(lines.Length!=8 || lines[0]!="DUO1" || lines[7].Length!=512) throw Bad();
            using(var rsa = new RSACryptoServiceProvider(new CspParameters(24){Flags=CspProviderFlags.CreateEphemeralKey})) {
                rsa.PersistKeyInCsp=false;
                rsa.FromXmlString(Encoding.ASCII.GetString(Channel.Resource("public.xml")));
                var signed=Encoding.ASCII.GetBytes(text.Substring(0,text.LastIndexOf('\n')));
                if(!rsa.VerifyData(signed, CryptoConfig.MapNameToOID("SHA256"),Convert.FromBase64String(lines[7]))) throw Bad();
            }
            int serial;
            if(!int.TryParse(lines[1],NumberStyles.None,CultureInfo.InvariantCulture,out serial) || serial<201
               || !Regex.IsMatch(lines[2],@"^[0-9][0-9A-Za-z.-]{0,29}$")
               || !Channel.Digest(lines[3]) || lines[3]==Channel.Base || !Channel.Digest(lines[4])) throw Bad();
            var note=new UTF8Encoding(false,true).GetString(Convert.FromBase64String(lines[5]));
            if(note.Length>220 || note.Any(Char.IsControl)) throw Bad();
            var data=Convert.FromBase64String(lines[6]);
            if(data.Length<2 || data.Length>4194304 || Channel.Hash(data)!=lines[4]) throw Bad();
            return new Release{Seq=serial,Version=lines[2],Hash=lines[3],Note=note,Checksum=lines[4],Data=data,Envelope=raw};
        }
        internal static InvalidDataException Bad(){return new InvalidDataException("Проверка подписи обновления не пройдена.");}
    }

    internal sealed class Channel {
        internal const string Base="96cb0344f062465ee88b27a9c158a7fb64c19b5c2b44a9e69eb3e48d5ed0a83a";
        internal const string Project="https://github.com/SlaJugger1521/mgsv-campaign-duo";
        internal const string Remote="https://raw.githubusercontent.com/SlaJugger1521/mgsv-campaign-duo/main/channel/update.duo";
        const string Alternate="https://api.github.com/repos/SlaJugger1521/mgsv-campaign-duo/contents/channel/update.duo?ref=main";
        internal readonly string Root;
        internal readonly Dictionary<string,Release> Versions=new Dictionary<string,Release>();
        internal Release Latest;
        internal string NetworkText="Встроенная версия";
        internal bool Online;
        internal Channel(string root) { Root=root; }
        internal static bool Digest(string s){return s!=null && Regex.IsMatch(s,@"\A[0-9a-f]{64}\z");}
        internal static byte[] Resource(string name){
            using(Stream s=Assembly.GetExecutingAssembly().GetManifestResourceStream(name)){
                if(s==null)throw new IOException("Повреждён лаунчер. Скачайте его заново.");
                using(var buf=new MemoryStream()){s.CopyTo(buf);return buf.ToArray();}
            }
        }
        internal static string Hash(byte[] b){
            using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(b)).Replace("-","").ToLowerInvariant();
        }
        static byte[] Fetch(string url){
            var req=(HttpWebRequest)WebRequest.Create(url);
            req.Timeout=7500;
            req.ReadWriteTimeout=7500;
            req.UserAgent="CampaignDuoLauncher/1.0";
            req.Accept="application/vnd.github.raw+json";
            req.AllowAutoRedirect=false;
            req.UseDefaultCredentials=false;
            req.CachePolicy=new System.Net.Cache.RequestCachePolicy(System.Net.Cache.RequestCacheLevel.NoCacheNoStore);
            using(var res=(HttpWebResponse)req.GetResponse()){
                if(res.StatusCode!=HttpStatusCode.OK || res.ContentLength>6000000) throw Release.Bad();
                using(var src=res.GetResponseStream()) using(var mem=new MemoryStream()) {
                    int n; var buf=new byte[32768];
                    while((n=src.Read(buf,0,buf.Length))>0){
                        if(mem.Length+n>6000000)throw Release.Bad();
                        mem.Write(buf,0,n);
                    }
                    return mem.ToArray();
                }
            }
        }
        internal static void Save(string path,byte[] content){
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                using(var s=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    s.Write(content,0,content.Length);s.Flush(true);
                }
                if(File.Exists(path))File.Replace(temp,path,null);else File.Move(temp,path);
            }finally{if(File.Exists(temp))File.Delete(temp);}
        }
        internal void Accept(Release r,bool network){
            if(Latest!=null && ((network && r.Seq<Latest.Seq) || (r.Seq==Latest.Seq && r.Hash!=Latest.Hash)))throw Release.Bad();
            if(network) {
                var file=Path.Combine(Root,"Verified",r.Hash+".duo");
                if(!File.Exists(file) || new FileInfo(file).Length!=r.Envelope.Length || Game.Hash(file)!=Hash(r.Envelope))Save(file,r.Envelope);
            }
            Versions[r.Hash]=r;
            if(Latest==null || r.Seq>=Latest.Seq)Latest=r;
        }
        internal void Local(){
            Accept(Release.Parse(Resource("update.duo")),false);
            var path=Path.Combine(Root,"Verified");
            if(Directory.Exists(path)){
                foreach(string file in Directory.EnumerateFiles(path,"*.duo")){
                    try{
                        if(new FileInfo(file).Length<=6000000) {
                            Release r=Release.Parse(File.ReadAllBytes(file));
                            if(Path.GetFileNameWithoutExtension(file)==r.Hash) Accept(r,false);
                        }
                    }catch(Exception){}
                }
            }
            NetworkText="Локальная копия";
        }
        internal void Refresh(){
            Online=false;
            ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
            try {
                byte[] raw;
                try {raw=Fetch(Remote);}catch(WebException){raw=Fetch(Alternate);}
                Accept(Release.Parse(raw),true);
                NetworkText="GitHub  ·  "+DateTime.Now.ToString("HH:mm");
                Online=true;
            }catch(WebException){NetworkText="GitHub недоступен. Используется локальная копия.";}
            catch(IOException){NetworkText="Обновление не принято. Используется локальная копия.";}
            catch(Exception){NetworkText="Не удалось проверить обновление. Используется локальная копия.";}
        }
        internal string Label(string hash){
            if(hash==Base)return "0.2.0";
            if(hash!=null && Versions.ContainsKey(hash))return Versions[hash].Version;
            return null;
        }
        internal string Inspect(string game){
            var actual=Engine.Run("check",game,null,null);
            if(Label(actual)==null)throw new InvalidDataException("Неизвестная версия 00.dat. Автоматическая замена отключена.");
            return actual;
        }
        internal string Change(string game,string current,bool rollback,Action<string> progress) {
            if(Game.IsRunning())throw new IOException("Закройте игру и установщики мода.");
            var warn=Game.Warning(game);
            if(warn!=null)throw new InvalidDataException(warn);
            if(Label(current)==null || Inspect(game)!=current)throw new IOException("Сборка изменилась. Повторите проверку.");
            if(!rollback && current==Latest.Hash || rollback && current==Base)return current;
            var target=rollback?null:Release.Parse(Latest.Envelope);
            var available=new DriveInfo(Path.GetPathRoot(game)).AvailableFreeSpace;
            if(available<1250000000L)throw new IOException("Для обновления нужно не менее 1,25 ГБ на диске с игрой.");
            progress("Сохраняю копию прогресса…");
            Game.Backup(game);
            if(Game.IsRunning())throw new IOException("Игра запущена. Изменения отменены.");
            progress(rollback?"Восстанавливаю версию 0.2.0…":"Устанавливаю мод и проверяю файлы…");
            var result=Engine.Run(rollback?"restore":"apply",game,target,current);
            if(result!=(rollback?Base:target.Hash) || Inspect(game)!=result)throw new IOException("Проверьте версию перед запуском игры.");
            return result;
        }
    }
    internal static class Engine {
        internal static string Run(string op,string game,Release target,string current) {
            if(String.IsNullOrEmpty(game)||game.IndexOf('"')>=0||!Regex.IsMatch(game,@"^[A-Za-z]:[\\/]"))
                throw new IOException("Укажите локальную папку MGS_TPP.");
            if(op!="check" && !Channel.Digest(current))throw Release.Bad();
            var dir=Path.Combine(Path.GetTempPath(),"Duo-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(dir);
            var path=Path.Combine(dir,"DuoEngine.exe");
            var patch=Path.Combine(dir,"edits.json");
            try {
                using(var b=new MemoryStream(Channel.Resource("engine.gz")))
                using(var gz=new GZipStream(b,CompressionMode.Decompress))
                using(var dst=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))gz.CopyTo(dst);
                var digest=Encoding.ASCII.GetString(Channel.Resource("engine.sha")).Trim();
                if(Game.Hash(path)!=digest)throw new IOException("Не удалось проверить встроенный установщик.");
                string args=op+" \""+Path.GetFullPath(game).TrimEnd('\\')+"\"";
                if(op=="apply"){
                    if(target==null || Channel.Hash(target.Data)!=target.Checksum || !Channel.Digest(target.Hash))throw Release.Bad();
                    File.WriteAllBytes(patch,target.Data);
                    args+=" \""+patch+"\" "+target.Hash+" "+current+" "+target.Checksum;
                }else if(op=="restore")args+=" "+current;
                else if(op!="check")throw new InvalidDataException();
                var start=new ProcessStartInfo(path,args){WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
                using(var proc=Process.Start(start)){
                    var error=proc.StandardError.ReadToEndAsync();
                    string text=proc.StandardOutput.ReadToEnd().Trim();
                    proc.WaitForExit();
                    error.GetAwaiter().GetResult();
                    if(proc.ExitCode!=0)throw new IOException(text.Length>0 && text.Length<380?text:"Не удалось проверить файлы мода.");
                    if(!Channel.Digest(text))throw new IOException("Неверный ответ установщика.");
                    return text;
                }
            }finally{
                try{File.Delete(patch);File.Delete(path);Directory.Delete(dir,false);}catch(IOException){}catch(UnauthorizedAccessException){}
            }
        }
    }
}
