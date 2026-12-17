"""Explicit private asset registries, immutable versions and source-bound reuse."""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/workflow'))
from state import TaskStore, task_lock

VOCAB = json.loads((ROOT/'config/asset-vocabulary.json').read_text(encoding='utf-8'))
NATIVE_COPY_TYPES={'deck_template','business_template','user_template','page_layout','chart_component','diagram_component'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def bounded(path):
    original=Path(path).absolute()
    for parent in (original, *original.parents):
        if parent.exists() and (parent.is_symlink() or getattr(parent.lstat(),'st_file_attributes',0)&1024):
            raise ValueError('Linked asset directories are unsupported')
    value = original.resolve()
    if not any(value != base and value.is_relative_to(base) for base in (ROOT/'projects', ROOT/'tests/e2e/output')):
        raise ValueError('Use a private library or task under projects or tests/e2e/output')
    for parent in (value, *value.parents):
        if parent.exists() and (parent.is_symlink() or getattr(parent.lstat(),'st_file_attributes',0)&1024):
            raise ValueError('Linked asset directories are unsupported')
    return value


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, data, exclusive=False):
    text = json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    if exclusive:
        with path.open('x',encoding='utf-8') as stream:
            stream.write(text)
    else:
        with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as stream:
            stream.write(text)
            temporary = Path(stream.name)
        try:
            if read(temporary) != data:
                raise ValueError('Asset write read-back mismatch')
            os.replace(temporary,path)
        finally:
            temporary.unlink(missing_ok=True)
    if read(path) != data:
        raise ValueError('Persisted asset read-back mismatch')


def file_entry(path):
    path = bounded(path)
    if not path.is_file() or path.stat().st_size > 128*1024*1024:
        raise ValueError('Asset file unavailable or too large')
    return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha(path)}


def live_file(record):
    relative = record['path']
    path = PurePosixPath(relative)
    if path.is_absolute() or '..' in path.parts or '\\' in relative or ':' in relative:
        raise ValueError('Invalid relative asset path')
    result = bounded(ROOT/relative)
    if sha(result) != record['sha256']:
        raise ValueError('Asset source changed; import and review a new version')
    return result


def dependencies(record):
    """Include saved history evidence without treating it as a new render receipt."""
    return [record['source'], *([record['profile']] if record.get('profile') else []),
            *record['previews'], *record.get('history', {}).get('evidence', [])]


