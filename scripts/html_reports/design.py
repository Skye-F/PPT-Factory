"""Explicit palette profiles, template colors and readable derived foregrounds."""
import re

PALETTES = {
    'ocean-copper': {'label':'海岚铜橙','primary':'#14364B','accent':'#C47C42','series':['#286F98','#C47C42','#477F70','#836B9A']},
    'forest-sand': {'label':'松绿砂金','primary':'#173F38','accent':'#AA7338','series':['#2C7568','#AA7338','#5C7699','#935F76']},
    'ink-vermilion': {'label':'墨灰朱砂','primary':'#272D39','accent':'#B64B39','series':['#46566E','#B64B39','#377C78','#94703B']},
}

def rgb(value):
    if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):
        raise ValueError('Colors require exact six-digit #RRGGBB')
    return tuple(int(value[i:i+2],16) for i in (1,3,5))

def mix(a,b,weight):
    return '#'+''.join(f'{round(x*(1-weight)+y*weight):02X}' for x,y in zip(rgb(a),rgb(b)))

def luminance(value):
    values=[v/255 for v in rgb(value)]
    values=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
    return sum(x*w for x,w in zip(values,(.2126,.7152,.0722)))

def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

def foreground(background):
    return max(('#FFFFFF','#000000'),key=lambda c:contrast(c,background))

def text_color(color,background):
    for i in range(21):
        candidate=mix(color,'#000000',i/20)
        if contrast(candidate,background)>=4.5:return candidate
    return '#14212B'

def resolve(profile=None):
    profile={} if profile is None else profile
    if not isinstance(profile,dict) or set(profile)-{'palette','brand','look','colors'}:
        raise ValueError('Design supports only palette, brand, look and explicit custom colors; do not discard confirmed fields')
    name=profile.get('palette','ocean-copper')
    if name=='custom':
        colors=profile.get('colors')
        if not isinstance(colors,dict) or set(colors)!={'primary','accent','series'}:
            raise ValueError('Custom template palette requires primary, accent and series')
        label='自定义模板色调'
    elif isinstance(name,str) and name in PALETTES:
        if 'colors' in profile:raise ValueError('Use palette=custom for explicit template colors')
        colors=PALETTES[name];label=colors['label']
    else:raise ValueError('Unknown palette; use a listed palette or explicit custom colors')
    rgb(colors['primary']);rgb(colors['accent'])
    if (not isinstance(colors['series'],list) or not 2<=len(colors['series'])<=4
            or any(not isinstance(c,str) for c in colors['series'])):
        raise ValueError('Provide two to four explicit series colors')
    for c in colors['series']:rgb(c)
    if len({c.upper() for c in colors['series']})!=len(colors['series']):
        raise ValueError('Series colors must be distinct')
    brand=profile.get('brand','PF Insights');look=profile.get('look','navy')
    if (not isinstance(brand,str) or not brand.strip() or len(brand)>36 or any(ord(c)<32 for c in brand)):
        raise ValueError('Brand requires one plain-text name of at most36 characters')
    if look not in ('navy','editorial'):raise ValueError('Unknown cover layout')
    primary=colors['primary'].upper();accent=colors['accent'].upper()
    on=foreground(primary);paper=mix(primary,'#FFFFFF',.97)
    secondary=on
    for weight in (.20,.15,.10,.05,0):
        candidate=mix(on,primary,weight)
        if contrast(candidate,primary)>=4.5:secondary=candidate;break
    muted=text_color('#637583',paper);ink=text_color(mix(primary,'#000000',.4),paper)
    series=[c.upper() for c in colors['series']]
    while len(series)<4:series.append(PALETTES['ocean-copper']['series'][len(series)].upper())
    return {'palette':name,'label':label,'brand':brand.strip(),'look':look,
            'colors':{'primary':primary,'accent':accent,'series':series,'on_primary':on,
                      'on_primary_muted':secondary,'ink':ink,'muted':muted,'paper':paper,
                      'line':mix(primary,'#FFFFFF',.85),'accent_text':text_color(accent,paper)},
            'contrast':{'primary_text':round(contrast(on,primary),3),'primary_secondary':round(contrast(secondary,primary),3),'body':round(contrast(ink,paper),3),
                        'muted_text':round(contrast(muted,paper),3),'accent_text':round(contrast(text_color(accent,paper),paper),3)}}

