using System;
using System.IO;
using System.Text;
using System.Reflection;
using System.Diagnostics;
using System.Windows;
using System.Windows.Markup;
using System.Windows.Input;
using System.Windows.Threading;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Controls;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Shapes;
using Microsoft.Win32;
using Path=System.IO.Path;
using LinePath=System.Windows.Shapes.Path;
[assembly:AssemblyTitle("Campaign Duo Launcher")]
[assembly:AssemblyProduct("Campaign Duo")]
[assembly:AssemblyVersion("1.0.0.0")]
[assembly:AssemblyFileVersion("1.0.0.0")]
namespace Duo{
  internal sealed class App {
    internal readonly Window W;
    internal readonly Channel Releases;
    internal string game,current,warning;
    internal bool busy,running,locked;
    readonly DispatcherTimer monitor;
    internal T Get<T>(string name) where T:class {return (T)W.FindName(name);}
    TextBlock T(string n){return Get<TextBlock>(n);}
    Button B(string n){return Get<Button>(n);}
    static Brush Color(string str){return (Brush)new BrushConverter().ConvertFromString(str);}
    void Click(string n,Action func){
      B(n).Click+=(s,e)=>{try{func();}catch(Exception x){Error(x);}};
    }
    void Error(Exception e){
      MessageBox.Show(W,e.Message,"Campaign Duo",MessageBoxButton.OK,MessageBoxImage.Warning);
    }
    internal App(string data){
      Releases=new Channel(data);
      W=(Window)XamlReader.Load(new MemoryStream(Channel.Resource("window.xaml")));
      Draw();
      Get<Grid>("Bar").MouseLeftButtonDown+=(s,e)=>{if(e.ButtonState==MouseButtonState.Pressed)W.DragMove();};
      Click("Min",()=>W.WindowState=WindowState.Minimized);
      Click("CloseBtn",()=>W.Close());
      W.Closing+=(s,e)=>{if(locked)e.Cancel=true;};
      Click("Folder",Pick);
      Click("Refresh",()=>Scan());
      Click("Play",()=>{if(!busy && !Game.IsRunning() && current!=null) {
        Open("steam://run/287700");
        Status("Запускаю игру через Steam","Оба игрока должны выбрать The Phantom Pain. Дождитесь загрузки вертолёта.","#9ADDAB");
      }});
      Click("Update",()=>{if(current==null || warning!=null)Pick();else if(current==Releases.Latest.Hash)Scan();else Change(false);});
      Click("Rollback",()=>Change(true));
      Click("Github",()=>Open(Channel.Project));
      Click("Backups",()=>{
          var f=Path.Combine(data,"Backups");
          if(!Directory.Exists(f))MessageBox.Show(W,"Перед первым обновлением здесь появится проверенная копия двух папок сохранений Steam.","Резервные копии");
          else Open(f);
      });
      monitor=new DispatcherTimer{Interval=TimeSpan.FromSeconds(2)};
      monitor.Tick+=(s,e)=>{
        if(busy)return;
        bool active=Game.IsRunning();
        if(active!=running){running=active; if(!active)Scan();else Render();}
      };
      W.Loaded+=(s,e)=>{monitor.Start();Scan();};
      W.Closed+=(s,e)=>monitor.Stop();
    }
    void Open(string text){Process.Start(new ProcessStartInfo(text){UseShellExecute=true});}
    void Draw(){
      var map=Get<Canvas>("Map");
      for(int q=0;q<28;q++){
        var g=new StreamGeometry(); double radius=9+q*7.7;
        using(var c=g.Open()){
          for(int k=0;k<=180;k++){
            double a=2*Math.PI*k/180;
            double r=radius*(1+.085*Math.Sin(4*a+q*.14)+.055*Math.Cos(7*a+.9)+.027*Math.Sin(a*10+q*.06));
            double x=599+1.29*r*Math.Cos(a)+.21*r*Math.Sin(a);
            double y=71+.95*r*Math.Sin(a)-.36*r*Math.Cos(a);
            if(k==0)c.BeginFigure(new Point(x,y),false,true);
            else c.LineTo(new Point(x,y),true,true);
          }
        }
        g.Freeze();map.Children.Add(new LinePath{Data=g,Stroke=Color("#92B292"),StrokeThickness=q%5==0?1.3:.85,Opacity=q%5==0?.33:.20});
      }
      for(int i=405;i<810;i+=46)for(int j=16;j<176;j+=46){
        map.Children.Add(new LinePath{Data=Geometry.Parse("M-3.5,0 H3.5 M0,-3.5 V3.5"),Stroke=Color("#80B897"),Opacity=.35,RenderTransform=new TranslateTransform(i,j)});
      }
      map.Children.Add(new LinePath{Data=Geometry.Parse("M388,182 L461,119 L505,133 L549,119 L584,79 L635,71 L686,38 L740,-6"),Stroke=Color("#FFD082"),StrokeThickness=1.6,StrokeDashArray=new DoubleCollection{4,5}});
      Mark(map,549,119,false);Mark(map,686,38,true);
    }
    static void Mark(Canvas map, double x,double y,bool top){
      var point=Color(top?"#FFC465":"#ECFFF0");
      foreach(int size in new[]{46,31})
        map.Children.Add(new Ellipse{Width=size,Height=size,Stroke=point,Opacity=size==46?.26:.80,StrokeThickness=1.2,Fill=size==31?Color("#1B3029"):null,RenderTransform=new TranslateTransform(x-size*.5,y-size*.5)});
      map.Children.Add(new LinePath{Data=Geometry.Parse("M-7,1 L0,-7 L7,1 V5 L0,-1 L-7,5Z"),Fill=point,RenderTransform=new TranslateTransform(x,y)});
    }
    void Status(string title,string body,string tone){
      T("Title").Text=title;T("Body").Text=body;T("Body").ToolTip=body;Get<Ellipse>("Signal").Fill=Color(tone);
    }
    void Busy(bool enabled){
      busy=enabled;
      Get<ProgressBar>("Progress").Visibility=enabled?Visibility.Visible:Visibility.Hidden;
      foreach(var key in new[]{"Update","Folder","Refresh","Rollback","Play"})B(key).IsEnabled=!enabled;
    }
    internal void Render(){
      Busy(false);
      bool ok=warning==null && current!=null && Releases.Latest!=null;
      bool update=ok && current!=Releases.Latest.Hash;
      bool ready=ok && !update;
      T("Current").Text=Releases.Label(current)??"—";
      T("Latest").Text=Releases.Latest==null?"—":Releases.Latest.Version;
      B("Folder").ToolTip=game??"Выбрать MGS_TPP";
      B("Play").IsEnabled=ok && !running;
      B("Rollback").IsEnabled=ok && current!=Channel.Base && !running;
      B("Update").IsEnabled=!running || !ok || ready;
      T("UpdateText").Text=!ok?"Выбрать папку игры":(ready?"Проверить обновления":"Обновить мод");
      T("PlayText").Text=running?"Игра запущена":"Играть в Steam";
      Get<LinePath>("Down").Visibility=update?Visibility.Visible:Visibility.Collapsed;
      B("Update").Background=Color(ready?"#242F2D":"#FFBE59");
      B("Update").BorderBrush=Color(ready?"#394440":"#FFBE59");
      B("Update").Foreground=Color(ready?"#F0F2E9":"#151B17");
      B("Play").Background=Color(!ready?"#242F2D":"#FFBE59");
      B("Play").BorderBrush=Color(!ready?"#394440":"#FFBE59");
      B("Play").Foreground=Get<LinePath>("Tri").Fill=Color(!ready?"#F0F2E9":"#151B17");
      T("Network").Text=Releases.NetworkText+(Releases.Online?"    •    Подпись пакета проверена":"");
      if(!ok)Status("Проверьте установку",warning??"Выберите папку MGS_TPP с установленным Campaign Duo 0.2.0.","#F7AA74");
      else if(running)Status(update?"Обновление доступно":"Игра запущена",update?"Для установки закройте MGSV и дождитесь синхронизации Steam. Лаунчер сам заметит выход из игры.":"Изменять мод можно после выхода из игры. При следующем запуске лаунчер снова проверит обновления.","#FBC064");
      else if(update)Status("Доступно обновление",Releases.Latest.Note,"#FBC064");
      else Status(Releases.Online?"Мод обновлён":"Можно играть","Проверьте, что у напарника такая же версия. В вертолёте хост отправляет приглашение клавишами V и стрелка вправо.","#98DDA9");
    }
    string Settings {get{return Path.Combine(Releases.Root,"game.txt");}}
    string Detect(){
      if(game!=null)return game;
      if(File.Exists(Settings)){
        string p=File.ReadAllText(Settings).Trim();
        if(System.Text.RegularExpressions.Regex.IsMatch(p,@"^[a-zA-Z]:\\") && File.Exists(Path.Combine(p,"mgsvtpp.exe")))return p;
      }
      return Game.Find();
    }
    internal async void Scan(){
      if(busy)return;
      Busy(true);
      Status("Проверяю версию…","Сверяю файлы игры и подпись пакета с GitHub.","#FFBE59");
      T("Network").Text="Проверка обновлений…";
      warning=null;current=null;
      string role=null;
      try{
        await Task.Run(()=>{
           Releases.Local();
           game=Detect();
           role=game==null?null:Game.Role(game);
           warning=game==null?"Выберите MGS_TPP с установленным модом Campaign Duo 0.2.0.":Game.Warning(game);
           var net=Task.Run(()=>Releases.Refresh());
           string hash=null;
           try{if(warning==null)hash=Engine.Run("check",game,null,null);}catch(Exception e){warning=e.Message;}
           net.GetAwaiter().GetResult();
           if(warning==null && Releases.Label(hash)==null)warning="Неизвестная версия 00.dat. Убедитесь, что выбран Campaign Duo 0.2.0 или обновление лаунчера.";
           if(warning==null)current=hash;
           running=Game.IsRunning();
        });
      }catch(Exception e){warning=e.Message;}
      T("Role").Text=role??"";
      Render();
    }
    void Pick(){
      var f=new OpenFileDialog{Title="Выберите mgsvtpp.exe в папке MGS_TPP",FileName="mgsvtpp.exe",Filter="Metal Gear Solid V|mgsvtpp.exe",CheckFileExists=true};
      if(Directory.Exists(game))f.InitialDirectory=game;
      if(f.ShowDialog(W)!=true)return;
      var p=Path.GetDirectoryName(f.FileName);
      if(!System.Text.RegularExpressions.Regex.IsMatch(p,@"^[A-Za-z]:\\"))throw new IOException("Выберите игру на локальном диске.");
      Channel.Save(Settings,Encoding.UTF8.GetBytes(p));game=p;Scan();
    }
    async void Change(bool rollback){
      if(busy || current==null)return;
      if(Game.IsRunning()){running=true;Render();return;}
      if(rollback && MessageBox.Show(W,"Вернуть файлы мода к версии 0.2.0? Прогресс останется в основном сохранении.","Откат мода",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
      Busy(true);locked=true;B("CloseBtn").IsEnabled=false;
      Status("Проверяю файлы…","Дождитесь окончания операции. Не запускайте игру.","#FFBD57");
      Exception problem=null;
      try{
        current=await Task.Run(()=>Releases.Change(game,current,rollback,msg=>W.Dispatcher.BeginInvoke(new Action(()=>T("Title").Text=msg))));
        warning=null;
      }catch(Exception e){problem=e;}
      finally{locked=false;B("CloseBtn").IsEnabled=true;}
      if(problem!=null){Busy(false);Error(problem);Scan();return;}
      Render();
      Status(rollback?"Версия 0.2.0 восстановлена":"Мод обновлён до "+Releases.Label(current),"Резервная копия сохранена. Перед запуском убедитесь, что у напарника такая же версия.","#98DDA9");
    }
    [STAThread] public static void Main(){
      try{
        using(var mutex=new Mutex(true,@"Local\MGSV-Campaign-Duo-Launcher-v1",out first)){
          if(!first){MessageBox.Show("Лаунчер уже открыт.","Campaign Duo");return;}
          var app=new Application();
          var host=new App(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"MGSV-Campaign-Duo"));
          app.Run(host.W);
        }
      }catch(Exception e){MessageBox.Show(e.Message,"Campaign Duo",MessageBoxButton.OK,MessageBoxImage.Warning);}
    }
    static bool first;
  }
}
