using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using System.Threading;

namespace SisuanProgress {
 public class Registry { public List<Job> jobs {get;set;} public List<Job> archived_jobs {get;set;} }
 public class Job { public string id {get;set;} public string name {get;set;} public string progress_path {get;set;} public string adapter {get;set;} public string source_path {get;set;} }
 public class Progress {
  public string live_summary {get;set;} public string phase {get;set;} public long? allocated {get;set;} public long failed {get;set;} public long quarantined {get;set;}
  public string status {get;set;} public long completed {get;set;} public long total {get;set;}
  public double? elapsed_seconds {get;set;} public string detail {get;set;} public string elapsed_scope {get;set;} public string eta_policy {get;set;} public string eta_updated_at {get;set;} public string updated_at {get;set;}
  public double? overall_eta_seconds {get;set;} public string overall_eta_label {get;set;} public string overall_eta_updated_at {get;set;} public string overall_eta_detail {get;set;} public string eta_label {get;set;} public string eta_detail {get;set;}
  public double? eta_seconds {get;set;} public int? pid {get;set;}
  public double? stale_after_seconds {get;set;}
 }
 public class View {
  public string Status; public double? Elapsed; public double? Remaining; public double? EstimatedTotal;
  public long Allocated; public long Unallocated; public bool AllocationKnown;
  public double Percent; public bool Stale; public bool Alive;
 }
 public class PoolItem {public string id {get;set;} public string state {get;set;} }
 public class PoolSnapshot {public string time {get;set;} public long total {get;set;} public Dictionary<string,long> counts {get;set;} public List<PoolItem> items {get;set;} }
 public static class Data {
  public static T Read<T>(string path) {
   using(var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
   using(var r=new StreamReader(f,Encoding.UTF8,true)) return new JavaScriptSerializer().Deserialize<T>(r.ReadToEnd().TrimStart('\uFEFF'));
  }
  public static Progress ReadJob(Job job,string baseDir) {
   if(!String.IsNullOrWhiteSpace(job.progress_path)) {
    string path=Path.IsPathRooted(job.progress_path)?job.progress_path:Path.Combine(baseDir,job.progress_path);
    if(File.Exists(path)||String.IsNullOrWhiteSpace(job.adapter)) {
     var p=Read<Progress>(path);
     if(p.phase=="shared_pool") {
      try {
       var pool=Read<PoolSnapshot>(Path.Combine(Path.GetDirectoryName(path),"pool_status.json"));
       var seen=new HashSet<string>();long done=0,active=0;
       foreach(var item in pool.items) {if(!seen.Add(item.id))throw new InvalidDataException("Duplicate pool task ID");if(item.state=="complete")done++;if(item.state=="running")active++;}
       if(done!=pool.counts["complete"]||active!=pool.counts["running"]||pool.total!=p.total)throw new InvalidDataException("Pool count mismatch");
       p.completed=done;p.allocated=active;p.updated_at=pool.time;p.failed=pool.counts["failed"];p.quarantined=pool.counts["quarantined"];
      } catch {p.allocated=null;}
     }
     return p;
    }
   }
   if(String.IsNullOrWhiteSpace(job.adapter))throw new FileNotFoundException();
   var args=new Dictionary<string,object>();args["adapter"]=job.adapter;args["source_path"]=String.IsNullOrWhiteSpace(job.source_path)?baseDir:(Path.IsPathRooted(job.source_path)?job.source_path:Path.Combine(baseDir,job.source_path));args["id"]=job.id;args["name"]=job.name;
   var canonical=LegacyAdapters.Read(args);var serializer=new JavaScriptSerializer();return serializer.Deserialize<Progress>(serializer.Serialize(canonical));
  }
  public static bool Alive(int id) {try {return !Process.GetProcessById(id).HasExited;} catch {return false;} }
  public static void Validate(Progress p) {
   DateTimeOffset time;
   if(p==null || String.IsNullOrWhiteSpace(p.status) || p.completed<0 || p.total<0 || p.completed>p.total ||
      (p.allocated.HasValue && (p.allocated.Value<0 || p.allocated.Value>p.total-p.completed)) ||
      (p.elapsed_seconds.HasValue && (!Finite(p.elapsed_seconds.Value) || p.elapsed_seconds.Value<0)) ||
      !DateTimeOffset.TryParse(p.updated_at,CultureInfo.InvariantCulture,DateTimeStyles.RoundtripKind,out time) ||
      (p.eta_seconds.HasValue && (!Finite(p.eta_seconds.Value)||p.eta_seconds.Value<0)) ||
      (p.stale_after_seconds.HasValue && (!Finite(p.stale_after_seconds.Value)||p.stale_after_seconds.Value<=0)))
       throw new InvalidDataException("Invalid progress checkpoint");
  }
  public static bool Finite(double n) {return !Double.IsNaN(n)&&!Double.IsInfinity(n);}
  public static View Project(Progress p,DateTimeOffset now,bool readOK,Func<int,bool> alive) {
   Validate(p); var v=new View();
   double age=(now-DateTimeOffset.Parse(p.updated_at,CultureInfo.InvariantCulture)).TotalSeconds;
   double etaAge=age;DateTimeOffset etaTime;if(!String.IsNullOrEmpty(p.eta_updated_at)&&DateTimeOffset.TryParse(p.eta_updated_at,out etaTime))etaAge=(now-etaTime).TotalSeconds;double limit=p.stale_after_seconds??120;
   string status=p.status.ToLowerInvariant(); bool running=status=="running";
   v.Alive=!p.pid.HasValue||alive(p.pid.Value);
   v.Stale=!readOK||(running&&(age>limit||age< -30));
   v.Status=status; v.Percent=p.total==0?0:100.0*p.completed/p.total;
   v.AllocationKnown=p.completed==p.total || (p.allocated.HasValue && readOK && age<=limit && age>=-30 && v.Alive);
   v.Allocated=v.AllocationKnown ? (p.completed==p.total?0:p.allocated.Value) : 0;
   v.Unallocated=p.total-p.completed-v.Allocated;
   v.Elapsed=p.elapsed_seconds;
   bool advancing=running&&v.Alive&&!v.Stale;
   if(advancing && v.Elapsed.HasValue) v.Elapsed+=Math.Max(0,age);
   if(running&&!v.Alive) v.Status="stopped";
   if(status=="completed") {v.Remaining=0;if(String.IsNullOrEmpty(p.elapsed_scope))v.EstimatedTotal=p.elapsed_seconds;}
   else if(advancing&&p.total>0&&p.completed<p.total) {
    if(p.eta_seconds.HasValue) {double estimate=p.eta_seconds.Value-Math.Max(0,etaAge);if(estimate>0)v.Remaining=estimate;}
    else if(p.eta_policy!="observed_completion_rate_only"&&p.completed>=2&&p.elapsed_seconds.HasValue&&p.elapsed_seconds.Value>0) {
     // Rates use checkpoint time, not time since last completed unit.
     double estimate=p.elapsed_seconds.Value/p.completed*(p.total-p.completed);
     if(estimate>Math.Max(0,age))v.Remaining=estimate-Math.Max(0,age);
    }
    if(v.Remaining.HasValue && String.IsNullOrEmpty(p.elapsed_scope))v.EstimatedTotal=v.Elapsed+v.Remaining.Value;
   }
   return v;
  }
  public static string Duration(double? maybeSeconds) {
   if(!maybeSeconds.HasValue)return "—";
   double seconds=maybeSeconds.Value;
   if(!Finite(seconds)||seconds<0)return "—";
   long s=(long)Math.Min(seconds,3153600000d);
   if(s>=86400)return String.Format("{0}天 {1:00}:{2:00}:{3:00}",s/86400,s/3600%24,s/60%60,s%60);
   return String.Format("{0:00}:{1:00}:{2:00}",s/3600,s/60%60,s%60);
  }
  public static string StatusText(string s) {
   switch(s) {case "running":return "运行中";case "paused":return "已暂停";case "queued":return "排队中";
    case "completed":return "已完成";case "failed":return "失败";case "stopped":return "进程已退出";
    case "preparing":return "准备中";case "stalled":return "停滞";default:return s;}
  }
 }
 public class DisplaySettings {
  public int RefreshSeconds {get;set;} public Dictionary<string,string> JobAliases {get;set;}
  public int FontPercent {get;set;} public string TextColor {get;set;} public string BackgroundColor {get;set;} public string TextBackingColor {get;set;}
  public bool TransparentBackground {get;set;} public bool TextBacking {get;set;}
  public DisplaySettings() {RefreshSeconds=90;JobAliases=new Dictionary<string,string>();FontPercent=100;TextColor="#FFFFFF";BackgroundColor="#151B25";TextBackingColor="#232A36";TransparentBackground=true;TextBacking=false;}
  public DisplaySettings Copy() {return new DisplaySettings{RefreshSeconds=RefreshSeconds,JobAliases=new Dictionary<string,string>(JobAliases??new Dictionary<string,string>()),FontPercent=FontPercent,TextColor=TextColor,BackgroundColor=BackgroundColor,TextBackingColor=TextBackingColor,TransparentBackground=TransparentBackground,TextBacking=TextBacking};}
  public void Validate() {if(RefreshSeconds<30||RefreshSeconds>600)throw new InvalidDataException("刷新间隔必须为 30–600 秒");if(JobAliases==null)JobAliases=new Dictionary<string,string>();if(FontPercent<80||FontPercent>160)throw new InvalidDataException("字号必须在 80–160% 范围内");foreach(string s in new[]{TextColor,BackgroundColor,TextBackingColor}){if(s==null||!System.Text.RegularExpressions.Regex.IsMatch(s,"^#[0-9A-Fa-f]{6}$"))throw new InvalidDataException("颜色格式必须为 #RRGGBB");}}
 }
 public class DisplaySettingsForm:Form {
  List<Job> jobs;DisplaySettings value; Action<DisplaySettings> preview,save;NumericUpDown percent;CheckBox transparent,backing;TableLayoutPanel table;bool initializing;
  public DisplaySettingsForm(DisplaySettings initial,List<Job> taskList,Action<DisplaySettings> onPreview,Action<DisplaySettings> onSave) {
   jobs=taskList;value=initial.Copy();preview=onPreview;save=onSave;Text="显示设置";Font=new Font("Microsoft YaHei UI",10);AutoScaleMode=AutoScaleMode.Dpi;ClientSize=new Size(550,460);MinimumSize=new Size(566,499);StartPosition=FormStartPosition.CenterParent;TopMost=true;MaximizeBox=false;MinimizeBox=false;
   table=new TableLayoutPanel();table.Dock=DockStyle.Fill;table.Padding=new Padding(14);table.ColumnCount=2;table.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,145));table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));Controls.Add(table);Build();
  }
  void Row(string caption,Control control) {int row=table.RowCount++;table.RowStyles.Add(new RowStyle(SizeType.AutoSize));var label=new Label{Text=caption,AutoSize=true,Margin=new Padding(3,8,3,8)};table.Controls.Add(label,0,row);control.Dock=DockStyle.Fill;control.Margin=new Padding(3,5,3,5);table.Controls.Add(control,1,row);}
  void Changed() {if(!initializing){value.Validate();preview(value.Copy());}}
  void Build() {
   initializing=true;while(table.Controls.Count>0){var c=table.Controls[0];table.Controls.Remove(c);c.Dispose();}table.RowCount=0;table.RowStyles.Clear();
   percent=new NumericUpDown{Minimum=80,Maximum=160,Increment=5,Value=value.FontPercent,AccessibleName="字号百分比"};percent.ValueChanged+=(s,e)=>{value.FontPercent=(int)percent.Value;Changed();};Row("字号（80–160%）",percent);
   var interval=new NumericUpDown{Minimum=30,Maximum=600,Increment=30,Value=value.RefreshSeconds,AccessibleName="HPC刷新间隔秒"};interval.ValueChanged+=(s,e)=>{value.RefreshSeconds=(int)interval.Value;Changed();};Row("HPC 刷新（秒）",interval);
   var names=new Button{Text="编辑任务名称…",AutoSize=false,Height=32,MaximumSize=new Size(0,32)};names.Click+=(s,e)=>{using(var dialog=new JobNamesForm(jobs,value.JobAliases)){if(dialog.ShowDialog(this)==DialogResult.OK){value.JobAliases=dialog.Aliases;Changed();}}};Row("任务显示名称",names);
   Row("文字颜色",Colors(value.TextColor,c=>value.TextColor=c));Row("背景颜色",Colors(value.BackgroundColor,c=>value.BackgroundColor=c));Row("文字衬底颜色",Colors(value.TextBackingColor,c=>value.TextBackingColor=c));
   transparent=new CheckBox{Text="透明背景",AutoSize=true,Checked=value.TransparentBackground};transparent.CheckedChanged+=(s,e)=>{value.TransparentBackground=transparent.Checked;Changed();};Row("窗口",transparent);
   backing=new CheckBox{Text="显示文字衬底",AutoSize=true,Checked=value.TextBacking};backing.CheckedChanged+=(s,e)=>{value.TextBacking=backing.Checked;Changed();};Row("可读性",backing);
   var buttons=new FlowLayoutPanel{AutoSize=true,WrapContents=true};var reset=new Button{Text="恢复默认",AutoSize=true};reset.Click+=(s,e)=>{value=new DisplaySettings();Build();Changed();};var apply=new Button{Text="应用并保存",AutoSize=true};apply.Click+=(s,e)=>{try{save(value.Copy());DialogResult=DialogResult.OK;Close();}catch(Exception ex){MessageBox.Show(this,ex.Message,"保存设置失败");}};var cancel=new Button{Text="取消",AutoSize=true};cancel.Click+=(s,e)=>{DialogResult=DialogResult.Cancel;Close();};buttons.Controls.AddRange(new Control[]{reset,apply,cancel});Row("选择即预览",buttons);AcceptButton=apply;CancelButton=cancel;initializing=false;
  }
  Control Colors(string current,Action<string> changed) {
   var combo=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,AccessibleName="颜色预设或自定义"};
   string[] choices={"白色 #FFFFFF","浅灰 #DDE5EE","黑色 #000000","深蓝 #151B25","深灰 #232A36","黄色 #FFE082","绿色 #80CBC4","当前 "+current,"自定义…"};combo.Items.AddRange(choices);combo.SelectedIndex=7;
   combo.SelectedIndexChanged+=(s,e)=>{string selection=combo.Text;if(selection=="自定义…"){using(var dialog=new ColorDialog{Color=ColorTranslator.FromHtml(current),FullOpen=true}){if(dialog.ShowDialog(this)!=DialogResult.OK){combo.SelectedIndex=7;return;}current=String.Format("#{0:X2}{1:X2}{2:X2}",dialog.Color.R,dialog.Color.G,dialog.Color.B);combo.Items[7]="当前 "+current;combo.SelectedIndex=7;}}else{current=selection.Substring(selection.LastIndexOf('#'));}changed(current);Changed();};return combo;
  }
 }
 public class JobNamesForm:Form {
  public Dictionary<string,string> Aliases;Dictionary<string,TextBox> fields=new Dictionary<string,TextBox>();
  public JobNamesForm(List<Job> jobs,Dictionary<string,string> aliases) {
   Aliases=new Dictionary<string,string>(aliases);Text="任务显示名称";Font=new Font("Microsoft YaHei UI",10);ClientSize=new Size(690,430);StartPosition=FormStartPosition.CenterParent;TopMost=true;
   var buttons=new FlowLayoutPanel{Dock=DockStyle.Bottom,Height=45};var reset=new Button{Text="恢复默认",AutoSize=true};var save=new Button{Text="确定",AutoSize=true};var cancel=new Button{Text="取消",AutoSize=true};buttons.Controls.AddRange(new Control[]{reset,save,cancel});Controls.Add(buttons);
   var rows=new TableLayoutPanel{Dock=DockStyle.Fill,AutoScroll=true,ColumnCount=1,Padding=new Padding(12)};Controls.Add(rows);rows.BringToFront();
   foreach(var job in jobs){rows.RowStyles.Add(new RowStyle(SizeType.AutoSize));rows.Controls.Add(new Label{Text=job.name??job.id,AutoSize=true,Margin=new Padding(3,10,3,2)});string alias;var box=new TextBox{Text=aliases.TryGetValue(job.id,out alias)?alias:"",AccessibleName=job.id+" 显示名称",Dock=DockStyle.Top,MaxLength=160};fields[job.id]=box;rows.RowStyles.Add(new RowStyle(SizeType.AutoSize));rows.Controls.Add(box);}
   reset.Click+=(s,e)=>{foreach(var box in fields.Values)box.Text="";};save.Click+=(s,e)=>{foreach(var pair in fields){string value=pair.Value.Text.Trim();if(value.Length==0)Aliases.Remove(pair.Key);else Aliases[pair.Key]=value;}DialogResult=DialogResult.OK;Close();};cancel.Click+=(s,e)=>{DialogResult=DialogResult.Cancel;Close();};AcceptButton=save;CancelButton=cancel;
  }
 }
 public class OutlinedLabel:Label {
  public OutlinedLabel() {SetStyle(ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.SupportsTransparentBackColor,true);BackColor=Color.Transparent;}
  protected override void OnPaint(PaintEventArgs e) {
   if(String.IsNullOrEmpty(Text))return;
   e.Graphics.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
   using(var path=new System.Drawing.Drawing2D.GraphicsPath())
   using(var format=new StringFormat(StringFormat.GenericDefault))
   using(var outline=new Pen(Color.White,1.2f))
   using(var fill=new SolidBrush(ForeColor)) {
    format.FormatFlags=0;format.Trimming=StringTrimming.None;
    path.AddString(Text,Font.FontFamily,(int)Font.Style,Font.SizeInPoints*e.Graphics.DpiY/72f,new RectangleF(2,1,Math.Max(1,Width-4),Math.Max(1,Height-2)),format);
    outline.LineJoin=System.Drawing.Drawing2D.LineJoin.Round;e.Graphics.DrawPath(outline,path);e.Graphics.FillPath(fill,path);
   }
  }
 }
 public class SegmentedBar:Control {
  public long Completed,Allocated,Total;
  public SegmentedBar(){SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);}
  protected override void OnPaint(PaintEventArgs e){
   e.Graphics.Clear(Color.White);
   if(Total>0){float green=(float)(Width*(double)Completed/Total),yellow=(float)(Width*(double)Allocated/Total);
    using(var g=new SolidBrush(Color.FromArgb(46,204,113)))e.Graphics.FillRectangle(g,0,0,green,Height);
    using(var y=new SolidBrush(Color.FromArgb(255,204,0)))e.Graphics.FillRectangle(y,green,0,yellow,Height);
   }
  }
 }
 public class Card:Panel {
  public Job Job; public Progress Last; Label title,state,counts,time,eta,updated; SegmentedBar bar;ToolTip details=new ToolTip();
  public Card(Job job) {
   Job=job; Height=173;Width=348;BackColor=Color.FromArgb(35,42,54);Margin=new Padding(0,0,0,9);Padding=new Padding(12);
   title=L(12,9,320,23,10,FontStyle.Bold); title.Text=job.name??job.id;
   state=L(12,34,320,20,9,FontStyle.Regular);state.ForeColor=Color.FromArgb(115,205,180);
   counts=L(12,58,320,24,9,FontStyle.Bold);
   bar=new SegmentedBar();bar.SetBounds(12,88,320,7);Controls.Add(bar);
   time=L(12,103,320,20,9,FontStyle.Regular);eta=L(12,125,320,20,9,FontStyle.Regular);
   updated=L(12,149,320,16,8,FontStyle.Regular);updated.ForeColor=Color.FromArgb(162,173,191);updated.Visible=false;
  }
  Label L(int x,int y,int w,int h,float size,FontStyle style) {var l=new OutlinedLabel();l.SetBounds(x,y,w,h);l.Tag=size;l.Font=new Font("Microsoft YaHei UI",size,style);l.ForeColor=Color.WhiteSmoke;l.BackColor=Color.Transparent;Controls.Add(l);return l;}
  public void ApplySettings(DisplaySettings settings,int width) {
   string alias;title.Text=settings.JobAliases.TryGetValue(Job.id,out alias)&&!String.IsNullOrWhiteSpace(alias)?alias:(Job.name??Job.id);Width=width;foreach(var label in new[]{title,state,counts,time,eta}) {float size=(float)label.Tag*settings.FontPercent/100f;if(Math.Abs(label.Font.Size-size)>0.01){var old=label.Font;label.Font=new Font(old.FontFamily,size,old.Style);}label.ForeColor=ColorTranslator.FromHtml(settings.TextColor);label.BackColor=settings.TextBacking?ColorTranslator.FromHtml(settings.TextBackingColor):Color.Transparent;}LayoutContent();
  }
  void LayoutContent() {
   int y=9,w=Math.Max(80,Width-24);using(var g=CreateGraphics())foreach(var label in new[]{title,state,counts,time,eta}) {
    if(label==time){bar.SetBounds(12,y+2,w,7);y+=18;}
    int height=(int)Math.Ceiling(g.MeasureString(String.IsNullOrEmpty(label.Text)?" ":label.Text,label.Font,Math.Max(1,w-8),StringFormat.GenericDefault).Height)+8;
    label.SetBounds(12,y,w,height);y+=height+3;
   }Height=y+6;
  }
  public void RefreshData(string baseDir) {
   bool ok=true; string path=Job.progress_path;
   try {var p=Data.ReadJob(Job,baseDir);Data.Validate(p);Last=p;} catch {ok=false;}
   if(Last==null) {state.Text="等待 checkpoint";counts.Text="— / —    —%";time.Text="已运行  —";eta.Text="预计剩余  估算中";updated.Text="尚无有效进度数据";return;}
   var v=Data.Project(Last,DateTimeOffset.UtcNow,ok,Data.Alive);
   state.Text=Data.StatusText(v.Status)+(v.Stale?" · 数据待更新":"");
   state.ForeColor=v.Stale||v.Status=="failed"||v.Status=="stopped"?Color.FromArgb(255,190,110):Color.FromArgb(115,205,180);
   counts.Text=v.AllocationKnown?String.Format("完成 {0:N0} · 已分配 {1:N0} · 待分配 {2:N0}",Last.completed,v.Allocated,v.Unallocated):String.Format("完成 {0:N0} / {1:N0} · 分配状态未知",Last.completed,Last.total);
   bar.Completed=Last.completed;bar.Allocated=v.Allocated;bar.Total=Last.total;bar.Invalidate();
   if(Last.failed+Last.quarantined>0)state.Text+=String.Format(" · 异常 {0:N0}",Last.failed+Last.quarantined);
   details.SetToolTip(bar,"绿色：已完成且有结果；黄色：已领取的有效任务；白色：未分配余量。分配未知时白色仅表示未完成。");
   string scope=Last.elapsed_scope=="current_batch"?"（当前批次）":Last.elapsed_scope=="paired_batch"?"（配对批次）":String.IsNullOrEmpty(Last.elapsed_scope)?"":"（当前阶段）";
   time.Text=!v.Elapsed.HasValue&&!String.IsNullOrWhiteSpace(Last.detail)?Last.detail:"已运行"+scope+"  "+Data.Duration(v.Elapsed);
   if(!String.IsNullOrWhiteSpace(Last.live_summary))time.Text+="\n"+Last.live_summary;
   foreach(Control control in new Control[]{title,state,counts,time,eta})details.SetToolTip(control,Last.detail??"");
   eta.Text="预计剩余  "+(v.Remaining.HasValue?Data.Duration(v.Remaining.Value):(v.Status=="paused"?"暂停计时":"估算中"));
   if(v.Status=="completed") {eta.Text="已完成 · 剩余 0";details.SetToolTip(eta,"本卡片模型和必要评价已完成；整体汇总另按任务安排");}
   else if(!String.IsNullOrWhiteSpace(Last.eta_label)) {DateTimeOffset estimated;string stamp=DateTimeOffset.TryParse(Last.eta_updated_at,out estimated)?estimated.ToLocalTime().ToString("HH:mm"):"";bool old=DateTimeOffset.TryParse(Last.eta_updated_at,out estimated)&&(DateTimeOffset.UtcNow-estimated).TotalSeconds>(Last.stale_after_seconds??300);eta.Text="预计剩余  "+Last.eta_label+(old?" · 待更新":"");details.SetToolTip(eta,"本卡片场景的训练 / 评价 / 汇总。 "+(Last.eta_detail??Last.eta_label));}
   updated.Text=v.EstimatedTotal.HasValue?"预计总用时  "+Data.Duration(v.EstimatedTotal.Value):"更新于  "+DateTimeOffset.Parse(Last.updated_at).ToLocalTime().ToString("MM-dd HH:mm:ss");
  }
  static string Approximate(double seconds) {return seconds>=172800?"约 "+(seconds/86400).ToString("0.0")+" 天":seconds>=3600?"约 "+(seconds/3600).ToString("0.0")+" 小时":"约 "+Math.Max(1,Math.Round(seconds/60)).ToString("0")+" 分钟";}
  protected override void Dispose(bool disposing) {if(disposing)details.Dispose();base.Dispose(disposing);}
 }
 public class SavedPosition {public int X {get;set;} public int Y {get;set;} }
 public static class Placement {
  public static Point Restore(Point saved,Size size,Rectangle[] areas,Rectangle primary) {
   // Only require a usable header segment; preserve negative multi-monitor coordinates.
   Rectangle header=new Rectangle(saved.X,saved.Y,size.Width,48);
   foreach(var area in areas) {Rectangle visible=Rectangle.Intersect(header,area);if(visible.Width>=80&&visible.Height>=24)return saved;}
   return new Point(primary.Right-size.Width-16,primary.Top+16);
  }
 }
 public class MonitorForm:Form {
  string registryPath,baseDir,positionPath,lastRegistry="";FlowLayoutPanel list;Label footer;System.Windows.Forms.Timer timer;Dictionary<string,Card> cards=new Dictionary<string,Card>();
  Point dragStart; bool dragging; bool transparentBackground=true;bool showHistory=false;Panel header;Label headerTitle;OutlinedLabel settingsButton,closeButton;ToolStripMenuItem transparency;
  DisplaySettings display=new DisplaySettings();string settingsPath;
  static readonly Color ClearKey=Color.FromArgb(254,255,254);
  public MonitorForm(string path) {
   registryPath=Path.GetFullPath(path);baseDir=Path.GetDirectoryName(registryPath);positionPath=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"window-position.json");
   settingsPath=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"settings.json");try{var saved=Data.Read<DisplaySettings>(settingsPath);saved.Validate();display=saved;}catch{}transparentBackground=display.TransparentBackground;
   Text="司算 · 计算监控";FormBorderStyle=FormBorderStyle.None;TopMost=true;ShowInTaskbar=true;BackColor=Color.FromArgb(21,27,37);
   ClientSize=new Size(382,Math.Max(250,Math.Min(820,Screen.PrimaryScreen.WorkingArea.Height-32)));MinimumSize=new Size(382,250);StartPosition=FormStartPosition.Manual;
   Rectangle area=Screen.PrimaryScreen.WorkingArea;Location=new Point(area.Right-Width-16,area.Top+16);
   try {var pos=Data.Read<SavedPosition>(positionPath);var screens=new List<Rectangle>();foreach(var screen in Screen.AllScreens)screens.Add(screen.WorkingArea);Location=Placement.Restore(new Point(pos.X,pos.Y),Size,screens.ToArray(),area);}catch{}
   header=new Panel();header.SetBounds(0,0,382,48);header.BackColor=Color.FromArgb(27,34,46);Controls.Add(header);
   var title=new OutlinedLabel();headerTitle=title;title.Text="司算 · 计算监控";title.Font=new Font("Microsoft YaHei UI",12,FontStyle.Bold);title.ForeColor=Color.White;title.BackColor=Color.Transparent;title.SetBounds(16,12,175,28);header.Controls.Add(title);
   var close=new OutlinedLabel();closeButton=close;close.Text="×";close.Cursor=Cursors.Hand;close.ForeColor=Color.LightGray;close.Font=new Font("Segoe UI",15);close.SetBounds(343,7,32,32);close.Click+=(s,e)=>Close();header.Controls.Add(close);
   settingsButton=new OutlinedLabel{Text="显示设置",AccessibleName="显示设置",BackColor=Color.Transparent,ForeColor=Color.White,Cursor=Cursors.Hand};settingsButton.SetBounds(230,8,105,32);settingsButton.Click+=(s,e)=>OpenSettings();header.Controls.Add(settingsButton);
   var tip=new ToolTip();tip.SetToolTip(close,"关闭进度窗，计算继续运行");tip.SetToolTip(title,"拖动到屏幕任意角落");
   foreach(Control c in new Control[]{header,title}) {c.MouseDown+=(s,e)=>{if(e.Button==MouseButtons.Left){dragging=true;dragStart=Cursor.Position;}};c.MouseMove+=(s,e)=>{if(dragging){Point p=Cursor.Position;Location=new Point(Left+p.X-dragStart.X,Top+p.Y-dragStart.Y);dragStart=p;}};c.MouseUp+=(s,e)=>{dragging=false;SavePosition();};}
   list=new FlowLayoutPanel();list.SetBounds(14,57,368,ClientSize.Height-92);list.AutoScroll=true;list.FlowDirection=FlowDirection.TopDown;list.WrapContents=false;Controls.Add(list);
   footer=new OutlinedLabel();footer.SetBounds(15,ClientSize.Height-27,355,19);footer.Font=new Font("Microsoft YaHei UI",8);footer.ForeColor=Color.FromArgb(160,174,190);footer.BackColor=Color.Transparent;Controls.Add(footer);
   var menu=new ContextMenuStrip();transparency=new ToolStripMenuItem("透明背景");transparency.CheckOnClick=true;transparency.Checked=display.TransparentBackground;
   transparency.CheckedChanged+=(s,e)=>{display.TransparentBackground=transparency.Checked;ApplyBackground();};menu.Items.Add(transparency);
   var settingsMenu=new ToolStripMenuItem("显示设置…");settingsMenu.Click+=(s,e)=>OpenSettings();menu.Items.Add(settingsMenu);
   var history=new ToolStripMenuItem("显示历史项目");history.CheckOnClick=true;history.CheckedChanged+=(s,e)=>{showHistory=history.Checked;lastRegistry="";RefreshAll();};menu.Items.Add(history);ContextMenuStrip=menu;
   tip.SetToolTip(title,"拖动文字跨屏移动 · 右键切换透明背景");ApplyBackground();
   timer=new System.Windows.Forms.Timer();timer.Interval=display.RefreshSeconds*1000;timer.Tick+=(s,e)=>RefreshAll();timer.Start();RefreshAll();
   FormClosing+=(s,e)=>SavePosition();FormClosed+=(s,e)=>timer.Dispose();
  }
  void ApplyBackground() {
   // Color-key only removes background pixels; text keeps its full opacity.
   Opacity=1.0;TransparencyKey=transparentBackground?ClearKey:Color.Empty;
   transparentBackground=display.TransparentBackground;TransparencyKey=transparentBackground?ClearKey:Color.Empty;
   BackColor=transparentBackground?ClearKey:ColorTranslator.FromHtml(display.BackgroundColor);
   header.BackColor=BackColor;
   list.BackColor=BackColor;
   foreach(var card in cards.Values)card.BackColor=BackColor;
   SetTextBackground(this);
   Invalidate(true);
  }
  void SetTextBackground(Control parent) {
   foreach(Control child in parent.Controls) {
    if(child is Label){child.BackColor=display.TextBacking?ColorTranslator.FromHtml(display.TextBackingColor):Color.Transparent;child.ForeColor=ColorTranslator.FromHtml(display.TextColor);}
    SetTextBackground(child);
   }
  }
  void SaveDisplay(DisplaySettings settings) {
   settings.Validate();string temp=settingsPath+".tmp";File.WriteAllText(temp,new JavaScriptSerializer().Serialize(settings),new UTF8Encoding(false));
   if(File.Exists(settingsPath))File.Replace(temp,settingsPath,null);else File.Move(temp,settingsPath);
   display=settings.Copy();ApplyDisplay();
  }
  List<Job> ReadTaskNames() {var r=Data.Read<Registry>(registryPath);var jobs=new List<Job>(r.jobs);if(r.archived_jobs!=null)jobs.AddRange(r.archived_jobs);return jobs;}
  void OpenSettings() {
   var original=display.Copy();using(var dialog=new DisplaySettingsForm(display,ReadTaskNames(),s=>{display=s;ApplyDisplay();},SaveDisplay)) {
    if(dialog.ShowDialog(this)!=DialogResult.OK){display=original;ApplyDisplay();}
   }
  }
  void SetFontSize(Control control,float size) {if(Math.Abs(control.Font.Size-size)>0.01){var old=control.Font;control.Font=new Font(old.FontFamily,size,old.Style);}}
  void ApplyDisplay() {
   if(timer!=null)timer.Interval=display.RefreshSeconds*1000;
   float scale=display.FontPercent/100f;Rectangle area=Screen.FromControl(this).WorkingArea;
   int width=Math.Max(382,Math.Min((int)Math.Ceiling(382*scale),area.Width-32));int head=(int)Math.Ceiling(48*scale);
   SetFontSize(headerTitle,12*scale);SetFontSize(settingsButton,9*scale);SetFontSize(footer,8*scale);SetFontSize(closeButton,15*scale);
   int buttonWidth=(int)Math.Ceiling(105*scale),closeWidth=(int)Math.Ceiling(32*scale);
   header.SetBounds(0,0,width,head);closeButton.SetBounds(width-closeWidth-7,7,closeWidth,head-14);
   settingsButton.SetBounds(closeButton.Left-buttonWidth-8,7,buttonWidth,head-14);headerTitle.SetBounds(16,8,Math.Max(60,settingsButton.Left-24),head-12);
   list.SuspendLayout();int content=0;foreach(var card in cards.Values){if(!card.Visible)continue;card.ApplySettings(display,width-34);content+=card.Height+card.Margin.Bottom;}
   int footerHeight;using(var g=CreateGraphics())footerHeight=(int)Math.Ceiling(g.MeasureString(footer.Text,footer.Font,width-38).Height)+8;
   int height=Math.Max(250,Math.Min(head+12+content+footerHeight+14,area.Height-32));ClientSize=new Size(width,height);
   int visibleLeft=Math.Max(area.Left,Math.Min(Left,area.Right-Width));
   int visibleTop=Math.Max(area.Top,Math.Min(Top,area.Bottom-Height));
   if(!dragging&&(visibleLeft!=Left||visibleTop!=Top)){Location=new Point(visibleLeft,visibleTop);SavePosition();}
   list.SetBounds(14,head+9,width-14,Math.Max(60,height-head-footerHeight-23));footer.SetBounds(15,height-footerHeight-6,width-30,footerHeight);list.ResumeLayout();
   if(transparency.Checked!=display.TransparentBackground)transparency.Checked=display.TransparentBackground;
   ApplyBackground();
  }
  void SavePosition() {try {File.WriteAllText(positionPath,new JavaScriptSerializer().Serialize(new SavedPosition{X=Left,Y=Top}),Encoding.UTF8);}catch{}}
  string SampleTime() {DateTimeOffset latest=DateTimeOffset.MinValue;foreach(var c in cards.Values){DateTimeOffset stamp;if(c.Last!=null&&DateTimeOffset.TryParse(c.Last.updated_at,out stamp)&&stamp>latest)latest=stamp;}return latest==DateTimeOffset.MinValue?"等待首次采样":"最新数据 "+latest.ToLocalTime().ToString("HH:mm:ss");}
  void RefreshAll() {
   bool registryOK=true;
   try {
    string raw=File.ReadAllText(registryPath,Encoding.UTF8).TrimStart('\uFEFF');
    if(raw!=lastRegistry) {
     var r=new JavaScriptSerializer().Deserialize<Registry>(raw);
     if(r==null||r.jobs==null)throw new InvalidDataException();
     if(showHistory && r.archived_jobs!=null)r.jobs.AddRange(r.archived_jobs);
     var seen=new HashSet<string>();foreach(var j in r.jobs)if(String.IsNullOrWhiteSpace(j.id)||(String.IsNullOrWhiteSpace(j.progress_path)&&String.IsNullOrWhiteSpace(j.adapter))||!seen.Add(j.id))throw new InvalidDataException();
     list.SuspendLayout();var old=cards;cards=new Dictionary<string,Card>();list.Controls.Clear();
     foreach(var j in r.jobs) {var card=new Card(j);if(old.ContainsKey(j.id))card.Last=old[j.id].Last;cards.Add(j.id,card);list.Controls.Add(card);}
     foreach(var c in old.Values)c.Dispose();list.ResumeLayout();lastRegistry=raw;
     ApplyBackground();
    }
   }catch {registryOK=false;}
   foreach(var c in cards.Values){c.RefreshData(baseDir);c.Visible=showHistory||c.Last==null||c.Last.status!="completed";}
   footer.Text=!registryOK?"任务清单待更新 · 保留上次有效信息":cards.Count==0?"尚未登记计算任务":SampleTime()+" · 每 "+display.RefreshSeconds+" 秒刷新";
   ApplyDisplay();
  }
 }
 public static class Program {
  [STAThread] public static int Main(string[] args) {
   string root=AppDomain.CurrentDomain.BaseDirectory,registry=Path.Combine(root,"jobs.json");
   for(int i=0;i<args.Length;i++) {
    if(args[i]=="--self-test")return SelfTest(i+1<args.Length?args[i+1]:Path.Combine(root,"self-test.json"));
    if(args[i]=="--registry"&&i+1<args.Length)registry=args[++i];
   }
   for(int i=0;i<args.Length;i++)if(args[i]=="--snapshot"&&i+1<args.Length)return Snapshot(registry,args[i+1]);
   bool first;using(var mutex=new Mutex(true,"Local\\SisuanProgressWidget",out first)) {
    if(!first)return 0;
    Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new MonitorForm(registry));return 0;
   }
  }
  static int Snapshot(string registry,string output) {
   var rows=new List<object>();var now=DateTimeOffset.UtcNow;
   try {var reg=Data.Read<Registry>(registry);foreach(var j in reg.jobs) {
    try {var p=Data.ReadJob(j,Path.GetDirectoryName(Path.GetFullPath(registry)));var v=Data.Project(p,now,true,Data.Alive);rows.Add(new{id=j.id,name=j.name,checkpoint=p,view=v});}
    catch(Exception e){rows.Add(new{id=j.id,error=e.Message});}
   }File.WriteAllText(output,new JavaScriptSerializer().Serialize(new{at=now.ToString("o"),jobs=rows}),Encoding.UTF8);return 0;}
   catch(Exception e){File.WriteAllText(output,new JavaScriptSerializer().Serialize(new{error=e.Message}),Encoding.UTF8);return 1;}
  }
  static int SelfTest(string output) {
   var checks=new List<string>();string temp=Path.Combine(Path.GetTempPath(),"SisuanProgressTest_"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(temp);
   try {
    DateTimeOffset now=new DateTimeOffset(2026,11,6,22,0,0,TimeSpan.Zero);
    var p=new Progress{status="running",completed=10,total=100,elapsed_seconds=100,updated_at=now.AddSeconds(-10).ToString("o"),pid=7};
    var v=Data.Project(p,now,true,x=>true);Assert(v.Elapsed==110&&v.Remaining==890&&v.Percent==10,"running extrapolation and checkpoint throughput",checks);
    p.status="paused";v=Data.Project(p,now.AddHours(5),true,x=>true);Assert(v.Elapsed==100&&!v.Remaining.HasValue&&!v.Stale,"paused clock remains frozen",checks);
    p.status="running";v=Data.Project(p,now,true,x=>false);Assert(v.Status=="stopped"&&v.Elapsed==100&&!v.Remaining.HasValue,"dead process cannot advance",checks);
    v=Data.Project(p,now.AddMinutes(10),true,x=>true);Assert(v.Stale&&v.Elapsed==100&&!v.Remaining.HasValue,"stale checkpoint cannot advance",checks);
    p.updated_at=now.AddMinutes(5).ToString("o");v=Data.Project(p,now,true,x=>true);Assert(v.Stale&&v.Elapsed==100,"future timestamp quarantined",checks);
    p.updated_at=now.ToString("o");p.completed=0;v=Data.Project(p,now,true,x=>true);Assert(!v.Remaining.HasValue,"zero progress has no ETA",checks);
    p.completed=1;v=Data.Project(p,now,true,x=>true);Assert(!v.Remaining.HasValue,"one unit does not infer rate",checks);
    p.eta_seconds=42;v=Data.Project(p,now,true,x=>true);Assert(v.Remaining==42,"explicit ETA accepted",checks);
    p.status="completed";p.completed=100;v=Data.Project(p,now.AddHours(1),true,x=>true);Assert(v.Remaining==0&&v.Elapsed==100&&v.Percent==100,"completed freezes at finish",checks);
    p.status="running";p.completed=10;p.eta_seconds=null;
    string file=Path.Combine(temp,"progress.json");File.WriteAllText(file,new JavaScriptSerializer().Serialize(p),Encoding.UTF8);var good=Data.Read<Progress>(file);Data.Validate(good);
    File.WriteAllText(file,"{\"status\":");bool invalid=false;try{Data.Read<Progress>(file);}catch{invalid=true;}
    v=Data.Project(good,now,false,x=>true);Assert(invalid&&v.Stale&&good.completed==10,"partial write retains last good checkpoint",checks);
    File.Delete(file);bool missing=false;try{Data.Read<Progress>(file);}catch{missing=true;}Assert(missing,"missing file is recoverable",checks);
    p.completed=101;bool badCount=false;try{Data.Validate(p);}catch{badCount=true;}Assert(badCount,"invalid counts rejected",checks);
    p.completed=10;p.elapsed_seconds=null;p.eta_seconds=null;v=Data.Project(p,now,true,x=>true);Assert(!v.Elapsed.HasValue&&!v.Remaining.HasValue,"unknown elapsed stays unknown",checks);
    p.elapsed_seconds=100;p.eta_policy="observed_completion_rate_only";v=Data.Project(p,now,true,x=>true);Assert(!v.Remaining.HasValue,"legacy fallback disabled",checks);p.eta_seconds=5;p.updated_at=now.AddSeconds(-10).ToString("o");p.eta_updated_at=now.ToString("o");v=Data.Project(p,now,true,x=>true);Assert(v.Remaining==5,"ETA timestamp independent of source mtime",checks);p.eta_updated_at=null;v=Data.Project(p,now,true,x=>true);Assert(!v.Remaining.HasValue,"expired ETA becomes estimating",checks);p.eta_updated_at=now.ToString("o");p.elapsed_scope="current_batch";v=Data.Project(p,now,true,x=>true);Assert(v.Remaining==5&&!v.EstimatedTotal.HasValue,"batch elapsed not reported as whole-job total",checks);p.elapsed_scope="paired_batch";v=Data.Project(p,now,true,x=>true);Assert(!v.EstimatedTotal.HasValue,"paired batch total suppressed",checks);
    var size=new Size(382,445);var primary=new Rectangle(0,0,1920,1040);var left=new Rectangle(-1920,0,1920,1080);
    var pos=Placement.Restore(new Point(-1800,50),size,new[]{primary,left},primary);Assert(pos.X==-1800&&pos.Y==50,"negative multi-monitor coordinates preserved",checks);
    pos=Placement.Restore(new Point(-1800,50),size,new[]{primary},primary);Assert(pos.X==1522&&pos.Y==16,"disconnected monitor restores visible primary",checks);
    pos=Placement.Restore(new Point(50,60),size,new[]{primary},primary);Assert(pos.X==50&&pos.Y==60,"normal saved position preserved",checks);
    Assert(Data.Duration(90061)=="1天 01:01:01","duration formatting",checks);
    File.WriteAllText(output,new JavaScriptSerializer().Serialize(new {status="PASS",count=checks.Count,checks=checks}),Encoding.UTF8);return 0;
   }catch(Exception e){File.WriteAllText(output,new JavaScriptSerializer().Serialize(new{status="FAIL",error=e.ToString(),checks=checks}),Encoding.UTF8);return 1;}
   finally {try{Directory.Delete(temp,true);}catch{}}
  }
  static void Assert(bool condition,string label,List<string> checks) {if(!condition)throw new Exception(label);checks.Add(label);}
 }
}
