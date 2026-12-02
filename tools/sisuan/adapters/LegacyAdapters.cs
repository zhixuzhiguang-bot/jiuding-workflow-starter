using System;
using System.IO;
using System.Collections.Generic;
using System.Collections;
using System.Globalization;
using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

// Read-only bridge for the existing checkpoint formats. Never writes to a job directory.
public static class LegacyAdapters
{
    class Observation { public int Count; public DateTime Since; public string Status; }
    static readonly Dictionary<string, Observation> Observations = new Dictionary<string, Observation>();
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 2097152 };
    static string Str(Dictionary<string, object> d, string k, string fallback) { object x; return d.TryGetValue(k,out x) && x!=null ? Convert.ToString(x,CultureInfo.InvariantCulture):fallback; }
    static double? Num(Dictionary<string, object> d, string k) { object x; double n; return d.TryGetValue(k,out x) && x!=null && Double.TryParse(Convert.ToString(x,CultureInfo.InvariantCulture),NumberStyles.Float,CultureInfo.InvariantCulture,out n) && !Double.IsNaN(n) && !Double.IsInfinity(n) ? (double?)n : null; }
    static Dictionary<string,object> Load(string p) { if(new FileInfo(p).Length>2097152) throw new IOException("Status file too large"); return Json.Deserialize<Dictionary<string,object>>(File.ReadAllText(p)); }
    static bool Alive(int pid) { try { using(Process p=Process.GetProcessById(pid)) return !p.HasExited; } catch { return false; } }
    static DateTime Unix(double x) { return new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc).AddSeconds(x); }
    static int FileCount(string dir,string pattern,string regex,int max) {
        if(!Directory.Exists(dir)) return 0;
        HashSet<int> seen=new HashSet<int>();
        foreach(string p in Directory.GetFiles(dir,pattern)) { Match m=Regex.Match(Path.GetFileName(p),regex); int id; if(m.Success && Int32.TryParse(m.Groups[1].Value,out id) && id>=0 && id<max && new FileInfo(p).Length>0) seen.Add(id); }
        return seen.Count;
    }
    static string State(string raw) {
        raw=raw.ToLowerInvariant();
        if(raw.Contains("paused")) return "paused";
        if(raw.Contains("fail") || raw.Contains("error")) return "failed";
        if(raw=="complete" || raw=="completed") return "completed";
        if(raw=="running" || raw.Contains("dispatch")) return "running";
        return "queued";
    }
    public static Dictionary<string,object> Read(Dictionary<string,object> job) {
        string root=Str(job,"source_path",""), kind=Str(job,"adapter","");
        int total=kind=="institution100k"?100000:kind=="split_x"?1:1000;
        string statusPath=Path.Combine(root,"DRIVER_STATUS.json");
        string detail="等待启动", status="queued";
        int count=0; double? elapsed=null; int? pid=null; DateTime stamp=DateTime.MinValue;
        Dictionary<string,object> d=null;
        if(kind.StartsWith("settlement_")) statusPath=Path.Combine(root,"shared_draws","CONTROLLER_STATUS.json");
        if(kind=="split_x") {
            // Prefer a future canonical emitter; the probe currently has design files only.
            statusPath=Path.Combine(root,"progress.json");
            if(File.Exists(statusPath)) return Load(statusPath);
        }
        if(File.Exists(statusPath)) { d=Load(statusPath); stamp=File.GetLastWriteTimeUtc(statusPath); status=State(Str(d,"state",Str(d,"status","queued"))); }
        if(d!=null) {
            double? p=Num(d,"pid")??Num(d,"controller_pid"); if(p.HasValue && p.Value>0) pid=(int)p.Value;
            elapsed=Num(d,"elapsed_seconds")??Num(d,"runtime_seconds");
            double? start=Num(d,"started_unix"), end=Num(d,"ended_unix");
            if(!elapsed.HasValue && start.HasValue) elapsed=Math.Max(0,((end.HasValue?Unix(end.Value):stamp)-Unix(start.Value)).TotalSeconds);
            if(status=="running" && pid.HasValue && !Alive(pid.Value)) { status="stopped"; detail="进程已结束，等待状态确认"; }
        }
        if(kind=="institution100k") {
            if(d!=null) { count=(int)(Num(d,"completed_floor")??0); total=(int)(Num(d,"total")??100000); }
            detail=status=="paused"?"已按 checkpoint 暂停":"已保存分片";
        }
        else if(kind=="institution1000") {
            count=FileCount(Path.Combine(root,"records"),"record_*.npz",@"^record_(\d{6})\.npz$",total);
            if(d!=null && Num(d,"completed_count_total").HasValue) count=(int)Num(d,"completed_count_total").Value;
            if(status=="completed" && count<total) { status="queued"; detail="当前小批完成，等待后续批次"; }
            else detail=d==null?"准备中，尚未启动":"已落盘记录；时间为当前批次";
        }
        else if(kind.StartsWith("settlement_")) {
            string dir=Path.Combine(root,kind,"replicates");
            HashSet<int> completedIds=new HashSet<int>();
            if(Directory.Exists(dir)) foreach(string f in Directory.GetFiles(dir,"replicate_*.json")) {
                Dictionary<string,object> r=Load(f); double? id=Num(r,"id");
                object complete; if(id.HasValue && id.Value==Math.Floor(id.Value) && id.Value>=0 && id.Value<total && r.TryGetValue("complete",out complete) && complete is bool && (bool)complete) completedIds.Add((int)id.Value);
            }
            count=completedIds.Count;
            if(status=="completed" && count<total) { status="queued"; detail="当前配对小批完成，等待后续批次"; }
            else detail=d==null?"准备中，尚未启动":"按单个 scenario 落盘；时间为配对批次";
        }
        count=Math.Min(total,Math.Max(0,count));
        double? eta=null;
        string key=Str(job,"id",root+kind); Observation o;
        DateTime now=DateTime.UtcNow;
        if(!Observations.TryGetValue(key,out o) || o.Status!=status || count<o.Count) { o=new Observation{Count=count,Since=now,Status=status}; Observations[key]=o; }
        if(status=="running" && count-o.Count>=2 && (now-o.Since).TotalSeconds>=30) eta=(total-count)*(now-o.Since).TotalSeconds/(count-o.Count);
        if(status=="completed") eta=0;
        if(stamp==DateTime.MinValue) {
            string design=Path.Combine(root,kind=="split_x"?"RUN_SPEC.md":"FROZEN_MANIFEST.json");
            if(File.Exists(design)) stamp=File.GetLastWriteTimeUtc(design);
            else if(Directory.Exists(root)) stamp=Directory.GetLastWriteTimeUtc(root);
            else stamp=new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc);
        }
        Dictionary<string,object> result=new Dictionary<string,object> {
            {"status",status},{"completed",count},{"total",total},{"elapsed_seconds",elapsed},
            {"updated_at",stamp.ToString("o")},{"eta_seconds",eta},{"detail",detail},
            {"eta_updated_at",now.ToString("o")},
            {"eta_policy","observed_completion_rate_only"},{"stale_after_seconds",7200},
            {"elapsed_scope",kind.StartsWith("settlement_")?"paired_batch":"current_batch"}
        };
        if(pid.HasValue) result["pid"]=pid.Value;
        return result;
    }
}
