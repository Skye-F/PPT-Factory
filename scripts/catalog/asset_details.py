"""Conservative, version-bound descriptions for new and existing asset records."""
from pathlib import Path


def describe(record, first_created_at=None):
    native=record['engine']=='native_exact_copy'
    kind=Path(record['source']['path']).suffix.lstrip('.').upper()
    if kind=='PDF':
        editability={'level':'visual_reference_only','label':'视觉参考，不是可编辑母版',
                     'note':'PDF用于参考配色、品牌和版式；需在新稿中重建并检查。'}
    elif native:
        editability={'level':'source_objects_preserved','label':'原稿对象完整保留',
                     'note':'精确复制保留源PPTX字节；图片内部文字不因此可编辑，具体修改仍按原稿保护流程。'}
        if record['type'] in ('page_layout','chart_component','diagram_component'):
            editability['note']+=' 当前提供单组件原版样张，不自动填入新数据或合并进整稿。'
    else:
        editability={'level':'inspection_required','label':'可编辑范围待原稿检查',
                     'note':'登记或历史认可不能证明新任务可编辑范围；先检查实际原稿。'}
    evidence=record.get('history',{}).get('evidence',[])
    return {'schema_version':1,'record_fingerprint':record['fingerprint'],
            'asset_created_at':first_created_at or record['created_at'],
            'version_created_at':record['created_at'],'updated_at':record.get('updated_at',record['created_at']),
            'timestamp_basis':'immutable_version_record','editability':editability,
            'interaction':{'status':'not_verified','label':'动效及交互未在本路径验收',
                           'note':'代表页为静态图片，不能据此承诺动画、视频或网页交互可用。'},
            'requirements':[{'name':'Python','purpose':'本地索引及受控复制'},
                            {'name':'PowerPoint','purpose':'正式PPTX真实渲染验收'}] if native else
                           [{'name':'原稿检查','purpose':'重新确认可编辑范围及保护对象'}],
            'dependency_counts':{'source':1,'design_profile':int(bool(record.get('profile'))),
                                 'preview':len(record['previews']),'history_evidence':len(evidence),
                                 'linked_assets':len(record['links'])},
            'verification_label':'历史预览，本次未重渲染' if record.get('history') else '设计档案绑定源文件及代表图',
            'generation_route':'native_exact_copy' if native else 'reference_only'}
