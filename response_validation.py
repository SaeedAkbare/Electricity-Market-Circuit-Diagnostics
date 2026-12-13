"""One fixed-contract empirical response test; no signed trading or causal claims."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import io
import json
import zipfile
import re

import numpy as np
import pandas as pd
import requests
from scipy.linalg import expm
from scipy.optimize import least_squares
from sklearn.metrics import roc_auc_score, balanced_accuracy_score

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data/response_validation'
OUT=ROOT/'results/response_validation'
H=np.array([.25,.5,1.])
MODELS=['persistence','rolling_reference','first_order','second_order','unrestricted_response']
ES='10YES-REE------0'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def acquire(month):
    dest=DATA/month; dest.mkdir(parents=True,exist_ok=True)
    path=dest/f'trades_{month}.zip'
    if not path.exists():
        url=f'https://www.omie.es/es/file-download?filename=trades_{month}.zip&parents=trades'
        response=requests.get(url,timeout=(15,60))
        response.raise_for_status()
        if not zipfile.is_zipfile(io.BytesIO(response.content)): raise ValueError('Not a ZIP archive')
        path.write_bytes(response.content)
        path.with_suffix('.meta.json').write_text(json.dumps({'url':url,'bytes':len(response.content),
            'sha256':sha(path),'retrieved_utc':datetime.now(timezone.utc).isoformat()},indent=2))
    meta=json.loads(path.with_suffix('.meta.json').read_text())
    if sha(path)!=meta['sha256']: raise ValueError('Raw checksum mismatch')
    return path


def raw_prices(month):
    columns=['contract','delivery_start','duration_minutes','execution_time','buyer_zone','seller_zone','price_eur_mwh']
    if month=='202608':
        meta=json.loads((ROOT/'data/omie/trades_202608.meta.json').read_text())
        if sha(ROOT/'data/omie/trades_202608.zip')!=meta['sha256']: raise ValueError('August checksum mismatch')
        return pd.read_parquet(ROOT/'data/omie/trades_202608.parquet',columns=columns)
    dest=DATA/month; cached=dest/'prices.parquet'
    path=acquire(month)
    if cached.exists(): return pd.read_parquet(cached)
    from omie_event_data import parse_member
    frames=[]; audit=[]
    with zipfile.ZipFile(path) as archive:
        names=sorted(x.filename for x in archive.infolist() if not x.is_dir())
        if len(set(names))!=len(names): raise ValueError('Duplicate archive members')
        for i,name in enumerate(names):
            if not re.fullmatch('trades_'+month+r'\d{2}\.\d+',name): raise ValueError('Unexpected member '+name)
            frame,facts=parse_member(archive.read(name),name)
            if not frame.session_date.eq(pd.Timestamp(name[7:15])).all(): raise ValueError('Session date mismatch')
            facts['session_date']=str(frame.session_date.iloc[0].date())
            facts['date_only_records']=int(frame.execution_time.isna().sum())
            frames.append(frame[columns]); audit.append(facts)
            if i%5==0: print('Parsed',name,facts['records'],'records',flush=True)
    frame=pd.concat(frames,ignore_index=True); frame.to_parquet(cached,index=False)
    (dest/'source_audit.json').write_text(json.dumps({'raw_sha256':sha(path),'members':audit,
        'records':len(frame),'contracts':int(frame.contract.nunique()),
        'clock':'Published source clock; deliberately naive; DST convention unverified',
        'duplicates':'Retained in raw records; equal-second medians for analysis'},indent=2))
    return frame


def make_panel(frame,month):
    """Strictly past-only features; actual nonempty future bins as targets."""
    frame=frame.loc[frame.execution_time.notna()&frame.duration_minutes.eq(15)&
                    (frame.buyer_zone.eq(ES)|frame.seller_zone.eq(ES))].copy()
    frame=frame.loc[frame.delivery_start.dt.strftime('%Y%m').eq(month)]
    frames=[]; audits=[]
    for contract,group in frame.groupby('contract',sort=True):
        delivery=group.delivery_start.iloc[0]
        group=group[group.execution_time<delivery]
        seconds=group.groupby('execution_time').price_eur_mwh.median().sort_index()
        if len(seconds)<25: continue
        # Bin label t contains only timestamps strictly earlier than t.
        measured=seconds.resample('5min',closed='left',label='right').median()
        measured=measured.loc[measured.index<delivery]
        if len(measured)<25: continue
        past=measured.ffill(limit=2)
        X=pd.DataFrame({'price':past,'reference':past.rolling(12,min_periods=12).median(),
            'velocity':(past-past.shift(2))/(1/6),'move':past-past.shift(3),
            'noise':past.diff().rolling(11,min_periods=11).std()},index=past.index)
        for k,bins in enumerate((3,6,12)): X[f'y{k}']=measured.shift(-bins)
        X['past_complete']=past.rolling(12,min_periods=12).count().eq(12)
        feature_ok=X[['price','reference','velocity','move','noise']].notna().all(axis=1)&X.past_complete
        candidate=feature_ok & X.move.abs().ge(5) & X.move.abs().ge(2*X.noise)
        selected=np.zeros(len(X),bool); last=None
        for i,t in enumerate(X.index):
            if candidate.iloc[i] and (last is None or t-last>=pd.Timedelta(hours=1)):
                selected[i]=True; last=t
        X['material_event']=selected
        outcome_ok=X[['y0','y1','y2']].notna().all(axis=1)
        audits.append({'contract':contract,'raw_records':len(group),'unique_seconds':len(seconds),
            'observed_bins':int(measured.notna().sum()),'feature_origins':int(feature_ok.sum()),
            'selected_events_before_target_gate':int(selected.sum()),
            'events_with_all_targets':int((selected&outcome_ok).sum())})
        X=X.loc[feature_ok&outcome_ok].drop(columns='past_complete')
        X['origin']=X.index; X['contract']=contract; X['delivery_start']=delivery
        X['delivery_date']=str(delivery.date());frames.append(X.reset_index(drop=True))
    if not frames: raise ValueError('No eligible contract origins')
    result=pd.concat(frames,ignore_index=True)
    DATA.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(audits).to_csv(DATA/f'eligibility_{month}.csv',index=False)
    result.to_parquet(DATA/f'panel_{month}.parquet',index=False)
    print(month, 'eligible origins',len(result),'material events',int(result.material_event.sum()),flush=True)
    return result


def panel(month):
    path=DATA/f'panel_{month}.parquet'
    if path.exists(): return pd.read_parquet(path)
    return make_panel(raw_prices(month),month)


def oscillator_coefficients(zeta,omega):
    A=np.array([[0.,1.],[-omega**2,-2*zeta*omega]])
    return np.array([expm(A*h)[0] for h in H])


def fit(frame):
    x=(frame.price-frame.reference).to_numpy(); v=frame.velocity.to_numpy()
    targets=frame[['y0','y1','y2']].to_numpy()-frame.reference.to_numpy()[:,None]
    scale=max(float(np.std(targets)),1.)
    def residual(z):
        coefficients=oscillator_coefficients(*np.exp(z))
        return ((x[:,None]*coefficients[:,0]+v[:,None]*coefficients[:,1]-targets)/scale).ravel()
    bounds=(np.log([.02,.05]),np.log([20.,60.]))
    fits=[least_squares(residual,np.log(start),bounds=bounds,max_nfev=150)
          for start in ([.3,1.],[1.,3.],[4.,8.])]
    best=min(fits,key=lambda r:r.cost)
    one=least_squares(lambda z:((x[:,None]*np.exp(-np.exp(z[0])*H)-targets)/scale).ravel(),
        np.log([1.]),bounds=(np.log([.001]),np.log([60.])),max_nfev=100)
    design=np.column_stack([x,v])
    beta=np.linalg.lstsq(design,targets-x[:,None],rcond=None)[0]
    return {'zeta':float(np.exp(best.x[0])),'omega_per_h':float(np.exp(best.x[1])),
        'first_order_rate_per_h':float(np.exp(one.x[0])), 'unrestricted_coefficients':beta.tolist(),
        'second_order_success':bool(best.success),'second_order_near_bound':bool(np.min(np.r_[best.x-bounds[0],bounds[1]-best.x])<.01),
        'training_origins':len(frame),'training_dates':int(frame.delivery_date.nunique())}


def predict(frame,parameters):
    p=frame.price.to_numpy()[:,None];m=frame.reference.to_numpy()[:,None];x=p-m;v=frame.velocity.to_numpy()[:,None]
    coefficients=oscillator_coefficients(parameters['zeta'],parameters['omega_per_h'])
    return {'persistence':np.repeat(p,3,axis=1),'rolling_reference':np.repeat(m,3,axis=1),
        'first_order':m+x*np.exp(-parameters['first_order_rate_per_h']*H),
        'second_order':m+x*coefficients[:,0]+v*coefficients[:,1],
        'unrestricted_response':p+np.column_stack([x.ravel(),v.ravel()])@np.array(parameters['unrestricted_coefficients'])}


def metrics(frame,predictions,scope):
    y=frame[['y0','y1','y2']].to_numpy();rows=[]
    for model,values in predictions.items():
        for j,h in enumerate(H):
            error=values[:,j]-y[:,j]
            rows.append({'scope':scope,'model':model,'horizon_minutes':int(h*60),'n':len(frame),
                'MAE':float(np.mean(np.abs(error))),'RMSE':float(np.sqrt(np.mean(error**2)))})
    return pd.DataFrame(rows)


def development():
    OUT.mkdir(parents=True,exist_ok=True)
    data=panel('202608')
    cutoff=pd.Timestamp('2026-08-21')
    training=data[(data.delivery_date<'2026-08-21')&(data.origin+pd.Timedelta(hours=1)<cutoff)]
    validation=data[(data.delivery_date>='2026-08-21')&(data.origin>=cutoff)]
    parameters=fit(training)
    events=validation[validation.material_event]
    if len(events)<30: raise ValueError('Insufficient validation events; do not evaluate September')
    scores=metrics(events,predict(events,parameters),'August_validation_events')
    comparator=scores[(scores.horizon_minutes==30)&(scores.model!='second_order')].sort_values('MAE').iloc[0].model
    scores.to_csv(OUT/'development_metrics.csv',index=False)
    frozen={'parameters':parameters,'comparator':comparator,'horizons_hours':H.tolist(),
        'primary':'30-minute MAE after selected material moves',
        'frozen_utc':datetime.now(timezone.utc).isoformat(),
        'code_sha256':sha(Path(__file__)),'protocol_sha256':sha(ROOT/'RESPONSE_VALIDATION_PROTOCOL.md'),
        'validation_events':len(events),'validation_dates':int(events.delivery_date.nunique())}
    (OUT/'frozen_design.json').write_text(json.dumps(frozen,indent=2))
    print(json.dumps(frozen,indent=2),flush=True);print(scores.to_string(index=False),flush=True)


def evaluate():
    frozen=json.loads((OUT/'frozen_design.json').read_text())
    if frozen['code_sha256']!=sha(Path(__file__)) or frozen['protocol_sha256']!=sha(ROOT/'RESPONSE_VALIDATION_PROTOCOL.md'):
        raise ValueError('Code or protocol differs from frozen design')
    data=panel('202609')
    data=data[data.origin>=pd.Timestamp('2026-09-01')]
    events=data[data.material_event].copy()
    if len(events)<30 or events.delivery_date.nunique()<10: raise ValueError('Insufficient held-out support')
    parameters=frozen['parameters']; predictions=predict(events,parameters);y=events[['y0','y1','y2']].to_numpy()
    scores=metrics(events,predictions,'September_test_events')
    all_scores=metrics(data,predict(data,parameters),'September_all_eligible_origins')
    scores=pd.concat([scores,all_scores],ignore_index=True);scores.to_csv(OUT/'test_metrics.csv',index=False)
    labels=(-(y[:,1]-events.price.to_numpy())/events.move.to_numpy()>=.25).astype(int)
    classifications=[]
    for model,values in predictions.items():
        retrace=-(values[:,1]-events.price.to_numpy())/events.move.to_numpy()
        classifications.append({'model':model,'reversal_fraction':float(labels.mean()),'n_events':len(events),
            'ROC_AUC':float(roc_auc_score(labels,retrace)) if len(np.unique(labels))==2 else None,
            'balanced_accuracy':float(balanced_accuracy_score(labels,retrace>=.25))})
        for j,h in enumerate(H):events[f'{model}_{int(h*60)}m']=values[:,j]
    pd.DataFrame(classifications).to_csv(OUT/'reversal_metrics.csv',index=False)
    comparator=frozen['comparator']
    losses=pd.DataFrame({'day':events.delivery_date,
        'second_order':np.abs(predictions['second_order'][:,1]-y[:,1]),
        'comparator':np.abs(predictions[comparator][:,1]-y[:,1])})
    daily=losses.groupby('day').mean();daily['difference']=daily.second_order-daily.comparator
    rng=np.random.default_rng(20261202)
    samples=rng.choice(daily.difference.to_numpy(),size=(2000,len(daily)),replace=True).mean(axis=1)
    lower,upper=np.quantile(samples,[.025,.975])
    verdict='incremental benefit supported' if upper<0 else 'worse than comparator' if lower>0 else 'inconclusive incremental benefit'
    daily.to_csv(OUT/'daily_paired_losses.csv');events.to_parquet(OUT/'event_predictions.parquet',index=False)
    summary={'research_question':'Does a stable second-order response restriction add held-out recovery-diagnostic value?',
        'verdict':verdict,'scope':'Observed fixed-contract prices; no causal circuit or trading-profit identification',
        'test_events':len(events),'test_dates':int(events.delivery_date.nunique()),'test_contracts':int(events.contract.nunique()),
        'all_eligible_origins':len(data),'comparator':comparator,'parameters':parameters,
        'equal_day_MAE_second_order':float(daily.second_order.mean()),'equal_day_MAE_comparator':float(daily.comparator.mean()),
        'paired_day_difference':float(daily.difference.mean()),'paired_day_95_percent_interval':[float(lower),float(upper)],
        'bootstrap_seed':20261202,'bootstrap_replicates':2000,'frozen_design_sha256':sha(OUT/'frozen_design.json'),
        'code_sha256':sha(Path(__file__)),'protocol_sha256':sha(ROOT/'RESPONSE_VALIDATION_PROTOCOL.md'),
        'classification_metrics':classifications,
        'limitations':['A changing rolling reference is estimated from past observations, not an observed equilibrium',
          'Prices are transaction observations with microstructure effects and unknown order direction',
          'Only origins with actual observations at all future horizons are evaluated: liquidity selection',
          'Calendar time is the published source clock; no UTC joins; a short single-month replication',
          'Stable second-order restrictions are not evidence of physical R, L or C',
          'Forecasting a response does not identify a causal intervention effect']}
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2),flush=True)
    make_plots(events,scores,daily,comparator)


def make_plots(events,scores,daily,comparator):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(1,2,figsize=(12,5),layout='constrained')
    selected=scores[(scores.scope=='September_test_events')&(scores.horizon_minutes==30)].set_index('model').loc[MODELS]
    names=['Persistence','Rolling reference','First-order','Second-order','Unrestricted']
    axes[0].barh(names,selected.MAE,color=['#89949c','#89949c','#89949c','#176899','#89949c'])
    axes[0].invert_yaxis();axes[0].set(xlabel='30-minute MAE (EUR/MWh)',title='Does the circuit restriction add value?')
    for i,value in enumerate(selected.MAE):axes[0].text(value+.02,i,f'{value:.2f}',va='center')
    axes[1].plot(pd.to_datetime(daily.index),daily.difference,'o-',color='#176899')
    axes[1].axhline(0,color='black',lw=1);axes[1].tick_params(axis='x',rotation=35)
    axes[1].set(ylabel='Second-order MAE minus benchmark (EUR/MWh)',title=f'Daily comparison against {comparator}')
    for ax in axes:ax.grid(axis='x' if ax is axes[0] else 'y',alpha=.2)
    fig.suptitle(f'HELD-OUT SEPTEMBER 2026 · {len(events):,} material-move events\nActual OMIE transactions; observational response assessment',fontsize=13)
    for suffix in ['png','svg']:fig.savefig(OUT/f'empirical_verdict.{suffix}',dpi=170,bbox_inches='tight')
    plt.close(fig)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['development','test'])
    args=parser.parse_args()
    development() if args.stage=='development' else evaluate()
