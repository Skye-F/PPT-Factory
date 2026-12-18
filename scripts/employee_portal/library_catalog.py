"""Expose reviewed original libraries at the individual template level."""
from copy import deepcopy
import hashlib
from pathlib import PurePosixPath
import re
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile


FORGE_STYLES = {
    'academic':'学术严谨','build':'现代几何','chalk':'手绘插画','takram':'简约留白','terminal':'科技数字',
    'corporate':'商务专业','darkneon':'科技数字','isometric':'现代几何','retropixel':'复古怀旧','vaporwave':'复古怀旧',
    'editorial':'杂志叙事','luxury':'典雅精致','risograph':'复古怀旧','bauhaus':'现代几何','bubble':'活泼多彩',
    'memphis':'活泼多彩','organic':'自然有机','pastel':'清新柔和','brockmann':'现代几何','nordic':'简约留白',
    'monochrome':'简约留白','glass':'科技数字','gradient':'现代几何','newspaper':'杂志叙事','blueprint':'科技数字',
}
FORGE_SCENARIOS = [
    ('编程教学课件','教育','培训教学','open-01-academic'),('游戏设计提案','游戏与创意','产品与提案','mirror-product'),
    ('像素艺术作品集','设计创意','作品与案例','open-03-retropixel'),('社团活动策划','活动与传播','活动策划','budget-story'),
    ('项目复盘汇报','企业商务','项目推进','orbit-project'),('学习笔记分享','教育','培训教学','open-01-takram'),
    ('简历与自我介绍','职业发展','个人介绍','open-07-build'),('活动推广方案','活动与传播','营销与发布','open-22-risograph'),
    ('数据仪表盘','企业商务','数据与关系','open-09-gradient'),('创意提案','设计创意','产品与提案','open-10-vaporwave'),
    ('产品发布','科技','营销与发布','mirror-product'),('读书会分享','教育','培训教学','open-12-organic'),
    ('岗位竞聘','职业发展','个人介绍','open-07-build'),('竞赛与项目答辩','学术研究','研究答辩','open-14-corporate'),
    ('课程大纲','教育','培训教学','open-01-academic'),('招聘与雇主介绍','职业发展','经营汇报','open-07-build'),
    ('年度工作复盘','企业商务','经营汇报','open-17-editorial'),('员工培训手册','企业商务','培训教学','workshop-training'),
    ('用户研究报告','科技','研究答辩','evidence-review'),('市场分析','市场营销','研究答辩','open-20-brockmann'),
    ('预算与财务计划','金融与财务','经营汇报','budget-story'),('旅行计划','旅行与生活','活动策划','open-22-risograph'),
    ('开源项目发布','科技','营销与发布','open-01-terminal'),('技术架构评审','科技','专业交流','mirror-product'),
]


def src_path(output, item):
    target = output/item['archive']
    if not target.is_file():
        raise ValueError('Cannot index a missing reviewed original archive')
    return target


def export_forge(output, library, assets):
    variants_by_number = {}
    with ZipFile(src_path(output,library)) as archive:
        for name in archive.namelist():
            match = re.fullmatch(r'(\d{2})-[a-z0-9-]+/(\d{2})__([a-z]+)\.pptx',name)
            if not match:
                continue
            if match[1] != match[2] or not 1 <= int(match[1]) <= len(FORGE_SCENARIOS) or match[3] not in FORGE_STYLES:
                raise ValueError('Unrecognized SlideForge scenario or style')
            number, style = int(match[1]), match[3]
            path = output/'原始模板/SlideForge'/name
            path.parent.mkdir(parents=True,exist_ok=True)
            data = archive.read(name)
            with path.open('xb') as stream:
                stream.write(data)
            if path.read_bytes() != data:
                raise ValueError('Original PPTX changed during copy')
            variants_by_number.setdefault(number,[]).append((style,name,path,hashlib.sha256(data).hexdigest()))
    if len(variants_by_number) != len(FORGE_SCENARIOS) or sum(map(len,variants_by_number.values())) != library['count']:
        raise ValueError('SlideForge browsable entries differ from the reviewed archive')
    by_id = {asset['id']:asset for asset in assets}
    cards = []
    for number, variants in sorted(variants_by_number.items()):
        name, industry, scenario, sample_id = FORGE_SCENARIOS[number-1]
        sample = by_id[sample_id]
        group_folder = variants[0][1].split('/')[0]
        styles = sorted({FORGE_STYLES[item[0]] for item in variants})
        card = {'id':f'forge-collection-{number:02}', 'name':name, 'kind':'raw_ppt', 'provider':'SlideForge',
                'description':f'{len(variants)} 个源版本 · 示例来自「{sample["name"]}」',
                'styles':styles,'industries':[industry],'scenarios':[scenario],'total_pages':None,
                'license':library['license'],'attribution':library['attribution'],
                'source_url':library['source_url']+f'/tree/{library["commit"]}/templates/{quote(group_folder)}',
                'status':'原始库文件 · 尚未逐套适配','variants':[],'variant_kind':'style_and_color'}
        for style, _, path, digest in variants:
            preview = sample['variants'][0]
            card['variants'].append({'id':style,'label':f'{FORGE_STYLES[style]} · {style}','style_group':FORGE_STYLES[style],
                                     'color':None,'file':path.relative_to(output).as_posix(),'source_sha256':digest,
                                     'images':preview['images'][:3],
                                     'page_labels':[f'同类案例 · {label}' for label in preview['page_labels'][:3]]})
        cards.append(card)
    return cards


def export_html(output, library, assets):
    by_slug = {asset['id'][5:]:asset for asset in assets if asset['id'].startswith('html-')}
    found = set()
    with ZipFile(src_path(output,library)) as archive:
        for name in archive.namelist():
            if not name.endswith('/template.html'):
                continue
            slug = PurePosixPath(name).parent.as_posix()
            if slug in found or not re.fullmatch(r'[a-z0-9-]+',slug) or slug not in by_slug:
                raise ValueError('Unrecognized or duplicated Beautiful HTML template')
            found.add(slug)
            out = output/'原始模板/BeautifulHTML'/f'{slug}.zip'
            out.parent.mkdir(parents=True,exist_ok=True)
            with ZipFile(out,'x',ZIP_DEFLATED) as bundle:
                for member in archive.namelist():
                    if member.startswith(slug+'/') and not member.endswith('/'):
                        bundle.writestr(member,archive.read(member))
                for notice in ('LICENSE.txt','使用边界.txt'):
                    bundle.writestr(notice,archive.read(notice))
            asset = by_slug[slug]
            asset['provider'] = 'Beautiful HTML'
            asset['original_archive'] = out.relative_to(output).as_posix()
    if len(found) != library['count']:
        raise ValueError('Beautiful HTML archive count differs from catalogue')


def expand(output, libraries, assets):
    by_id = {library['id']:library for library in libraries}
    export_html(output,by_id['beautiful-html'],assets)
    return export_forge(output,by_id['slide-forge'],assets)
