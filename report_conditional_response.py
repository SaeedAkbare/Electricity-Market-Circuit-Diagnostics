"""Static scientific figure and report from stored predictions; no model refit."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results/conditional_response_2026_12_08'
s=json.loads((OUT/'summary.json').read_text())
fits=json.loads((OUT/'fits.json').read_text())
p=pd.read_parquet(OUT/'predictions.parquet')
labels={'persistence':'Persistence','global_second_order':'Global second order',
 'global_unrestricted':'Global unrestricted','conditional_first_order':'Conditional first order',
 'conditional_second_order':'Conditional second order','conditional_unrestricted_response':'Conditional unrestricted'}
order=list(labels)
m=pd.DataFrame(s['metrics']).set_index('model').loc[order]
# Independent numerical checks on persisted predictions.
for name,g in p.groupby('model'):
    assert len(g)==439 and not g.duplicated(['contract','origin']).any()
    assert (g.origin+pd.Timedelta(minutes=60)<g.delivery_start).all()
    assert np.isclose((g.prediction-g.y1).abs().mean(),m.loc[name,'MAE'])
    assert np.isclose(g.groupby('day').absolute_error.mean().mean(),m.loc[name,'equal_day_MAE'])
    assert np.isclose(g.y1.between(g.lower,g.upper).mean(),m.loc[name,'coverage_80'])
flat=[v for f in fits for v in f['regimes'].values()]
audit={'verified_prediction_records':len(p),'events_per_model':439,'model_count':6,
 'fit_count':len(flat),'overdamped_fit_count':sum(x['zeta']>1 for x in flat),
 'near_bound_fit_count':sum(x['second_order_near_bound'] for x in flat),
 'min_zeta':min(x['zeta'] for x in flat),'median_zeta':float(np.median([x['zeta'] for x in flat])),
 'verdict':'All fitted regime oscillators are overdamped; near-bound parameters limit mechanistic interpretation.'}
(OUT/'verification.json').write_text(json.dumps(audit,indent=2))
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,(ax,bx)=plt.subplots(1,2,figsize=(12,5.6),gridspec_kw={'width_ratios':[1.4,1]})
colors=['#b6c1ca']*6;colors[4]='#087f8c'
y=np.arange(6)
ax.barh(y,m.equal_day_MAE,color=colors);ax.set_yticks(y,list(labels.values()));ax.invert_yaxis()
ax.set_xlim(0,7.6);ax.set_xlabel('Equal-day mean absolute error (EUR/MWh) — lower is better')
ax.set_title('30-minute price prediction')
for i,v in enumerate(m.equal_day_MAE):ax.text(v+.06,i,f'{v:.3f}',va='center')
bx.barh(y,m.coverage_80*100,color=colors);bx.invert_yaxis();bx.set_yticks(y,[])
bx.axvline(80,color='#b23b3b',linestyle='--',label='Nominal 80%');bx.set_xlim(0,100)
bx.set_xlabel('Observed interval coverage (%)');bx.set_title('Uncertainty is understated');bx.legend(loc='lower right')
for i,v in enumerate(m.coverage_80*100):bx.text(v+1,i,f'{v:.1f}%',va='center')
fig.suptitle('Spanish intraday pilot: conditioning helps, second-order advantage unestablished',fontsize=13)
fig.text(.03,.02,'439 material-move events • 26 evaluation days • reused archive: exploratory • no trading-profit test',fontsize=10)
fig.tight_layout(rect=[0,.05,1,.92]);fig.savefig(OUT/'results.png',dpi=180);fig.savefig(OUT/'results.svg');plt.close(fig)
rows=''.join(f'<tr><td>{labels[n]}</td><td>{m.loc[n,"equal_day_MAE"]:.3f}</td><td>{m.loc[n,"MAE"]:.3f}</td><td>{100*m.loc[n,"coverage_80"]:.1f}%</td></tr>' for n in order)
report=f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>Conditional Spanish price-response pilot</title>
<style>body{{font:17px/1.6 system-ui;max-width:1100px;margin:35px auto;padding:24px;color:#203746}}img{{width:100%}}td,th{{text-align:left;padding:10px;border-bottom:1px solid #ccd9df}}table{{border-collapse:collapse;width:100%}}</style>
<h1>Conditional Spanish price-response pilot</h1><p>Evaluated 13 December 2026. Run artifacts retain their original 8 December directory name.</p>
<p><strong>Verdict:</strong> The conditional second-order response improves on persistence in this exploratory replay, but does not demonstrate an advantage over conditional first-order or unrestricted dynamics. All 104 regime oscillator fits are overdamped; 102 approach a fitted parameter bound. This provides no evidence of an oscillatory market mechanism.</p>
<img src="results.png" alt="Model error and interval coverage comparison">
<table><tr><th>Model</th><th>Equal-day MAE</th><th>Event-weighted MAE</th><th>80% interval coverage</th></tr>{rows}</table>
<h2>Design</h2><p>439 material-move events across 26 execution-clock days from August 8 to September 3, 2026. Six preceding days fit each model; the following calibration day supplies residual intervals; the next day evaluates predictions. Training targets precede calibration and calibration targets precede evaluation. Each day uses a training-only median activity split and a fixed three-hour time-to-delivery split. Activity counts distinct execution seconds over the preceding 30 minutes; it is not order-book liquidity. Models within each group use the same price deviation and velocity inputs.</p>
<p>First order assumes dx/dt = −kx around a past rolling reference. Second order assumes d²x/dt² + 2ζω dx/dt + ω²x = 0, with positive bounded parameters. The unrestricted comparator estimates horizon-specific linear responses to the same deviation and velocity. R, L and C are not separately identified. A rolling reference is an assumed forecasting anchor, not an observed economic equilibrium.</p>
<h2>What changed with conditioning?</h2><p>Equal-day MAE is 6.417 for conditional second order versus 6.524 globally and 6.790 for persistence, reductions of approximately 1.6% and 5.5%. Conditional first order scores 6.405 and conditional unrestricted scores 6.435. With event weighting instead, unrestricted is best at 6.816 versus second order at 6.890. The ranking depends on weighting; no model dominates.</p>
<p>The paired equal-day difference between conditional second order and conditional unrestricted is −0.018 EUR/MWh; the exploratory three-day-block bootstrap interval is [−0.162, +0.224]. Against first order it is +0.012, interval [−0.001, +0.026]. These comparisons do not support a clear second-order advantage.</p>
<h2>Analyst implications</h2><p>Do not use fitted oscillation parameters as market-stability warnings. Do not treat these 80% bands as calibrated: second-order coverage is 69.7%. Reversal balanced accuracy is 52.3% for conditional second order and 53.8% for conditional unrestricted, without a demonstrated robust classification advantage. The useful candidate is conditioning on observable market state, with simpler dynamics retained as the benchmark.</p>
<h2>Limits</h2><p>Previously inspected data and multiple exploratory comparisons prevent a confirmatory claim. The sample inherits availability of actual 15-, 30- and 60-minute outcomes, so it selects relatively observable contracts even though the primary target is 30 minutes. Calibration uses all eligible origins while evaluation selects material moves; this distribution difference may contribute to undercoverage but causation is not established. The test predicts a future five-minute transaction-price-bin median, not a quoted executable price. No fees, fills, causal shocks or profits are evaluated. Three-day blocks only partially address temporal dependence; 26 days are limited support.</p>
<p><a href="summary.json">Metrics and comparisons</a> · <a href="protocol.json">Protocol</a> · <a href="verification.json">Verification</a> · <a href="regime_metrics.json">Group metrics</a> · <a href="predictions.parquet">Predictions</a></p></html>'''
(OUT/'report.html').write_text(report,encoding='utf-8')
print(json.dumps(audit,indent=2))
