"""Exploratory conditional response backtest on previously inspected archives."""
import json
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import response_validation as rv

OUT=rv.ROOT/'results/conditional_response_2026_12_08'
PROTOCOL={
 'status':'Exploratory reuse of previously inspected data; not a new confirmatory test',
 'target':'Observed fixed-contract price 30 minutes after origin',
 'events':'Existing past-only material-move rule; inherited requirement of observed 15/30/60-minute targets',
 'features':'Past 30-minute count of distinct execution seconds; hours to delivery; existing price/reference/velocity',
 'activity_definition':'Transaction activity proxy, not bid-ask liquidity or market depth',
 'regimes':'Time to delivery <=3 hours versus >3; activity <= training median versus > median',
 'fit':'Six days before calibration day; every 60-minute target strictly before calibration begins',
 'calibration':'Previous day; every 60-minute target strictly before test-day midnight',
 'test':'Next execution-clock day, material events only',
 'interval':'80% asymmetric empirical residual interval from calibration origins; no nominal coverage guarantee',
 'minimum_regime_fit':200,
 'minimum_calibration_origins':30,
 'primary':'Equal-day 30-minute MAE; conditional second-order versus conditional unrestricted response',
 'uncertainty':'Paired moving-block day bootstrap, block length 3, 2000 replicates, seed 20261208',
 'clock':'Source-naive, no cross-source clock join; DST convention unresolved',
 'claim_limit':'No structural poles, causal impact, executable trading profits or physical market stability inferred'}


def activity_panel(raw):
    raw=raw.loc[raw.execution_time.notna() & raw.duration_minutes.eq(15) &
                (raw.buyer_zone.eq(rv.ES)|raw.seller_zone.eq(rv.ES))]
    parts=[]
    for contract,g in raw.groupby('contract'):
        delivery=g.delivery_start.iloc[0]
        seconds=g.loc[g.execution_time<delivery,'execution_time'].drop_duplicates().sort_values()
        if seconds.empty:continue
        counts=pd.Series(1.,index=pd.DatetimeIndex(seconds)).resample('5min',closed='left',label='right').sum()
        f=counts.rolling(6,min_periods=6).sum().rename('activity').to_frame()
        f['origin']=f.index;f['contract']=contract
        parts.append(f.reset_index(drop=True))
    return pd.concat(parts,ignore_index=True)


