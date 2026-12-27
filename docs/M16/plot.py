"""Final M16 figures. Run from the repository root."""
import os
from pathlib import Path

import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import FuncFormatter, MaxNLocator

from validate import load, HERE

runs, pairs, queues, resources = load()
output = HERE.parent/'chapter4/figures'
font = Path(os.getenv('TNR_FONT', Path.home()/'.local/share/fonts/times.ttf'))
if font.exists():
    font_manager.fontManager.addfont(font)
font_manager.findfont('Times New Roman', fallback_to_default=False)
mpl.rcParams.update({'font.family':'Times New Roman','font.size':11,'axes.spines.top':False,
                     'axes.spines.right':False,'axes.edgecolor':'#9099A5','axes.linewidth':.6,
                     'svg.fonttype':'none','svg.hashsalt':'DATN-M16','legend.frameon':False,
                     'savefig.facecolor':'white','axes.axisbelow':True})
colors = ['#356BA5','#32917B']
models = ['M1','M2']
sweep = sorted(runs[6:],key=lambda r:(float(r['offered_per_s']),r['model']))
assert [x['model'] for x in sweep]==models*3
number = lambda x,pos=None: f'{x:g}'.replace('.',',')


def finish(fig,name):
    fig.legend(*fig.axes[0].get_legend_handles_labels(),loc='upper center',ncol=2)
    for ax in fig.axes:
        ax.grid(axis='y',color='#E2E6EA',linewidth=.6)
        ax.yaxis.set_major_formatter(FuncFormatter(number))
    for ext in ['png','svg']:
        fig.savefig(output/(name+'.'+ext),dpi=300,metadata={'Date':None})
    svg=output/(name+'.svg')
    svg.write_text(''.join(line.rstrip()+'\n' for line in svg.read_text().splitlines()))
    plt.close(fig)


def bars(ax,rows,title,places,top):
    for j,model in enumerate(models):
        values=[row[j] for row in rows]
        b=ax.bar([i+(j-.5)*.38 for i in range(len(rows))],values,.34,color=colors[j],label=model)
        assert [x.get_height() for x in b]==values
        ax.bar_label(b,labels=[f'{v:.{places}f}'.replace('.',',') for v in values],padding=3,fontsize=9)
    ax.set_title(title,fontsize=11)
    ax.set_ylim(0,top)
    ax.set_xticks(range(len(rows)),[8,9,10])
    ax.set_xlabel('Tải phát (tin/s)')


fig,axes=plt.subplots(1,2,figsize=(8,3.8))
fig.subplots_adjust(top=.78,bottom=.2,left=.085,right=.98,wspace=.29)
a,b=axes
for j,model in enumerate(models):
    values=[pair[j]/1000 for pair in pairs]
    line,=a.plot(range(5),values,ls='none',marker=['o','s'][j],color=colors[j],label=model)
    assert list(line.get_ydata())==values
for i,(x,y) in enumerate(pairs):
    a.plot([i,i],[x/1000,y/1000],color='#9099A5',lw=1,zorder=0)
a.axvline(1.5,ls=':',color='#9099A5')
a.set(xticks=range(5),xticklabels=list('ABCDE'),xlabel='Cặp đo',ylabel='Độ trễ p95 (s)',ylim=(0,15),xlim=(-.45,4.45))
a.set_title('Phát 60 s ở 10 tin/s',fontsize=11)
bars(b,[[float(x['end_to_end_p95_ms'])/1000 for x in sweep[i:i+2]] for i in range(0,6,2)],'Phát 900 s ở từng mức tải',3,350)
b.set_yscale('log')
b.set_ylim(.1,350)
b.set_yticks([.1,1,10,100])
b.set_ylabel('Độ trễ p95 (s, thang log)')
finish(fig,'latency_pairs_rates')

fig,axes=plt.subplots(1,3,figsize=(8,3.5))
fig.subplots_adjust(top=.78,bottom=.21,left=.09,right=.98,wspace=.29)
for i,ax in enumerate(axes):
    for j,model in enumerate(models):
        name=sweep[2*i+j]['run']
        samples=[x for x in queues if x['run']==name]
        t=[int(x['second']) for x in samples]
        y=[int(x['logical_pending']) for x in samples]
        line,=ax.plot(t,y,label=model,color=colors[j],ls=['-','--'][j],marker=['o','s'][j],ms=3,markevery=5)
        assert list(line.get_xdata())==t and list(line.get_ydata())==y
    ax.set(xlim=(0,900),xticks=[0,300,600,900],xlabel='Thời gian (s)',ylim=(0,[5,105,1050][i]))
    ax.yaxis.set_major_locator(MaxNLocator(5,integer=True))
    ax.set_title(str(i+8)+' tin/s',fontsize=11)
axes[0].set_ylabel('Tin chờ trong Outbox')
finish(fig,'outbox_long')

fig,axes=plt.subplots(2,2,figsize=(8,6.1))
fig.subplots_adjust(left=.08,right=.98,top=.87,bottom=.11,wspace=.21,hspace=.62)
procs=[]
for r in sweep:
    proc,=[p for p in resources if p['run']==r['run'] and p['host']=='pi' and p['role']=='python' and p['window']=='offer']
    procs.append(proc)
for ax,data,title,places in zip(axes.flat,[
        [float(r['delivered_s']) for r in sweep],
        [int(r['ipv4_total_bytes'])/int(r['all_including_warm']) for r in sweep],
        [float(p['percent_one_core']) for p in procs],
        [int(p['rss_peak_kib'])/1024 for p in procs]],
        ['Ghi trong cửa sổ (tin/s)','IPv4 toàn phiên (byte/tin lưu)','CPU Python trên Pi (% một lõi)','RSS đỉnh Python trên Pi (MiB)'],[3,1,2,2]):
    bars(ax,[data[i:i+2] for i in range(0,6,2)],title,places,max(data)*1.27)
finish(fig,'work_cost_resources')
