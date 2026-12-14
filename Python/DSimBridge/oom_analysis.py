"""Read raw experiment measurements and write separate OOM analysis artifacts."""
import csv,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'Saved/OomInvestigation'; OUT.mkdir(exist_ok=True)
def analyze(run):
    folder=ROOT/'Saved/Experiments'/f'Run_{run}'
    memory=folder/'memory_samples.csv'
    path=memory if memory.exists() else folder/'performance_samples.csv'
    rows=list(csv.DictReader(path.open(encoding='utf-8-sig')))
    key='WorkingSetMB' if memory.exists() else 'ProcessRamMB'
    epkey='CompletedEpisodes' if memory.exists() else 'TotalCompletedEpisodes'
    ends={}
    for r in rows:ends.setdefault(int(r[epkey]),r) # first sample after completed count changes
    values=[float(r[key]) for r in ends.values()]
    result={'run':run,'samples':len(rows),'first_mb':float(rows[0][key]),'last_mb':float(rows[-1][key]),
      'peak_mb':max(float(r[key]) for r in rows),'episode_boundary_decreases':sum(b<a for a,b in zip(values,values[1:])),
      'largest_sample_rise_mb':max(float(b[key])-float(a[key]) for a,b in zip(rows,rows[1:])),
      'largest_sample_drop_mb':min(float(b[key])-float(a[key]) for a,b in zip(rows,rows[1:])),
      'private_commit_history_available':memory.exists()}
    fig,ax=plt.subplots(figsize=(10,5))
    ax.plot([int(r[epkey]) for r in rows],[float(r[key])/1024 for r in rows],label='UE working set')
    if memory.exists():
        ax.plot([int(r[epkey]) for r in rows],[float(r['PrivateCommitMB'])/1024 for r in rows],label='UE private commit')
        result['private_first_mb']=float(rows[0]['PrivateCommitMB']);result['private_last_mb']=float(rows[-1]['PrivateCommitMB'])
        result['uobjects_first_last']=[int(rows[0]['UObjects']),int(rows[-1]['UObjects'])]
        result['actors_first_last']=[int(rows[0]['Actors']),int(rows[-1]['Actors'])]
        result['private_peak_mb']=max(float(r['PrivateCommitMB']) for r in rows)
        result['system_commit_headroom_min_mb']=min(float(r['SystemCommitLimitMB'])-float(r['SystemCommitUsedMB']) for r in rows)
        # Descriptive trend only: a short surviving run is not proof of no leak.
        last_completed=max(int(r[epkey]) for r in rows)
        tail=[r for r in rows if int(r[epkey]) >= max(0,last_completed-50)]
        xs=[float(r['ElapsedWallSeconds'])/60 for r in tail]
        ys=[float(r['PrivateCommitMB']) for r in tail]
        mean_x=sum(xs)/len(xs);mean_y=sum(ys)/len(ys)
        denominator=sum((x-mean_x)**2 for x in xs)
        result['last_up_to_50_episodes_private_mb_per_minute']=sum((x-mean_x)*(y-mean_y) for x,y in zip(xs,ys))/denominator if denominator else None
        result['last_completed_episode_count']=last_completed
        result['run_summary']=json.loads((folder/'run_summary.json').read_text()) if (folder/'run_summary.json').exists() else None
    ax.set(xlabel='Completed episodes',ylabel='GiB',title=f'Run {run}: measured memory')
    ax.legend();ax.grid(alpha=.3);fig.tight_layout();fig.savefig(OUT/f'Run_{run}_memory.png');plt.close(fig)
    (OUT/f'Run_{run}_analysis.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    joined=[]
    for path in folder.rglob('episode_summary.csv'):
        for ep in csv.DictReader(path.open(encoding='utf-8-sig')):
            table=Path(ep['OutputTrainingFile'])
            q=json.loads(table.read_text()) if table.is_file() else {}
            sample=ends.get(int(ep['EpisodeId']),{})
            joined.append({'EpisodeId':ep['EpisodeId'],'FinishReason':ep['FinishReason'],
                'EpisodeWallSeconds':ep['EpisodeWallSeconds'],'FirstPostFinishSampleWallSeconds':sample.get('ElapsedWallSeconds',''),
                'WorkingSetMB':sample.get(key,''),'PrivateCommitMB':sample.get('PrivateCommitMB',''),
                'QStateRecords':len(q.get('allStates',q.get('qTable',[]))),
                'UObjects':sample.get('UObjects',''),'Actors':sample.get('Actors','')})
    if joined:
        with (OUT/f'Run_{run}_episode_memory.csv').open('w',newline='',encoding='utf-8') as file:
            writer=csv.DictWriter(file,fieldnames=list(joined[0]));writer.writeheader();writer.writerows(joined)
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    import sys
    for run in map(int,sys.argv[1:]):analyze(run)