class Library:
    def __init__(self, directory):
        self.root = bounded(directory)
        self.index = self.root/'index.json'

    def create(self, name):
        self.root.mkdir(parents=True,exist_ok=True)
        with task_lock(self.root):
            if self.index.exists():
                raise FileExistsError('Library exists')
            write(self.index,{'name':name,'visibility':'private','revision':0,'active':{},'versions':{}},exclusive=True)
        return read(self.index)

    def resolve(self, identity, version=None):
        index = read(self.index)
        key = f'{identity}@{version or index["active"].get(identity,"")}'
        filename = index['versions'].get(key)
        if not filename or not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}-v[1-9][0-9]*\.json', filename):
            raise ValueError('Unknown asset version')
        record = read(bounded(self.root/filename))
        if digest({k:v for k,v in record.items() if k!='fingerprint'}) != record.get('fingerprint'):
            raise ValueError('Asset record fingerprint differs')
        if record['id'] != identity or f'{identity}@{record["version"]}' != key:
            raise ValueError('Asset record identity differs')
        return record

    def add(self, revision, data):
        required={'id','name','type','description','style','industry','scenario','content_relation','page_function','density',
                  'outputs','languages','author','origin','license','attribution','redistribution','reuse_approval','source','profile',
                  'previews','input_schema','rules','limitations','links'}
        if not isinstance(data,dict) or set(data)-{'business','history'}!=required:
            raise ValueError('Asset metadata fields incomplete or unknown')
        history=data.get('history')
        if 'history' in data:
            if (data['type']!='user_template' or not isinstance(history,dict)
                    or set(history)!={'evidence','confirmation','purpose'}
                    or not isinstance(history['evidence'],list) or not history['evidence']
                    or not all(isinstance(p,str) and p for p in history['evidence'])
                    or not all(isinstance(history[k],str) and history[k].strip() for k in ('confirmation','purpose'))
                    or data['profile'] is not None or data['redistribution']!='private_only'):
                raise ValueError('Historical custom templates require private evidence and reference-only reuse')
        if data['type']=='business_template':
            business=data.get('business')
            fields={'sections','metrics','materials','update_rules','privacy_review'}
            if (not isinstance(business,dict) or set(business)!=fields
                    or any(not isinstance(business[key],list) or not business[key]
                           or not all(isinstance(value,str) and value.strip() for value in business[key]) for key in fields)):
                raise ValueError('Business templates require update fields and explicit privacy review')
        elif 'business' in data:
            raise ValueError('Business update fields belong to business templates')
        if not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}',str(data['id'])):
            raise ValueError('Invalid asset ID')
        for key in ('name','description','author','origin','license','reuse_approval'):
            if not isinstance(data[key],str) or not data[key].strip():
                raise ValueError('Missing asset description or rights basis')
        for key in ('style','industry','scenario','content_relation','page_function','outputs','languages'):
            vocabulary=VOCAB[{'style':'styles','industry':'industries','scenario':'scenarios','content_relation':'relations','page_function':'page_functions'}.get(key,key)]
            if not isinstance(data[key],list) or not data[key] or len(set(data[key]))!=len(data[key]) or not set(data[key])<=set(vocabulary):
                raise ValueError('Unknown or duplicate asset vocabulary: '+key)
        if data['type'] not in VOCAB['types'] or data['density'] not in VOCAB['density'] or data['redistribution'] not in ('private_only','allowed_with_attribution'):
            raise ValueError('Unknown asset classification or redistribution condition')
        if not isinstance(data['input_schema'],dict) or not all(isinstance(data[key],list) and all(isinstance(s,str) for s in data[key]) for key in ('rules','limitations')):
            raise ValueError('Invalid rules or input schema')
        if not isinstance(data['previews'],list) or not 1<=len(data['previews'])<=12:
            raise ValueError('Asset requires representative rendered pages')
        source=file_entry(ROOT/data['source'])
        profile=file_entry(ROOT/data['profile']) if not history else None
        previews=[file_entry(ROOT/path) for path in data['previews']]
        if any(Path(p['path']).suffix.lower()!='.png' for p in previews):
            raise ValueError('Use actual PNG page renders')
        if history:
            history={**history,'evidence':[file_entry(ROOT/path) for path in history['evidence']]}
            if Path(source['path']).suffix.lower() not in ('.pptx','.pdf'):
                raise ValueError('Historical templates must reference a saved PPTX or PDF')
        else:
            design=read(live_file(profile))
            if design.get('scope')!='private_source_linked' or design['source']['sha256']!=source['sha256']:
                raise ValueError('Design profile is not bound to this source')
            actual_previews={p['render']['sha256'] for p in design['layers']['page_roles_and_narrative']}
            if any(p['sha256'] not in actual_previews for p in previews):
                raise ValueError('Preview is not a real rendered page of this source')
        with task_lock(self.root):
            index=read(self.index)
            if index['revision']!=revision:
                raise ValueError('Stale library revision')
            for identity, active in index['active'].items():
                existing=self.resolve(identity,active)
                if identity!=data['id'] and existing['type']==data['type'] and existing['source']['sha256']==source['sha256']:
                    raise ValueError('Duplicate source for the same asset type; version the existing asset')
            if not isinstance(data['links'],list):
                raise ValueError('Asset relations must be a list')
            for link in data['links']:
                if set(link)!={'kind','id','version'} or link['kind'] not in VOCAB['links']:
                    raise ValueError('Invalid asset relation')
                self.resolve(link['id'],link['version'])
            versions=[int(k.split('@')[1]) for k in index['versions'] if k.startswith(data['id']+'@')]
            version=max(versions,default=0)+1
            if versions:
                old=self.resolve(data['id'],max(versions))
                if old['type']!=data['type']:
                    raise ValueError('Asset type cannot change between versions')
            engine='native_exact_copy' if not history and data['type'] in NATIVE_COPY_TYPES else 'reference_only'
            now=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
            record={**data,'version':version,'status':('Reference' if history else 'Adapted' if engine=='native_exact_copy' else 'Imported'),'engine':engine,'visibility':'private',
                    'source':source,'profile':profile,'previews':previews,'created_at':now,'updated_at':now}
            if history:
                record['history']=history
            record['fingerprint']=digest(record)
            filename=f'{data["id"]}-v{version}.json'
            record_file=self.root/filename
            if record_file.exists():
                # An interrupted index write may leave this immutable version unreferenced.
                orphan=read(record_file)
                comparable=lambda item:{k:v for k,v in item.items() if k not in ('created_at','updated_at','fingerprint')}
                if (comparable(orphan)!=comparable(record)
                        or orphan.get('fingerprint')!=digest({k:v for k,v in orphan.items() if k!='fingerprint'})):
                    raise ValueError('An interrupted version has different inputs; preserve it for review')
                record=orphan
            else:
                write(record_file,record,exclusive=True)
            index['versions'][f'{data["id"]}@{version}']=filename
            index['active'][data['id']]=version
            index['revision']+=1
            write(self.index,index)
        return record

    def describe(self, identity, version=None):
        from asset_details import describe
        record=self.resolve(identity,version)
        for entry in dependencies(record):
            live_file(entry)
        for link in record['links']:
            self.resolve(link['id'],link['version'])
        return {'asset':record,'details':describe(record,self.resolve(identity,1)['created_at'])}

    def recommendation_records(self):
        records=[];unavailable=[]
        for record in self.query():
            try:
                for entry in dependencies(record):
                    live_file(entry)
            except (OSError,ValueError):
                unavailable.append({'resource_id':record['id'],'reason':'源文件、预览或保存证据已变化，需重新检查'})
                continue
            records.append(record)
        return records,unavailable

    def recommend(self, request):
        from recommend import rank
        records,unavailable=self.recommendation_records()
        return {**rank(records,request),'unavailable':unavailable}

    def similar(self, identity, version=None, limit=3):
        from recommend import similar
        seed=self.describe(identity,version)['asset']
        records,unavailable=self.recommendation_records()
        return {**similar(records,seed,limit),'unavailable':unavailable}

    def query(self, text='', **filters):
        if set(filters)-{'type','style','industry','scenario','output'}:
            raise ValueError('Unknown search filter')
        index=read(self.index)
        terms=text.casefold().split()
        matches=[]
        for identity, version in index['active'].items():
            item=self.resolve(identity,version)
            haystack=json.dumps(item,ensure_ascii=False).casefold()
            if not all(term in haystack for term in terms):
                continue
            if any(value not in (item.get(key) if isinstance(item.get(key),list) else [item.get(key)]) for key,value in filters.items() if key!='output'):
                continue
            if filters.get('output') and filters['output'] not in item['outputs']:
                continue
            matches.append(item)
        return matches

    def activate(self, revision, identity, version):
        with task_lock(self.root):
            index=read(self.index)
            if index['revision']!=revision:
                raise ValueError('Stale library revision')
            record=self.resolve(identity,version)
            for entry in dependencies(record):
                live_file(entry)
            index['active'][identity]=version
            index['revision']+=1
            write(self.index,index)
        return index

    def select(self, workspace, task_id, revision, selection):
        if set(selection)!={'resource_id','version','fingerprint'}:
            raise ValueError('Invalid gallery selection')
        record=self.resolve(selection['resource_id'],selection['version'])
        if record['fingerprint']!=selection['fingerprint']:
            raise ValueError('Asset metadata changed')
        for entry in dependencies(record):
            live_file(entry)
        return TaskStore(workspace).mutate(task_id,revision,'select',selection)

    def copy(self, workspace, task_id, revision, selection, output):
        record=self.resolve(selection['resource_id'],selection['version'])
        if record['engine']!='native_exact_copy':
            raise ValueError('This asset has no verified native-template reuse route')
        if record['fingerprint']!=selection['fingerprint']:
            raise ValueError('Asset metadata changed')
        for preview in record['previews']:
            live_file(preview)
        store=TaskStore(workspace)
        state=store.read(task_id)
        expected={**selection,'source_sha256':record['source']['sha256']}
        if (state['revision']!=revision or state['selection']!=selection
                or state['confirmations'].get('preview',{}).get('data')!=expected):
            raise ValueError('Confirm this exact selected source and its real rendered preview')
        directory=store.directory(task_id)
        output=bounded(output)
        if not output.is_relative_to(directory.resolve()/'pptx'):
            raise ValueError('Save the selected template inside this task pptx directory')
        store.verify_materials(directory,state)
        if output.exists():
            raise FileExistsError('Preserve the existing output')
        state=store.mutate(task_id,state['revision'],'advance',{'stage':'generation'})
        run_id='asset-'+digest(str(output))[:20]
        receipt={'run_id':run_id,'capability':'assets:exact_copy','input_hash':digest(expected),'status':'running','outputs':[]}
        state=store.mutate(task_id,state['revision'],'record-run',receipt)
        spec=importlib.util.spec_from_file_location('asset_profile',ROOT/'scripts/native/design_profile.py')
        profile=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(profile)
        try:
            result=profile.exact_copy(live_file(record['source']),live_file(record['profile']),record['profile']['sha256'],output)
            for preview in record['previews']:
                live_file(preview)
            receipt.update(status='passed',outputs=[{'path':output.relative_to(directory).as_posix(),'sha256':result['sha256']}])
            store.mutate(task_id,state['revision'],'record-run',receipt)
        except (OSError, ValueError, KeyError) as error:
            receipt.update(status='failed',outputs=[],error=str(error))
            try:
                store.mutate(task_id,state['revision'],'record-run',receipt)
            except ValueError:
                pass  # Preserve changed task state and any generated file for explicit recovery.
            raise
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['create','add','query','describe','recommend','similar','activate','select','copy'])
    parser.add_argument('--library',type=Path,required=True)
    parser.add_argument('--data',type=Path)
    parser.add_argument('--revision',type=int)
    parser.add_argument('--name',default='我的设计资产')
    parser.add_argument('--text',default='')
    parser.add_argument('--type')
    parser.add_argument('--scenario')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--workspace',type=Path)
    parser.add_argument('--task-id')
    args=parser.parse_args()
    try:
        library=Library(args.library)
        payload=read(args.data) if args.data else {}
        if args.action=='create': result=library.create(args.name)
        elif args.action=='add': result=library.add(args.revision,payload)
        elif args.action=='query': result=library.query(args.text,**{k:v for k,v in {'type':args.type,'scenario':args.scenario}.items() if v})
        elif args.action=='describe': result=library.describe(payload['id'],payload.get('version'))
        elif args.action=='recommend': result=library.recommend(payload)
        elif args.action=='similar': result=library.similar(payload['id'],payload.get('version'),payload.get('limit',3))
        elif args.action=='activate': result=library.activate(args.revision,payload['id'],payload['version'])
        elif args.action=='select': result=library.select(args.workspace,args.task_id,args.revision,payload)
        else: result=library.copy(args.workspace,args.task_id,args.revision,payload,args.output)
        print(json.dumps({'status':'passed','result':result},ensure_ascii=False))
        return 0
    except (OSError,ValueError,KeyError,TypeError) as error:
        print(json.dumps({'status':'failed','error':str(error)},ensure_ascii=False))
        return 1


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
