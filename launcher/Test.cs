using System;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Diagnostics;
namespace Duo {
    static class Test {
        static void Save(App a, string f){
            var root=a.Get<Grid>("Root");
            root.Measure(new Size(782,546));root.Arrange(new Rect(0,0,782,546));root.UpdateLayout();
            var img=new RenderTargetBitmap(782,546,96,96,PixelFormats.Pbgra32);
            img.Render(root);
            var enc=new PngBitmapEncoder();enc.Frames.Add(BitmapFrame.Create(img));
            using(var dst=File.Create(f+".png"))enc.Save(dst);
        }
        [STAThread] public static void Main(string[] args){
            Console.OutputEncoding=Encoding.UTF8;
            var app=new Application();
            var a=new App(Path.GetFullPath("test-cache"));
            a.Releases.Local();
            if(args.Length>0 && args[0]=="roundtrip"){
                var src=Game.Find();
                if(String.IsNullOrEmpty(src)||a.Releases.Inspect(src)!=Channel.Base) throw new Exception("Need 0.2.0 fixture");
                var dir=Path.GetFullPath("test-cache/Проверка обновления "+Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(dir);
                var files=new[]{@"master\0\00.dat",@"dynamite\dynamite-server.exe","dinput8.dll"};
                try {
                    foreach(string relative in files){
                        Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(dir,relative)));
                        File.Copy(Path.Combine(src,relative),Path.Combine(dir,relative));
                    }
                    File.WriteAllBytes(Path.Combine(dir,"mgsvtpp.exe"),new byte[0]);
                    var ticket=Release.Parse(File.ReadAllBytes(Path.Combine(a.Releases.Root,"Verified",a.Releases.Latest.Hash+".duo")));
                    if(a.Releases.Inspect(dir)!=Channel.Base || ticket.Hash!=a.Releases.Latest.Hash)throw new Exception("Invalid fixture");
                    if(Engine.Run("apply",dir,ticket,Channel.Base)!=ticket.Hash || a.Releases.Inspect(dir)!=ticket.Hash)throw new Exception("Apply failed");
                    Console.WriteLine("Signed GitHub patch applied and verified on fixture");
                    if(Engine.Run("restore",dir,null,ticket.Hash)!=Channel.Base || a.Releases.Inspect(dir)!=Channel.Base)throw new Exception("Restore failed");
                    Console.WriteLine("Rollback verified");
                    if(a.Releases.Inspect(src)!=Channel.Base)throw new Exception("Host changed");
                }finally{
                    foreach(string f in files)File.Delete(Path.Combine(dir,f));
                    File.Delete(Path.Combine(dir,"mgsvtpp.exe"));
                    File.Delete(Path.Combine(dir,@"master\0\00.dat.duo020-before-021"));
                    Directory.Delete(Path.Combine(dir,@"master\0"));Directory.Delete(Path.Combine(dir,"master"));
                    Directory.Delete(Path.Combine(dir,"dynamite"));Directory.Delete(dir);
                }
            }
            if(args.Length>0 && args[0]=="web"){
                a.Releases.Refresh();
                Console.WriteLine(a.Releases.NetworkText+" "+a.Releases.Latest.Version);
                Console.WriteLine("sha: "+Channel.Hash(a.Releases.Latest.Envelope));
                Console.WriteLine("Read-only host: "+a.Releases.Label(a.Releases.Inspect(Game.Find())));
                if(!a.Releases.Online)Environment.Exit(1);
            }
            a.Releases.Online=true;
            a.Releases.NetworkText="GitHub  ·  18:30";
            a.current=Channel.Base;
            a.Get<TextBlock>("Role").Text="Хост";
            a.Render();Save(a,"update");
            a.running=true;a.Render(); Save(a,"running");
            a.running=false;a.current=a.Releases.Latest.Hash;
            a.Get<TextBlock>("Role").Text="Гость";
            a.Render();Save(a,"ready");
            a.warning="В dynamite.ini укажите HostSteamID в разделе [Coop]. Гостю нужны 17 цифр SteamID64 хоста.";
            a.current=null;a.Render();Save(a,"error");
            app.Shutdown();
            Console.WriteLine("UI OK");
        }
    }
}
