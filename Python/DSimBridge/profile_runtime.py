"""Short UE/Python process profiler; records process threads and machine logical CPUs."""
import argparse,csv,json,subprocess,sys,time
from pathlib import Path
import psutil
from final_experiment_control import ROOT
from cpu_accounting import normalized_cpu_percent


def main():
    p=argparse.ArgumentParser();p.add_argument('--run-id',type=int,required=True);p.add_argument('--arenas',type=int,choices=(1,2,4),required=True);p.add_argument('--total',type=int,default=4);p.add_argument('--max-fps',type=int,choices=(0,30),required=True);a=p.parse_args()
    out=ROOT/'Saved/ReliabilityValidation'/f'profile_{a.run_id}';out.mkdir(parents=True,exist_ok=False)
    cmd=[sys.executable,str(Path(__file__).with_name('parallel_runtime_probe.py')),'execute','--arenas',str(a.arenas),'--total',str(a.total),'--run-id',str(a.run_id),'--policy','TowardGoal','--time-scale','1','--max-fps',str(a.max_fps),'--insights-trace']
    (out/'command.json').write_text(json.dumps(cmd,indent=2))
    with (out/'runner.log').open('x') as log:
        start=time.monotonic(); child=subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        last={}; fields=['ElapsedWallSeconds','Process','Pid','ThreadId','ThreadCpuPercentOneCore','ProcessCpuPercentLogicalCores','ProcessRamMB','MachineCpuPercent','LogicalCpuPercentJson']
        with (out/'cpu_threads.csv').open('x',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
            while child.poll() is None:
                now=time.monotonic();dt=now-start;machine=psutil.cpu_percent(interval=None);cores=psutil.cpu_percent(interval=None,percpu=True)
                for proc in psutil.process_iter(['pid','name','cmdline']):
                    try:
                        if not ((proc.info['name'] or '').lower().startswith('unrealeditor') and str(a.run_id) in ' '.join(proc.info['cmdline'] or [])) and proc.pid!=child.pid:continue
                        threads=proc.threads();times=proc.cpu_times();cpu=times.user+times.system;ram=proc.memory_info().rss/1048576
                        key=(proc.pid,0);prev=last.get(key);pc=normalized_cpu_percent(prev[0],cpu,now-prev[1],psutil.cpu_count() or 1) if prev else None;last[key]=(cpu,now)
                        writer.writerow(dict(ElapsedWallSeconds=dt,Process=proc.info['name'],Pid=proc.pid,ThreadId=0,ThreadCpuPercentOneCore='',ProcessCpuPercentLogicalCores=pc,ProcessRamMB=ram,MachineCpuPercent=machine,LogicalCpuPercentJson=json.dumps(cores)))
                        for t in threads:
                            key=(proc.pid,t.id);value=t.user_time+t.system_time;prev=last.get(key);tc=(value-prev[0])/(now-prev[1])*100 if prev and now>prev[1] else 0;last[key]=(value,now)
                            writer.writerow(dict(ElapsedWallSeconds=dt,Process=proc.info['name'],Pid=proc.pid,ThreadId=t.id,ThreadCpuPercentOneCore=tc,ProcessCpuPercentLogicalCores='',ProcessRamMB='',MachineCpuPercent='',LogicalCpuPercentJson=''))
                    except (psutil.NoSuchProcess,psutil.AccessDenied,psutil.ZombieProcess):pass
                f.flush();time.sleep(.5)
        (out/'result.json').write_text(json.dumps(dict(exit_code=child.returncode,wall_seconds=time.monotonic()-start,run_id=a.run_id,arenas=a.arenas,max_fps=a.max_fps),indent=2))
        if child.returncode:raise SystemExit(child.returncode)
if __name__=='__main__':main()