def recolor(text,theme):
    c=theme['colors'];mapping={}
    groups=[
        ('primary',['#112f43','#102d43','#122f43','#15364b','#15374c','#173e57','#1c3e54','#102c40','#152f42','#0b2030']),
        ('ink',['#18364b','#1a354b','#254a65','#1e4967','#235573','#244c65']),
        ('accent',['#d4813f','#d48c48','#c47c42','#bb8247','#b87e48','#a56c32']),
        ('accent_text',['#97713f','#8b704f','#846845','#8c724f','#a57545','#9c7144']),
        ('muted',['#657482','#627584','#738391','#617888','#778894','#6d7e89','#6e7d88','#617a8b','#667d8b','#617988']),
        ('paper',['#f6f5f0','#f0f3f6','#f4f3ef']),
        ('line',['#dce2e6','#dce2e8','#dce4e9','#dce1e4','#dce3e7','#cbd8e1','#cfd8df']),
    ]
    for role,colors in groups:
        for color in colors:mapping[color]=c[role]
    mapping.update({'#32749b':c['series'][0],'#3677a0':c['series'][0],
                    '#286f98':c['series'][0],'#e4aa6b':mix(c['accent'],'#FFFFFF',.22),'#e3b27c':mix(c['accent'],'#FFFFFF',.3)})
    return re.sub(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?(?![0-9a-fA-F])',
                  lambda m:mapping.get(m[0][:7].lower(),m[0][:7])+m[0][7:],text)

def css(theme):
    c=theme['colors']
    variables=';'.join('--'+k.replace('_','-')+':'+v for k,v in c.items() if isinstance(v,str))
    variables+=';'+';'.join('--series-'+str(i)+':'+color for i,color in enumerate(c['series']))
    return ':root{'+variables+'}\n'+'''
.analysis-title,.rich-report-hero,.insights,.cover-slide,.closing-slide{color:var(--on-primary)}
.analysis-title .eyebrow,.analysis-title p,.mini-label,.brief-stamp span,.brief-stamp strong,
.rich-report-hero .eyebrow,.rich-report-hero .standfirst,.rich-report-hero .caption,.rich-report-hero .hero-caption,
.spread-label,.insights .insight p,.insight-kicker,.insights .ring-center span,.cover-slide .lead,
.cover-slide .slide-eyebrow,.cover-art .caption,.art-caption,.closing-slide .lead,.closing-path,
.cover-slide .slide-foot,.closing-slide .slide-foot{color:var(--on-primary-muted)}
.reading #regions{color:var(--on-primary)}.reading #regions p,.reading #regions .caption,.report-donut .ring-center span,
.report-donut .ring-legend small,.reading #regions .legend{color:var(--on-primary-muted)}
.analysis-title{box-shadow:0 12px 32px #18364b0c}.chart-panel,.visual-exhibit,.details-panel{box-shadow:0 3px 16px #18364b04}
.chart-point{cursor:pointer}.chart-point:hover circle,.chart-point:focus-visible circle{stroke-width:5;filter:drop-shadow(0 1px 3px #18364b44)}
.target-matrix td{transition:box-shadow .18s,transform .18s}.target-matrix td:hover{box-shadow:inset 0 0 0 2px #56758688}
.details-panel table tbody tr:hover{background:#e9eff3}.topbar nav a{transition:color .18s}.summary-track span{box-shadow:inset 0 1px 0 #ffffff44}
.chart-panel h2,.visual-exhibit h2{letter-spacing:-.5px}.target-matrix td small{font-size:11px}.exhibit-note{font-size:11px!important}
.brief-art .summary-track{background:#ffffff0b}.brief-art{border-color:#ffffff2c}
.summary-track span{background:var(--series-0)}.summary-column:last-child .summary-track span{background:var(--accent)}
.brand{max-width:100%;overflow-wrap:anywhere;white-space:normal}.topbar .brand{max-width:320px}
body[data-kind=deck] .topbar{background:var(--primary);color:var(--on-primary)}
body[data-kind=deck] .topbar .brand,body[data-kind=deck] .topbar nav a,
body[data-kind=deck] .topbar button,.deck-controls,.deck-controls button,.deck-controls a{color:var(--on-primary)!important}
.deck-controls{background:var(--primary)}.overview button{color:var(--ink);background:var(--paper)}
body[data-look=editorial] .cover-slide,body[data-look=editorial] .cover-art{color:var(--ink)}
body[data-look=editorial] .cover-slide{background:var(--paper)}
body[data-look=editorial] .cover-art{border-top-color:var(--accent)}
body[data-look=editorial] .cover-number{color:var(--ink)}
body[data-look=editorial] .closing-slide{background:var(--primary)}
body[data-look=editorial] .cover-slide .slide-foot,body[data-look=editorial] .cover-slide .lead,
body[data-look=editorial] .cover-slide .slide-eyebrow,body[data-look=editorial] .cover-art .caption,
body[data-look=editorial] .art-caption{color:var(--muted)}
@media(max-width:700px){.topbar .brand{max-width:230px}.target-matrix td small{font-size:10px}.topbar nav{flex-wrap:wrap}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation:none!important}}
'''
