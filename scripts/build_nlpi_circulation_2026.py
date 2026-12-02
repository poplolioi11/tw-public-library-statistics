#!/usr/bin/env python3
"""Extract every cell of NLPI's pinned ROC 102–113 circulation XML."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
from xml.dom import minidom
import xml.etree.ElementTree as ET

from build_discovered_20261028 import adapt
from build_nov2026_sources import COLUMNS, source_cards, write_json
from build_nov28_sources import CSV_FIELDS
import record_io

ROOT = Path(__file__).resolve().parents[1]
BATCH = 'nlpi_circulation_2013_2024'
DOCUMENT = 'nlpi-circulation-2013-2024'
TITLE = '國立公共資訊圖書館流通服務統計'
AGENCY = '國立公共資訊圖書館'
CATALOG = 'https://data.gov.tw/dataset/26373'
URL = 'https://www.nlpi.edu.tw/opendata/af77592f-7aeb-42af-9851-3bf1c7f16cb1?format=xml'
OGDL = 'https://data.gov.tw/license'
RAW = Path('raw') / DOCUMENT
SOURCE = RAW / 'circulation.xml'
SHA256 = '10a0a26ac09d4b7cc6880f1440c8f11b33693881cd26038dc0d2ef4c0737f138'
SIZE = 13276
GRID_SHA256 = 'f88d089052596ebabb08c938129b22d6ddcd156b926b83a0056d428cb1969c08'
RETRIEVED = '2026-12-03T07:21:11.830440+08:00'
CATALOG_METADATA_UPDATED = '2025-12-11 17:23'
EDITION = '涵蓋民國102–113年；原XML未標版號，以原件SHA-256識別'
TABLE = 'items'
METHOD = '完整官方XML以ElementTree和DOM逐格對讀，保留原標記與原報小數'
ANNUAL_FLOW = 'flow_source_year'
YEAR_REFERENCE_STOCK = 'stock_source_year_reference'
PERIOD_STATUS = 'explicit_roc_year_exact_dates_unstated'
TOTALS = {6:(2,3,4,5), 10:(7,8,9), 14:(11,12,13), 18:(15,16,17)}

# Each field preserves the source label. “借閱冊數總計” pools 冊 and 件.
COLUMNS_REVIEWED = (
    ('入館人數', 'entrants', '人', '人數', ANNUAL_FLOW),
    ('借閱證新增讀者申辦件數', 'new-physical-card-applications', '件', '件數', ANNUAL_FLOW),
    ('數位借閱證新增讀者申辦件', 'new-digital-card-applications', '件', '件', ANNUAL_FLOW),
    ('電子書會員新增讀者申辦件', 'new-ebook-member-applications', '件', '件', ANNUAL_FLOW),
    ('合作播映證新增申辦件', 'new-screening-card-applications', '件', '件', ANNUAL_FLOW),
    ('新增讀者申辦件數總計', 'new-applications-total', '件', '件數', ANNUAL_FLOW),
    ('實體證讀者總人數', 'physical-card-readers', '人', '人數', YEAR_REFERENCE_STOCK),
    ('數位讀者總人數', 'digital-readers', '人', '人數', YEAR_REFERENCE_STOCK),
    ('一證通用讀者總人數', 'shared-card-readers', '人', '人數', YEAR_REFERENCE_STOCK),
    ('讀者總人數總計', 'readers-total', '人', '人數', YEAR_REFERENCE_STOCK),
    ('紙本書借閱冊數', 'physical-book-loans', '冊', '冊數', ANNUAL_FLOW),
    ('電子書借閱冊數', 'ebook-loans', '冊', '冊數', ANNUAL_FLOW),
    ('視聽資料借閱件數', 'audiovisual-loans', '件', '件數', ANNUAL_FLOW),
    ('借閱冊數總計', 'loans-total-mixed-material-units', None, '冊數', ANNUAL_FLOW),
    ('紙本書借閱人次', 'physical-book-loan-visits', '人次', '人次', ANNUAL_FLOW),
    ('電子書借閱人次', 'ebook-loan-visits', '人次', '人次', ANNUAL_FLOW),
    ('視聽資料借閱人次', 'audiovisual-loan-visits', '人次', '人次', ANNUAL_FLOW),
    ('借閱人次總計', 'loan-visits-total', '人次', '人次', ANNUAL_FLOW),
)


def digest(body):
    return hashlib.sha256(body).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_grid(body):
    require(len(body) == SIZE and digest(body) == SHA256, 'Official XML bytes differ from reviewed source')
    require(b'<!DOCTYPE' not in body and b'<!ENTITY' not in body, 'Unexpected document declaration')
    root = ET.fromstring(body)
    require(root.tag == 'opendata' and [node.tag for node in root] == ['items'], 'Unexpected XML envelope')
    items = root[0]
    require([item.tag for item in items] == ['item'] * 12, 'Expected twelve annual items')
    expected = ('年度', *(column[0] for column in COLUMNS_REVIEWED))
    require(all(tuple(field.tag for field in item) == expected for item in items), 'Original header order differs')
    require(all(not field.attrib and not list(field) for item in items for field in item), 'Unexpected nested fields')
    grid = [[(field.tag, field.text if field.text is not None else '') for field in item] for item in items]

    # Independently traverse original DOM tags and text nodes.
    with minidom.parseString(body) as doc:
        root = doc.documentElement
        readback = [
            [(field.nodeName, ''.join(text.data for text in field.childNodes))
             for field in item.childNodes if field.nodeType == field.ELEMENT_NODE]
            for item in root.getElementsByTagName('item')
        ]
    require(grid == readback, 'Independent XML reading differs')
    require(digest(json.dumps(grid, ensure_ascii=False, separators=(',', ':')).encode()) == GRID_SHA256,
            'Reviewed original XML cells differ')
    require([item[0][1] for item in grid] == [f'{year}年' for year in range(102, 114)], 'Unexpected source years')
    return grid


def literal(raw):
    if raw in ('', '-'):
        return None, 'source_marker' if raw else 'source_blank'
    require(re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', raw), f'Unexpected source value: {raw!r}')
    return raw, 'reported'


def totals_review(grid):
    totals = {}
    for total, components in TOTALS.items():
        matched, skipped, mismatched = 0, [], []
        for item in grid:
            label = item[0][1]
            values = [item[k][1] for k in (*components, total)]
            if any(literal(value)[0] is None for value in values):
                skipped.append(label)
                continue
            parts = [int(value) for value in values]
            if parts[-1] == sum(parts[:-1]):
                matched += 1
            else:
                mismatched.append({'year_label':label,'published_value':parts[-1],
                                   'component_arithmetic_total':sum(parts[:-1])})
        totals[grid[0][total][0]] = {
            'component_labels':[grid[0][k][0] for k in components],
            'matched':matched,
            'skipped_due_to_source_marker':skipped,
            'discrepancies':mismatched,
            'comparison_note':'僅核原欄的算術關係，原報總計、單位與母體均保留',
        }
    require(sum(t['matched'] for t in totals.values()) == 45
            and sum(len(t['skipped_due_to_source_marker']) for t in totals.values()) == 3
            and not any(t['discrepancies'] for t in totals.values()),
            'Reviewed source total relationships differ')
    return totals


def cell_of(row, column, year_label, specification, raw):
    label, metric, unit, raw_unit, temporal = specification
    value, status = literal(raw)
    flags = []
    notes = ['機關層級的國資圖原報數值；原XML未列館點涵蓋範圍或跨類去重方法。']
    if status == 'source_marker':
        flags.append('original_hyphen_meaning_unconfirmed')
        notes.append('原XML為「-」，未解釋原因。')
    if metric == 'entrants':
        notes.append('入館人數沿用原欄字樣，計數方法與是否去重未明示。')
        if '.' in raw:
            flags.append('reported_fractional_person_source_rule_unconfirmed')
            notes.append('原報出現小數，計算方法未明示，維持原值。')
    if unit is None:
        flags.append('source_published_total_mixed_units')
        notes.append('原欄總計含紙本與電子書冊數及視聽資料件數，單一標準單位未確認。')
    if temporal == YEAR_REFERENCE_STOCK:
        notes.append('讀者總人數的確切統計截止日未列。')
    if column - 1 in TOTALS:
        notes.append('此為原報總計；與分項欄分開保留。')
    year_roc = int(year_label[:-1])
    return {
        'cell_id': f'{DOCUMENT}/{TABLE}/r{row}/c{column}',
        'source_document_id': DOCUMENT, 'source_table': TABLE, 'source_table_title': TITLE,
        'source_row': row, 'source_column': column, 'source_sha256': SHA256,
        'source_version_id': f'{DOCUMENT}@sha256:{SHA256}', 'source_url': URL,
        'source_locator': f'/opendata/items/item[{row}]/{label}',
        'metric_id': metric, 'metric_raw': label, 'column_label_raw': label,
        'unit': unit, 'unit_raw': raw_unit,
        'unit_status':'explicit_original_header_unit_phrase' if unit else 'mixed_source_components_no_uniform_unit',
        'value':value, 'value_raw':raw, 'value_status':status,
        'data_year':1911 + year_roc, 'period_raw':year_label, 'period_status':PERIOD_STATUS,
        'temporal_kind':temporal, 'row_label_raw':year_label, 'source_edition':EDITION,
        'entity_raw':AGENCY, 'entity_kind':'national_library_agency_reported',
        'geography_vintage':'國資圖本機關原報；原XML未列館點及行政區邊界',
        'national_libraries_scope':'individual_national_library_agency_reported',
        'population_scope':'國資圖原報所載入館、申辦、讀者及借閱統計；個人與證別去重口徑未列',
        'aggregation_role':'published_total' if column - 1 in TOTALS else 'agency_reported_component',
        'source_notes':notes, 'quality_flags':flags,
        'independent_check':{'method':METHOD},
    }


def build(root):
    grid = read_grid((root / SOURCE).read_bytes())
    totals = totals_review(grid)
    cells = [
        cell_of(row, column, item[0][1], specification, value)
        for row, item in enumerate(grid, 1)
        for column, (specification, (_, value)) in enumerate(zip(COLUMNS_REVIEWED, item[1:]), 2)
    ]
    doc = {
        'candidate_id':DOCUMENT, 'title':TITLE, 'sha256':SHA256, 'source_sha256':SHA256,
        'bytes':SIZE, 'official_url':URL, 'catalogue_url':CATALOG, 'publisher':AGENCY,
        'source_local_path':SOURCE.as_posix(), 'retrieved_at':RETRIEVED, 'edition_raw':EDITION,
        'catalogue_metadata_updated_raw':CATALOG_METADATA_UPDATED,
        'publication_date':None, 'recheck_interval_days':90,
        'license_status':'OGDL-1.0_explicit_catalog', 'license_url':OGDL,
    }
    rows = []
    for cell in cells:
        row = adapt(cell, doc)
        row.update(source_family=TITLE, source_location_kind='official_xml_element',
                   license_status=doc['license_status'], license_url=OGDL,
                   unit_basis='literal_original_heading' if cell['unit'] else 'original_heading_and_mixed_source_components',
                   comparability='source_agency_original_annual_series_only_subject_to_definition_review')
        require(not set(row) - set(COLUMNS), 'Undeclared canonical fields')
        rows.append({field:row.get(field) for field in COLUMNS})
    counts = Counter(row['value_status'] for row in rows)
    require(len(rows) == len({row['observation_id'] for row in rows}) == 216
            and counts == {'reported':204,'source_marker':12}
            and sum(row['value']==0 for row in rows) == 0, 'Reviewed batch totals differ')
    require([(row['data_year'],row['source_field'],row['raw_value'])
             for row in rows if isinstance(row['value'],float)] == [(2016,'入館人數','2168239.5')],
            'Reviewed exceptional source numeric value differs')
    output = root / 'derived'
    output.mkdir(parents=True, exist_ok=True)
    write_json(root / RAW / 'documents.json', {'documents':[doc]})
    write_json(root / RAW / 'definition-evidence.json', source_cards(rows, METHOD))
    record_io.write(root, str(RAW / 'source_cells.jsonl'), cells)
    write_json(root / RAW / 'verification.json', {
        'records':len(rows), 'source_sha256':SHA256, 'original_grid_sha256':GRID_SHA256,
        'independent_parsers':['xml.etree.ElementTree','xml.dom.minidom'],
        'original_rows':len(grid), 'statistical_fields_per_row':len(COLUMNS_REVIEWED),
        'tables':{TABLE:len(rows)}, 'value_statuses':dict(counts), 'reported_zeroes':0,
        'official_catalogue':CATALOG, 'license_url':OGDL, 'original_totals_arithmetic_checks':totals,
        'exceptional_reported_original_values':[{'year':2016,'source_column':'入館人數','value_raw':'2168239.5'}],
        'human_double_collation_completed':False,
    })
    record_io.write(root, f'derived/{BATCH}_observations.jsonl', rows)
    with (output / f'{BATCH}_long.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, 'source_url':CATALOG, 'source_download_url':URL,
                             'source_local_path':SOURCE.as_posix(), 'source_retrieved_at':RETRIEVED,
                             'source_title':TITLE})
    return len(rows)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', type=Path, default=ROOT)
    cli.add_argument('--batch', choices=(BATCH,), default=BATCH)
    args = cli.parse_args()
    print(json.dumps({'batch':args.batch,'records':build(args.root.resolve())}, ensure_ascii=False))
