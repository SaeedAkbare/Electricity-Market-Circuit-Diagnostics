"""Build the README's static process diagram; no browser renderer required."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT=Path(__file__).resolve().parent/'docs'

def build():
    OUT.mkdir(exist_ok=True)
    fig,ax=plt.subplots(figsize=(10,13))
    fig.patch.set_facecolor('#f5f8fa')
    ax.set(xlim=(0,10),ylim=(0,13));ax.axis('off')
    def box(x,y,title,detail,w=8.5,color='#ffffff'):
        ax.add_patch(FancyBboxPatch((x-w/2,y-.48),w,.96,
            boxstyle='round,pad=0.05,rounding_size=0.12',facecolor=color,edgecolor='#8ba6b7',lw=1.2))
        ax.text(x,y+.13,title,ha='center',va='center',fontsize=12,fontweight='bold',color='#17364a')
        ax.text(x,y-.19,detail,ha='center',va='center',fontsize=10,color='#294b60',linespacing=1.4)
    def arrow(a,b):
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=16,color='#087f8c',lw=1.7))
    ax.text(5,12.65,'From transactions to a tested price-response model',ha='center',fontsize=16,fontweight='bold',color='#17364a')
    box(5,11.65,'1  Public OMIE archives','Fixed quarter-hour delivery contracts; preserve source provenance')
    box(5,10.15,'2  Parse and select observations','Timestamped pre-delivery trades with a disclosed Spanish side')
    box(2.65,8.65,'3a  Price observations','Median by execution second\nthen five-minute bin median',w=4.2)
    box(7.35,8.65,'3b  Activity observations','Distinct execution seconds\nover the preceding 30 minutes',w=4.2)
    box(5,7.15,'4  Build past-only features and market-state groups','Price deviation and velocity; activity and time to delivery')
    box(5,5.65,'5  Fit competing response models','Six preceding days; target endpoints must precede calibration',color='#e4f2f1')
    box(5,4.15,'6  Calibrate uncertainty on the following day','Residual quantiles from all eligible calibration origins')
    box(5,2.65,'7  Evaluate on the next day','Selected material moves; primary forecast horizon: 30 minutes',color='#e4f2f1')
    box(5,1.15,'8  Compare predictions with observed outcomes','Price error, reversal classification, coverage and model limitations')
    for upper,lower in [(11.65,10.15),(7.15,5.65),(5.65,4.15),(4.15,2.65),(2.65,1.15)]:
        arrow((5,upper-.54),(5,lower+.54))
    for x in [2.65,7.35]:
        arrow((5,9.61),(x,9.19));arrow((x,8.11),(5,7.69))
    ax.text(5,.25,'Repeat the fit–calibrate–evaluate sequence one day forward. Exploratory, not causal.',
            ha='center',fontsize=10,color='#294b60')
    fig.tight_layout(pad=1)
    for ext in ['png','svg']:
        fig.savefig(OUT/f'process-overview.{ext}',dpi=160,facecolor=fig.get_facecolor())
    plt.close(fig)

if __name__=='__main__':build()
