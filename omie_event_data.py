"""Public OMIE event-time ingestion. Keeps timestamps naive until timezone is verified.

Scope is Spain/Portugal-connected trades, not DE/NL. No net position or
synchronous zonal spread is inferred from transaction prices.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import zipfile
import io
import re
import numpy as np
import pandas as pd
import requests
import pyarrow as pa
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'data/omie'
URL='https://www.omie.es/es/file-download?filename=trades_202608.zip&parents=trades'
SCHEMA='https://www.omie.es/sites/default/files/2025-09/formato_ficheros_inf_pub_137_1.pdf'
RESULTS=ROOT/'results/omie'
FIELDS=['session_date','contract','buyer_agent','buyer_unit','buyer_zone',
        'seller_agent','seller_unit','seller_zone','price_eur_mwh',
        'quantity_reported','execution_time']
EXPECTED_HEADER=['Fecha','Contrato','Agente compra','Unidad compra','Zona compra',
                 'Agente venta','Unidad venta','Zona venta','Precio','Cantidad','Momento casación']
EXAMPLE_CONTRACTS=['20260815 12:00-20260815 12:15','20260815 18:00-20260815 18:15']

def parse_member(raw, name):
    """Parse one published file strictly; never deduplicate transactions."""
    try:
        content=raw.decode('utf-8-sig')
        encoding='utf-8-sig'
    except UnicodeDecodeError:
        content=raw.decode('cp1252')
        encoding='cp1252'
    lines=content.splitlines()
    headers=[i for i,line in enumerate(lines) if line.startswith('Fecha;Contrato;')]
    if len(headers)!=1:
        raise ValueError(f'{name}: expected one table header')
    header_index=headers[0]
    if lines[header_index].rstrip(';').split(';')!=EXPECTED_HEADER:
        raise ValueError(f'{name}: unexpected schema: {lines[header_index]}')
    records=[]
    source_lines=[]
    blank_rows=0
    for line_index,line in enumerate(lines[header_index+1:],start=header_index+2):
        parts=line.split(';')
        if not any(part.strip() for part in parts):
            blank_rows+=1
            continue
        if len(parts)!=12 or parts[-1].strip():
            raise ValueError(f'{name}:{line_index}: invalid field count or trailing field')
        records.append([part.strip() for part in parts[:-1]])
        source_lines.append(line_index)
    df=pd.DataFrame(records,columns=FIELDS)
    duplicate_count=int(df.duplicated(FIELDS,keep='first').sum())
    for column in ['price_eur_mwh','quantity_reported']:
        if not df[column].str.fullmatch(r'-?\d+(?:,\d+)?').all():
            raise ValueError(f'{name}: invalid numeric {column}')
        df[column]=pd.to_numeric(df[column].str.replace(',','.',regex=False),errors='raise')
        if not np.isfinite(df[column]).all():
            raise ValueError(f'{name}: nonfinite numeric {column}')
    if not (df.quantity_reported>0).all():
        raise ValueError(f'{name}: quantity is not positive')
    df['session_date']=pd.to_datetime(df.session_date,format='%d/%m/%Y',errors='raise')
    df['execution_time_raw']=df.execution_time
    seconds=df.execution_time.str.fullmatch(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}')
    date_only=df.execution_time.str.fullmatch(r'\d{2}/\d{2}/\d{4}')
    if not (seconds|date_only).all():
        raise ValueError(f'{name}: unsupported execution timestamp format')
    df['execution_date']=pd.to_datetime(df.execution_time.str[:10],format='%d/%m/%Y',errors='raise')
    df['execution_time']=pd.to_datetime(df.execution_time.where(seconds),format='%d/%m/%Y %H:%M:%S',errors='raise')
    df['execution_time_precision']=np.where(seconds,'second','day')
    parts=df.contract.str.extract(r'^(\d{8} \d{2}:\d{2})-(\d{8} \d{2}:\d{2})$')
    if parts.isna().any().any():
        raise ValueError(f'{name}: unrecognized delivery contract')
    df['delivery_start']=pd.to_datetime(parts[0],format='%Y%m%d %H:%M',errors='raise')
    df['delivery_end']=pd.to_datetime(parts[1],format='%Y%m%d %H:%M',errors='raise')
    df['duration_minutes']=(df.delivery_end-df.delivery_start).dt.total_seconds()/60
    if not (df.duration_minutes>0).all():
        raise ValueError(f'{name}: nonpositive contract duration')
    df['source_file']=name
    df['source_line']=np.asarray(source_lines,dtype=np.int64)
    facts={'source_file':name,'encoding':encoding,'records':len(df),
           'blank_or_delimiter_only_rows':blank_rows,'exact_duplicate_records_retained':duplicate_count,
           'uncompressed_bytes':len(raw),'uncompressed_sha256':hashlib.sha256(raw).hexdigest()}
    return df,facts

def ingest(path):
    OUT.mkdir(parents=True,exist_ok=True)
    RESULTS.mkdir(parents=True,exist_ok=True)
    temporary=OUT/'trades_202608.parquet.partial'
    writer=None
    daily=[]
    products=[]
    examples=[]
    zone_pairs={}
    with zipfile.ZipFile(path) as archive:
        entries=sorted((x for x in archive.infolist() if not x.is_dir()),key=lambda x:x.filename)
        if len({x.filename for x in entries})!=len(entries):
            raise ValueError('Duplicate archive member names')
        try:
            for entry in entries:
                if not re.fullmatch(r'trades_202608\d{2}\.\d+',entry.filename):
                    raise ValueError(f'Unexpected archive member: {entry.filename}')
                df,facts=parse_member(archive.read(entry),entry.filename)
                expected_date=pd.Timestamp(entry.filename[7:15])
                if not df.session_date.eq(expected_date).all():
                    raise ValueError(f'{entry.filename}: session date does not match file date')
                table=pa.Table.from_pandas(df,preserve_index=False)
                if writer is None:
                    metadata=dict(table.schema.metadata or {})
                    metadata.update({b'timestamp_timezone':b'Schema declares CET; DST convention unverified; deliberately naive',
                                     b'quantity_unit':b'As reported; not inferred energy or signed exchange',
                                     b'duplicate_policy':b'All source records retained; no transaction ID'})
                    writer=pq.ParquetWriter(temporary,table.schema.with_metadata(metadata),compression='zstd')
                writer.write_table(table)
                facts.update({'session_date':str(expected_date.date()),'unique_contracts':int(df.contract.nunique()),
                              'execution_min':str(df.execution_time.min()),'execution_max':str(df.execution_time.max()),
                              'delivery_start_min':str(df.delivery_start.min()),'delivery_start_max':str(df.delivery_start.max()),
                              'price_min':float(df.price_eur_mwh.min()),'price_max':float(df.price_eur_mwh.max()),
                              'missing_buyer_zone':int(df.buyer_zone.eq('').sum()),
                              'missing_seller_zone':int(df.seller_zone.eq('').sum()),
                              'execution_time_date_only':int(df.execution_time_precision.eq('day').sum()),
                              'both_zones_missing':int((df.buyer_zone.eq('')&df.seller_zone.eq('')).sum()),
                              'execution_at_or_after_delivery_start':int(df.execution_time.ge(df.delivery_start).sum()),
                              'duration_minutes':sorted(df.duration_minutes.unique().tolist())})
                daily.append(facts)
                for pair,count in df.groupby(['buyer_zone','seller_zone'],dropna=False).size().items():
                    zone_pairs[pair]=zone_pairs.get(pair,0)+int(count)
                grouped=df.groupby(['contract','delivery_start','delivery_end'],sort=True).agg(
                    records=('contract','size'),execution_first=('execution_time','min'),
                    execution_last=('execution_time','max'),price_min=('price_eur_mwh','min'),
                    price_max=('price_eur_mwh','max'),price_mean=('price_eur_mwh','mean'),
                    unique_execution_seconds=('execution_time','nunique')).reset_index()
                products.append(grouped)
                selected=df[df.contract.isin(EXAMPLE_CONTRACTS)]
                if len(selected): examples.append(selected)
                print(f'{entry.filename}: {len(df):,} records, {facts["unique_contracts"]} contracts',flush=True)
        finally:
            if writer is not None: writer.close()
    temporary.replace(OUT/'trades_202608.parquet')
    daily_df=pd.DataFrame(daily)
    daily_df.to_csv(OUT/'daily_audit.csv',index=False)
    session_product_df=pd.concat(products,ignore_index=True)
    session_product_df['price_sum']=session_product_df.price_mean*session_product_df.records
    product_df=session_product_df.groupby(['contract','delivery_start','delivery_end'],as_index=False).agg(
        records=('records','sum'),execution_first=('execution_first','min'),execution_last=('execution_last','max'),
        price_min=('price_min','min'),price_max=('price_max','max'),price_sum=('price_sum','sum'))
    product_df['price_mean']=product_df.price_sum/product_df.records
    product_df=product_df.drop(columns='price_sum')
    product_df.to_parquet(OUT/'product_audit.parquet',index=False)
    product_df.to_csv(OUT/'product_audit.csv',index=False)
    example_df=pd.concat(examples,ignore_index=True) if examples else pd.DataFrame()
    example_df.to_parquet(OUT/'example_contracts.parquet',index=False)
    example_stats=[]
    for contract in EXAMPLE_CONTRACTS:
        frame=example_df[example_df.contract.eq(contract)]
        es=frame[frame.execution_time.notna()&(frame.buyer_zone.eq('10YES-REE------0')|frame.seller_zone.eq('10YES-REE------0'))]
        example_stats.append({'contract':contract,'all_published_records':len(frame),'known_es_second_precision_records':len(es),
                              'source_files':sorted(frame.source_file.unique().tolist()),
                              'es_execution_first':str(es.execution_time.min()),'es_execution_last':str(es.execution_time.max()),
                              'es_unique_execution_seconds':int(es.execution_time.nunique()),
                              'es_price_min_eur_mwh':float(es.price_eur_mwh.min()),'es_price_max_eur_mwh':float(es.price_eur_mwh.max()),
                              'es_opposite_zone_missing_records':int((es.buyer_zone.eq('')|es.seller_zone.eq('')).sum())})
    actual_dates=set(daily_df.session_date)
    missing_dates=[str(x.date()) for x in pd.date_range('2026-08-01','2026-08-31') if str(x.date()) not in actual_dates]
    summary={'source_url':URL,'official_schema':SCHEMA,
             'raw_archive_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
             'parsed_at_utc':datetime.now(timezone.utc).isoformat(),
             'archive_files':len(daily),'records':int(daily_df.records.sum()),
             'unique_delivery_contracts':int(product_df.contract.nunique()),
             'present_session_dates':sorted(actual_dates),'missing_session_dates_in_august':missing_dates,
             'session_file_month_complete':not bool(missing_dates),
             'exact_duplicate_records_retained':int(daily_df.exact_duplicate_records_retained.sum()),
             'source_columns':FIELDS,'timestamp_timezone':'Official schema section 5 declares Central European Time (CET); DST convention unresolved, all parsed timestamps deliberately naive',
             'quantity_unit':'Kept as reported; no net exchange, storage or energy inferred',
             'execution_min':daily_df.execution_min.min(),'execution_max':daily_df.execution_max.max(),
             'delivery_start_min':daily_df.delivery_start_min.min(),'delivery_start_max':daily_df.delivery_start_max.max(),
             'delivery_duration_minutes':sorted(set(x for row in daily for x in row['duration_minutes'])),
             'price_min_eur_mwh':float(daily_df.price_min.min()),'price_max_eur_mwh':float(daily_df.price_max.max()),
             'missing_buyer_zone':int(daily_df.missing_buyer_zone.sum()),
             'missing_seller_zone':int(daily_df.missing_seller_zone.sum()),
             'both_zones_missing':int(daily_df.both_zones_missing.sum()),
             'execution_time_date_only':int(daily_df.execution_time_date_only.sum()),
             'date_only_timestamp_policy':'Raw value and date retained; execution_time is NaT, excluded from event-time plots',
             'execution_at_or_after_delivery_start':int(daily_df.execution_at_or_after_delivery_start.sum()),
             'zone_pair_counts':[{'buyer_zone':a or None,'seller_zone':b or None,'records':n} for (a,b),n in sorted(zone_pairs.items())],
             'example_selection':'Prespecified Aug 15 12:00 and 18:00 quarter-hour starts, source clock',
             'example_contracts':json.loads(product_df[product_df.contract.isin(EXAMPLE_CONTRACTS)].to_json(orient='records',date_format='iso')),
             'example_plot_subsets':example_stats,
             'limitations':['ES/PT-connected published trade records; not the DE/NL market studied elsewhere.',
                            'No transaction ID; exact duplicate records preserved, not declared redundant.',
                            'One side may have missing geography; blanks are not assigned to a foreign country.',
                            'Prices are asynchronous transaction observations, not paired synchronous zonal prices.',
                            'No aggressor direction, signed net exchange, order-book lifecycle, causal loop or pole estimates inferred.',
                            'Archive coverage and source-clock checks do not certify every market transaction is present.']}
    stored_rows=pq.read_metadata(OUT/'trades_202608.parquet').num_rows
    if stored_rows!=summary['records'] or int(product_df.records.sum())!=stored_rows:
        raise ValueError('Record reconciliation failed')
    summary['record_reconciliation_passed']=True
    (OUT/'audit_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    plot_examples(example_df,daily_df)
    print(json.dumps({k:summary[k] for k in ['records','unique_delivery_contracts','missing_session_dates_in_august','exact_duplicate_records_retained','missing_buyer_zone','missing_seller_zone','execution_min','execution_max']},indent=2),flush=True)
    return summary

def plot_examples(examples,daily):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,1,figsize=(13,8),layout='constrained')
    for ax,contract in zip(axes,EXAMPLE_CONTRACTS):
        frame=examples[examples.contract.eq(contract)&examples.execution_time.notna()&
                       (examples.buyer_zone.eq('10YES-REE------0')|examples.seller_zone.eq('10YES-REE------0'))].sort_values('execution_time')
        ax.scatter(frame.execution_time,frame.price_eur_mwh,s=10,alpha=.35,color='#166b8e',rasterized=True)
        # Display summary only; empty minutes stay NaN so gaps are not interpolated.
        minute_medians=frame.set_index('execution_time').price_eur_mwh.resample('1min').median()
        ax.plot(minute_medians.index,minute_medians.values,color='#d57528',lw=1.1,label='1-minute median (gaps retained)')
        delivery_date=pd.Timestamp(contract[:8]).strftime('%d %b %Y')
        ax.set_title(f'Delivery {delivery_date} {contract[9:14]}–{contract[-5:]} | {len(frame):,} ES-participating records',loc='left')
        ax.set_ylabel('Transaction price (EUR/MWh)')
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%d Aug\n%H:%M'))
        ax.grid(alpha=.18)
        ax.legend(fontsize=8,loc='best')
    axes[-1].set_xlabel('Execution time as published (schema: CET; DST convention unverified)')
    fig.suptitle('OMIE: prices evolving for the same delivery product',fontsize=18)
    fig.text(.01,-.035,'Known Spanish participation (buyer or seller); opposite zone may be missing. Second-precision timestamps only. Dots are trades; ties retained.\nAsynchronous transactions for one contract, not a paired zonal spread. No signed flow inferred.',fontsize=10)
    for suffix in ['png','svg']:
        fig.savefig(RESULTS/f'fixed_contract_price_trajectories.{suffix}',dpi=170,bbox_inches='tight')
    plt.close(fig)
    fig,ax=plt.subplots(figsize=(12,4.2),layout='constrained')
    days=pd.date_range('2026-08-01','2026-08-31')
    counts=daily.set_index(pd.to_datetime(daily.session_date)).records.reindex(days)
    ax.bar(days,counts.fillna(0),color='#166b8e',width=.8)
    ax.axvspan(pd.Timestamp('2026-08-30 12:00'),pd.Timestamp('2026-08-31 12:00'),color='#d57528',alpha=.17)
    ax.annotate('31 Aug absent from archive',xy=(pd.Timestamp('2026-08-31'),0),xytext=(-180,75),textcoords='offset points',arrowprops={'arrowstyle':'->','color':'#925017'},color='#925017')
    ax.set_title('Published OMIE archive coverage: 1–30 August 2026',loc='left',fontsize=16)
    ax.set_ylabel('Published transaction records')
    ax.set_xlabel('Session-file date in source clock (distinct from delivery-product date)')
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d Aug'))
    ax.grid(axis='y',alpha=.18)
    fig.savefig(RESULTS/'daily_archive_coverage.png',dpi=170,bbox_inches='tight')
    plt.close(fig)

def download():
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/'trades_202608.zip'
    if not path.exists():
        response=requests.get(URL,timeout=(10,30))
        response.raise_for_status()
        if not zipfile.is_zipfile(io.BytesIO(response.content)):
            raise ValueError('Response is not a ZIP archive')
        path.write_bytes(response.content)
        meta={'url':URL,'retrieved_at':datetime.now(timezone.utc).isoformat(),
              'bytes':len(response.content),'content_type':response.headers.get('Content-Type'),
              'sha256':hashlib.sha256(response.content).hexdigest(),'official_schema':SCHEMA}
        path.with_suffix('.meta.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    meta=json.loads(path.with_suffix('.meta.json').read_text(encoding='utf-8'))
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta['sha256']:
        raise ValueError('Raw archive checksum mismatch')
    return path

def parser_self_test():
    """Focused source-format tests, including observed missing time and duplicates."""
    header='Metadata\n\n'+';'.join(EXPECTED_HEADER)+';\n'
    row='15/08/2026;20260815 12:00-20260815 12:15;A;U;10YES-REE------0;;;;-4,99;0,10;15/08/2026 10:20:31;\n'
    date_only=row.replace('15/08/2026 10:20:31','15/08/2026')
    frame,facts=parse_member((header+row+row+date_only+';;;;;;;;;;;\n').encode('cp1252'),'fixture')
    assert len(frame)==3 and facts['exact_duplicate_records_retained']==1
    assert facts['blank_or_delimiter_only_rows']==1 and facts['encoding']=='cp1252'
    assert frame.price_eur_mwh.eq(-4.99).all() and frame.quantity_reported.eq(.1).all()
    assert frame.execution_time.isna().tolist()==[False,False,True]
    assert frame.execution_time_precision.tolist()==['second','second','day']
    assert frame.source_line.tolist()==[4,5,6] and frame.duration_minutes.eq(15).all()
    for invalid in [row.replace('0,10','invalid'),row.replace('12:15','11:45'),row.replace('10:20:31','25:20:31')]:
        try: parse_member((header+invalid).encode('cp1252'),'invalid_fixture')
        except ValueError: pass
        else: raise AssertionError('Invalid source record was accepted')
    print('Parser self-test passed: schema, decimals, duplicate preservation, date-only times, source lines, invalid inputs.',flush=True)

def inspect(path):
    with zipfile.ZipFile(path) as archive:
        entries=[x for x in archive.infolist() if not x.is_dir()]
        summary=[{'name':x.filename,'bytes':x.file_size,'compressed_bytes':x.compress_size} for x in entries]
        (OUT/'archive_inventory.json').write_text(json.dumps(summary,indent=2))
        print('archive files:',len(entries),'total uncompressed bytes:',sum(x.file_size for x in entries),flush=True)
        for item in entries[:2]:
            raw=archive.read(item)
            text=raw.decode('utf-8-sig',errors='replace')
            if '\ufffd' in text[:2000]: text=raw.decode('cp1252')
            print(item.filename,flush=True)
            print('\n'.join(text.splitlines()[:7]),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--inspect',action='store_true'); p.add_argument('--self-test',action='store_true')
    args=p.parse_args()
    if args.self_test: parser_self_test()
    else:
        path=download()
        if args.inspect: inspect(path)
        else: ingest(path)
