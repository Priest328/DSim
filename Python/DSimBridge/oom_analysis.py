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
    ends={int(r[epkey]):r for r in rows}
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
    ax.set(xlabel='Completed episodes',ylabel='GiB',title=f'Run {run}: measured memory')
    ax.legend();ax.grid(alpha=.3);fig.tight_layout();fig.savefig(OUT/f'Run_{run}_memory.png');plt.close(fig)
    (OUT/f'Run_{run}_analysis.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    import sys
    for run in map(int,sys.argv[1:]):analyze(run)