def regimes(f,threshold):
    return np.where(f.hours_to_delivery<=3,'near','far')+'_'+np.where(f.activity<=threshold,'low','high')


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'protocol.json').write_text(json.dumps(PROTOCOL,indent=2))
    parts=[]
    for month in ['202608','202609']:
        f=rv.panel(month).merge(activity_panel(rv.raw_prices(month)),on=['contract','origin'],how='left',validate='one_to_one')
        assert f.activity.notna().all()
        parts.append(f)
    data=pd.concat(parts,ignore_index=True)
    data['hours_to_delivery']=(data.delivery_start-data.origin).dt.total_seconds()/3600
    predictions=[];fits=[]
    for day in pd.date_range('2026-08-08','2026-09-03'):
        cal_start=day-pd.Timedelta(days=1)
        train=data[(data.origin>=day-pd.Timedelta(days=7))&(data.origin+pd.Timedelta(hours=1)<cal_start)].copy()
        cal=data[(data.origin>=cal_start)&(data.origin+pd.Timedelta(hours=1)<day)].copy()
        test=data[(data.origin>=day)&(data.origin<day+pd.Timedelta(days=1))&data.material_event].copy()
        if len(train)<200 or len(cal)<30 or test.empty:continue
        threshold=float(train.activity.median())
        for f in (train,cal,test):f['regime']=regimes(f,threshold)
        global_fit=rv.fit(train)
        cp=rv.predict(cal,global_fit);tp=rv.predict(test,global_fit)
        models={'persistence':(cp['persistence'][:,1],tp['persistence'][:,1]),
                'global_second_order':(cp['second_order'][:,1],tp['second_order'][:,1]),
                'global_unrestricted':(cp['unrestricted_response'][:,1],tp['unrestricted_response'][:,1])}
        for name in ['first_order','second_order','unrestricted_response']:
            models['conditional_'+name]=(cp[name][:,1].copy(),tp[name][:,1].copy())
        fit_record={'day':str(day.date()),'activity_threshold':threshold,'training_n':len(train),'calibration_n':len(cal),'test_n':len(test),'regimes':{}}
        for regime,sub in train.groupby('regime'):
            fallback=len(sub)<200
            fit=global_fit if fallback else rv.fit(sub)
            fit_record['regimes'][regime]={'fallback_global':fallback,**fit}
            cm=cal.regime.eq(regime).to_numpy();tm=test.regime.eq(regime).to_numpy()
            for frame,mask,index in [(cal,cm,0),(test,tm,1)]:
                if not mask.any():continue
                values=rv.predict(frame.loc[mask],fit)
                for name in ['first_order','second_order','unrestricted_response']:
                    models['conditional_'+name][index][mask]=values[name][:,1]
        fits.append(fit_record)
        for name,(c,t) in models.items():
            residual=cal.y1.to_numpy()-c
            lower,upper=np.quantile(residual,[.1,.9])
            out=test[['origin','contract','delivery_start','regime','price','move','y1','activity','hours_to_delivery']].copy()
            out['day']=str(day.date());out['model']=name;out['prediction']=t
            out['lower']=t+lower;out['upper']=t+upper
            predictions.append(out)
        print(str(day.date()),len(test),'events',flush=True)
    result=pd.concat(predictions,ignore_index=True)
    result['absolute_error']=(result.prediction-result.y1).abs()
    result['covered']=result.y1.between(result.lower,result.upper)
    result['interval_width']=result.upper-result.lower
    result['predicted_reversal']=-(result.prediction-result.price)/result.move>=.25
    result['actual_reversal']=-(result.y1-result.price)/result.move>=.25
    result.to_parquet(OUT/'predictions.parquet',index=False)
    daily=result.groupby(['day','model']).absolute_error.mean().unstack()
    metrics=[]
    for name,g in result.groupby('model'):
        positives=g.actual_reversal;negatives=~positives
        balanced=.5*(g.loc[positives,'predicted_reversal'].mean()+(~g.loc[negatives,'predicted_reversal']).mean()) if positives.any() and negatives.any() else None
        metrics.append({'model':name,'events':len(g),'MAE':float(g.absolute_error.mean()),
                        'equal_day_MAE':float(daily[name].mean()),'coverage_80':float(g.covered.mean()),
                        'mean_interval_width':float(g.interval_width.mean()),'balanced_accuracy':balanced})
    rng=np.random.default_rng(20261208);comparisons=[]
    for other in daily.columns:
        if other=='conditional_second_order':continue
        diff=(daily.conditional_second_order-daily[other]).to_numpy();n=len(diff)
        samples=[]
        for _ in range(2000):
            starts=rng.integers(0,n-3+1,size=int(np.ceil(n/3)))
            selected=np.concatenate([diff[s:s+3] for s in starts])[:n]
            samples.append(selected.mean())
        comparisons.append({'comparator':other,'equal_day_MAE_difference':float(diff.mean()),
                            'exploratory_95_block_interval':np.quantile(samples,[.025,.975]).tolist()})
    summary={'status':PROTOCOL['status'],'days':len(daily),'events':int(result.groupby('model').size().iloc[0]),
             'metrics':metrics,'comparisons':comparisons,
             'fallback_regime_fits':sum(v['fallback_global'] for f in fits for v in f['regimes'].values()),
             'second_order_near_bound_regime_fits':sum(v['second_order_near_bound'] for f in fits for v in f['regimes'].values()),
             'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2))
    (OUT/'fits.json').write_text(json.dumps(fits,indent=2))
    result.groupby(['regime','model']).agg(events=('y1','size'),MAE=('absolute_error','mean'),coverage=('covered','mean')).reset_index().to_json(OUT/'regime_metrics.json',orient='records',indent=2)
    print(json.dumps(summary,indent=2))

if __name__=='__main__':run()
