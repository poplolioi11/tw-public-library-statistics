#!/usr/bin/env python3
"""Rebuild complete December cohorts from fixed official ODT and CSV files."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile

from build_discovered_20261028 import adapt
from build_nov2026_sources import COLUMNS, source_cards, write_json
from build_nov28_sources import CSV_FIELDS
import record_io

ROOT = Path(__file__).resolve().parents[1]
EBOOK = 'nlpi_ebook_202611'
TAINAN = 'tainan_library_2025'
EBOOK_PAGE = 'https://plisnet.nlpi.edu.tw/Frontend/ResourceShare/Index'
EBOOK_URL = 'https://plisnet.nlpi.edu.tw/public/upload/DocumentDownload/26120109150916040313120.odt'
EBOOK_SHA = '6fd7f499bb5251661e96e1c0068bdb49d1134da52c04f41a40843f0b725c15a7'
EBOOK_NAME = '電子書服務平台各縣市會員統計表-115年11月'
EBOOK_FILE = 'raw/nlpi-ebook-202611/november.odt'
EBOOK_METHOD = '四張EMF Unicode顯示文字，兩次獨立擷取比對，列基線及三欄座標逐格對照'
CITIES = (
    ('高雄市','臺南市','臺中市','桃園市','新北市','臺北市','新竹縣','新竹市','苗栗縣','宜蘭縣','彰化縣'),
    ('南投縣','雲林縣','嘉義市','嘉義縣','屏東縣','花蓮縣','臺東縣','澎湖縣','基隆市','金門縣','連江縣'),
)
ANNUAL_Y = (213,252,291,330,369,408,447,483,517,551,584,618,652,686,720)
MONTHLY_Y = (
    207,251,295,339,382,424,465,505,545,585,625,666,707,748,789,830,871,912,953,994,
    1035,1076,1117,1158,1199,1240,1281,1322,1363,1404,1445,1486,1527,1568,1609,1650,
    1691,1732,1773,
)
EMF_READBACK = {
    1:'85f08ded38e300e9201d20fdb8bc620cd4526b361fdf85a83c056610890c0309',
    2:'2d02a48c53645c00909e75b644a1dec7c1b640117daf982c95249e29baa8ad95',
    3:'dce92cb3498cdc3639e8a600bfdedad3ab18fb66fb6bc1459f869bf9318e7812',
    4:'d2c1940fab1f08f620f16535de625272ff3e6a707285c036c9c783878ec4a57c',
}
ANNUAL_FIELDS = (('loans-visits','借閱人次','人次'),('loan-volumes','借閱冊數','冊'),('new-members','新增會員數',None))
MONTHLY_FIELDS = (('members','會員數',None),('loan-volumes','借閱冊數','冊'),('volumes-per-member','平均每人借閱冊數','冊／人'))
TITLES = ('電子書服務平台_各縣市會員使用統計表_年度','電子書服務平台_各縣市會員使用統計表_月份（累計及本年度當月）')
TAINAN_DOCS = (
    ('collection','51ac3835-aa20-4aa9-9e1e-1a60e9c152fb','114年臺南市公共圖書館館藏數量統計',
     '8f283aac283904e0852ca21096991d139ebb2a03b337ae7b9b2a708dc4e248c0',2776,
     (('books','圖書資料',None),('non-books','非書資料',None),('periodicals','期刊',None),('newspapers','報紙',None),('ebooks','電子書',None))),
    ('circulation','3c4a8961-38d1-4e25-92c7-a2331799d5b3','114年臺南市公共圖書館借閱人次及借閱冊數統計',
     '61916a42c8d4ff569f795bc62f13c88abc05992ddff461f0ba83922aab0895f4',2565,
     (('loan-visits','借閱人次','人次'),('physical-loans','實體書\n借閱冊數','冊'),('digital-loans','電子書\n借閱冊數','冊'))),
)
TAINAN_METHOD = 'UTF-8 BOM 原 CSV 引號與多行欄名逐格核對；全列含原印合計及空值'
OGDL = 'https://data.gov.tw/license'


def sha(body):
    return hashlib.sha256(body).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pinned(path, digest, size):
    body = (ROOT/path).read_bytes()
    require(len(body)==size and sha(body)==digest, f'Original bytes changed: {path}')
    return body


def emr_text(body):
    """Read only the ODT images' UTF-16 EMR_EXTTEXTOUTW display commands."""
    offset = 0
    points = defaultdict(list)
    ended = False
    while offset < len(body):
        require(offset + 8 <= len(body) and not ended,'Invalid EMF record boundary')
        kind, size = struct.unpack_from('<II',body,offset)
        require(size >= 8 and size%4==0 and offset + size <= len(body),'Invalid EMF record length')
        if kind == 84:
            require(size >= 76,'Invalid EMF text header')
            x, y, count, start = struct.unpack_from('<iiII',body,offset+36)
            require(start >= 76 and start+count*2 <= size,'Invalid EMF text span')
            raw = body[offset+start:offset+start+count*2].decode('utf-16-le').strip()
            if raw:
                points[y].append((x,raw))
        ended = kind==14
        offset += size
    require(ended,'Missing EMF EOF')
    return points


def quantity(raw):
    if raw in ('','#DIV/0!'):
        return None, 'source_blank' if raw=='' else 'source_marker'
    require(re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',raw),'Invalid original numeric string')
    return raw.replace(',',''), 'reported'


def ebook_period(label):
    if label=='截至100.12':
        return 2011,12,'source_cumulative_anchor','original_cutoff_month_begin_unknown'
    if label=='115年度總計':
        return 2026,None,'source_year_total_cutoff_unconfirmed','original_year_total_exact_cutoff_unstated'
    if label=='累計至115年本月最新':
        return 2026,None,'source_latest_cumulative_cutoff_unconfirmed','original_latest_row_exact_cutoff_unstated'
    if match:=re.fullmatch(r'(\d+)年',label):
        return 1911+int(match[1]),None,'flow_source_year','original_year'
    if match:=re.fullmatch(r'累計至(\d+)\.(\d+)',label):
        return 1911+int(match[1]),int(match[2]),'source_cumulative_cutoff_month','original_cutoff_month_begin_unknown'
    if match:=re.fullmatch(r'(\d+)年(\d+)月\(當月\)',label):
        return 1911+int(match[1]),int(match[2]),'flow_source_month','original_month'
    raise ValueError('Unrecognized source period: '+label)


def common_cell(doc, table, title, row, column, raw, metric, label, unit):
    value,status=quantity(raw)
    return {
        'cell_id':f"{doc['candidate_id']}/{table}/r{row}/c{column}",'source_document_id':doc['candidate_id'],
        'source_table':table,'source_table_title':title,'source_row':row,'source_column':column,
        'source_sha256':doc['sha256'],'source_version_id':doc['candidate_id']+'@sha256:'+doc['sha256'],
        'source_url':doc['official_url'],'metric_id':metric,'metric_raw':label.replace('\n',''),
        'column_label_raw':label,'unit':unit,'unit_raw':None,
        'unit_status':'explicit_original_header_unit_phrase' if unit else 'unconfirmed',
        'value':value,'value_raw':raw,'value_status':status,'national_libraries_scope':'not_applicable',
    }


def ebook_source():
    pinned(EBOOK_FILE,EBOOK_SHA,126368)
    doc={'candidate_id':'nlpi-ebook-members-202611','title':EBOOK_NAME,'sha256':EBOOK_SHA,
         'official_url':EBOOK_URL,'catalogue_url':EBOOK_PAGE,'source_local_path':EBOOK_FILE,
         'retrieved_at':'2026-12-02T22:04:10.502872+00:00','edition_raw':'2026-12-01發布的115年11月版',
         'publication_date':'2026-12-01','publisher':'國立公共資訊圖書館'}
    images={}
    with zipfile.ZipFile(ROOT/EBOOK_FILE) as z:
        require(z.read('mimetype')==b'application/vnd.oasis.opendocument.text','Unexpected ODT MIME')
        require({n for n in z.namelist() if n.startswith('media/') and not n.endswith('/')}==
                {f'media/image{i}.emf' for i in range(1,5)},'Unexpected original image members')
        for i in range(1,5):
            images[i]=emr_text(z.read(f'media/image{i}.emf'))
    cells=[]
    for i,points in images.items():
        is_annual = i%2==1
        is_right = i>2
        table='annual' if is_annual else 'monthly-and-cumulative'
        width=117 if not is_right else 0
        title=TITLES[0 if is_annual else 1]
        first=images[1 if is_annual else 2]
        metrics=ANNUAL_FIELDS if is_annual else MONTHLY_FIELDS
        headers=sorted(points[94 if is_annual else 86])
        require(tuple(text for _,text in headers)==CITIES[is_right], 'Unexpected original counties/order')
        grid=[]
        for row,y in enumerate(ANNUAL_Y if is_annual else MONTHLY_Y,1):
            if y==1773:
                label=''.join(first[loc][0][1] for loc in (1765,1782))
                label_y=[1765,1782]
            else:
                label_y=[1730 if y==1732 else y-1]
                label_rows=[raw for loc in label_y for x,raw in first[loc] if x<110]
                require(len(label_rows)==1,'Missing original row label')
                label=label_rows[0]
            year,month,temporal,basis=ebook_period(label)
            ranked=sorted(((x-width)//77,x,raw) for x,raw in points[y])
            require([slot for slot,_,_ in ranked]==list(range(33)),'Unexpected original EMF column grid')
            grid.append('\t'.join(raw for _,_,raw in ranked))
            for slot,x,raw in ranked:
                city_index,metric_index=divmod(slot,3)
                city=headers[city_index][1]
                col=slot+1+(33 if is_right else 0)
                cell=common_cell(doc,table,title,row,col,raw,*metrics[metric_index])
                original_locator=f'ODT media/image{i}.emf; EMR_EXTTEXTOUTW x={x},y={y}; {table} row {row}, column {col}'
                flags=[]
                if label in ('累計至115.11','累計至115年本月最新'):
                    flags=['source_cumulative_rows_conflicting_reported_values']
                if raw=='#DIV/0!':
                    flags.append('source_formula_error_literal')
                cell.update(data_year=year,data_month=month,period_status=basis,
                    period_raw=label,temporal_kind=temporal,entity_raw=city,entity_kind='platform_reported_county',
                    geography_vintage='原印縣市分組；會員歸屬、居住地及去重方法未明示',
                    population_scope='國資圖電子書服務平台按原報縣市分類的會員或其借閱',
                    row_label_raw=None if is_right else label,source_edition=doc['edition_raw'],
                    source_locator=original_locator,aggregation_role='platform_reported_county_cell',
                    source_row_context=label if is_right else None,
                    source_row_context_basis='同表左半有時段原標；左右半同一資料列基線' if is_right else None,
                    source_period_left_emf=label_y,source_display_value_anchor={'x':x,'y':y},
                    source_original_display_member=f'media/image{i}.emf',
                    source_notes=['縣市為平台原報分類。會員歸屬、去重與累計起點未明示。'],
                    quality_flags=flags,independent_check={'method':EBOOK_METHOD})
                cells.append(cell)
        require(sha(('\n'.join(grid)+'\n').encode())==EMF_READBACK[i],'Independent original grid digest differs')
    require(len(cells)==3564 and sum(c['value_raw']=='#DIV/0!' for c in cells)==12,'Unexpected ebook file totals')
    return [doc],cells


def tainan_source():
    from urllib.parse import quote
    documents,cells=[],[]
    for kind,resource,title,digest,size,metrics in TAINAN_DOCS:
        url='https://data.tainan.gov.tw/File/DirectDownload/'+resource+'?fileName='+quote(title)
        doc={'candidate_id':'tainan-library-2025-'+kind,'title':title,'sha256':digest,'official_url':url,
             'catalogue_url':'https://data.tainan.gov.tw/Resource/'+resource,
             'source_local_path':f'raw/tainan-library-2025/{kind}.csv',
             'retrieved_at': '2026-12-02T22:04:51.332639+00:00' if kind=='collection' else '2026-12-02T22:04:51.341329+00:00',
             'edition_raw':'114年','publication_date':'2026-03-21','publisher':'臺南市政府文化局'}
        documents.append(doc)
        pinned(doc['source_local_path'],digest,size)
        with (ROOT/doc['source_local_path']).open(encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f)
            require(next(reader)==['Seq','館別',*(label for _,label,_ in metrics)],'Unexpected original headers')
            rows=list(reader)
        require(len(rows)==47 and rows[-1][1]=='總計' and (kind!='circulation' or rows[45][1:]==['','','','']),
                'Unexpected original rows')
        for row,values in enumerate(rows,1):
            require(len(values)==len(metrics)+2 and int(values[0])==row,'Unexpected original Seq or headers')
            facility=values[1].strip()
            for i,(metric,label,unit) in enumerate(metrics,2):
                cell=common_cell(doc,kind,title,row,i+1,values[i].strip(),metric,label,unit)
                is_total=row==47
                flags=['source_arithmetic_inconsistency'] if kind=='collection' and is_total and i in (2,3) else []
                if '?' in facility:
                    flags.append('source_geographic_label_uncertain')
                cell.update(data_year=2025,period_raw='114年',period_status='dataset_title_reference_year_exact_cutoff_unconfirmed',
                    temporal_kind='stock_source_year_reference' if kind=='collection' else 'flow_source_year',
                    entity_raw='臺南市',entity_kind='county_official_table' if is_total else 'municipal_library_institution',
                    geography_vintage='臺南市；館別沿用原印',population_scope='臺南市政府文化局該表列名館別與原報合計',
                    row_label_raw=values[1],source_facility_raw=values[1],facility=facility or None,
                    source_edition='114年',source_edition_roc=114,source_locator=f'CSV Seq={row}; column {i+1} ({label.replace(chr(10)," ")})',
                    aggregation_role='published_total' if is_total else 'facility_cell',
                    source_notes=['欄名與合計依原CSV。資料期間依原發布標題；確切截止日未明示。'],
                    quality_flags=flags,independent_check={'method':TAINAN_METHOD})
                cells.append(cell)
    require(len(cells)==376 and sum(c['value_status']=='source_blank' for c in cells)==6,'Unexpected Tainan original totals')
    return documents,cells


def build(batch):
    ebook=batch==EBOOK
    documents,cells=(ebook_source if ebook else tainan_source)()
    for doc in documents:
        doc.update(source_sha256=doc['sha256'],recheck_interval_days=365 if ebook else 90)
    by_id={d['candidate_id']:d for d in documents}
    intermediate=[]
    for cell in cells:
        d=by_id[cell['source_document_id']]
        row=adapt(cell,d)
        if ebook:
            row.update(source_family='國資圖電子書服務平台縣市會員統計',
                       comparability='source_publisher_monthly_snapshot_only_no_trend_certified')
        else:
            row.update(source_family='臺南市公共圖書館年度營運統計',
                       license_status='OGDL-1.0_explicit_local_catalog',license_url=OGDL,
                       unit_basis='literal_original_heading' if cell['unit'] else 'original_csv_unit_unstated',
                       facility=cell.get('facility'),comparability='source_agency_observed_year_only')
            row['series_id']+='-'+sha((cell.get('facility') or 'unnamed-row').encode())[:12]
        row['source_location_kind']='odt_emf_display_cell' if ebook else 'official_csv_cell'
        if cell['unit'] is None:
            row['unit_basis']='original_heading_does_not_establish_counting_unit'
        row['publication_year']=int(d['publication_date'][:4])
        require(not set(row)-set(COLUMNS),'Undeclared canonical fields')
        intermediate.append({field:row.get(field) for field in COLUMNS})
    rows=intermediate
    require(len(rows)==len({r['observation_id'] for r in rows}),'Duplicate source identity')
    raw=(ROOT/documents[0]['source_local_path']).parent
    write_json(raw/'documents.json',{'documents':documents})
    write_json(raw/'definition-evidence.json',source_cards(rows,EBOOK_METHOD if ebook else TAINAN_METHOD))
    record_io.write(ROOT,str((raw/'source_cells.jsonl').relative_to(ROOT)),cells)
    write_json(raw/'verification.json',{
        'records':len(rows),'tables':dict(Counter(r['source_table'] for r in rows)),
        'value_statuses':dict(Counter(r['value_status'] for r in rows)),
        'reported_zeroes':sum(r['value']==0 for r in rows),
        'independent_emf_grid_sha256':EMF_READBACK if ebook else {},
        'human_double_collation_completed':False,
    })
    record_io.write(ROOT,f'derived/{batch}_observations.jsonl',rows)
    with (ROOT/f'derived/{batch}_long.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=CSV_FIELDS,extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            d=by_id[row['component_source_id']]
            writer.writerow({**row,'source_url':row['source_page_url'],'source_download_url':row['source_url'],
              'source_local_path':row['source_snapshot_path'],'source_retrieved_at':row['retrieved_at'],
              'source_title':d['title'],'publication_date':d['publication_date']})
    print(json.dumps({'batch':batch,'records':len(rows)},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch',required=True,choices=[EBOOK,TAINAN])
    build(parser.parse_args().batch)
