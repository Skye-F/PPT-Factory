"""Resolve semantic colours without treating the example palette as a fixed brand."""
import re

ROLES={'ink','knowledge','execution','notice','surface','paper'}


def luminance(color):
    values=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
    return sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))


def contrast(a,b):
    high,low=sorted([luminance(a),luminance(b)],reverse=True)
    return (high+.05)/(low+.05)


def blend(a,b,weight):
    return '#'+''.join(f'{round(int(a[i:i+2],16)*weight+int(b[i:i+2],16)*(1-weight)):02X}' for i in (1,3,5))


def resolve(fallback,template=None,deck=None,override=None):
    colors={};sources={}
    for source,mapping in [('fallback_example',fallback),('template_mapping',template),('deck_palette',deck),('explicit_override',override)]:
        if mapping is None:continue
        if not isinstance(mapping,dict) or set(mapping)-ROLES:raise ValueError('Unknown palette roles')
        for role,value in mapping.items():
            if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):raise ValueError('Use six-digit hex colours')
            colors[role]=value.upper();sources[role]=source
    if set(colors)!=ROLES:raise ValueError('Palette needs all semantic roles')
    if contrast(colors['ink'],colors['paper'])<4.5:raise ValueError('Text and background contrast is insufficient; review the palette')
    if contrast(colors['ink'],colors['surface'])<4.5:
        if sources['surface']!='fallback_example':raise ValueError('Surface and text colours also need sufficient contrast')
        colors['surface']=colors['paper'];sources['surface']='derived_from_selected_background'
    variables=dict(colors)
    muted=blend(colors['ink'],colors['paper'],.8)
    variables['muted']=muted if min(contrast(muted,colors[s]) for s in ['paper','surface'])>=4.5 else colors['ink']
    variables['border']=blend(colors['ink'],colors['paper'],.22)
    # Preserve brand accents as fills; use readable text/connector colours separately.
    for role in ['knowledge','execution','notice']:
        variables[role+'-text']=colors[role] if min(contrast(colors[role],colors[s]) for s in ['paper','surface'])>=4.5 else colors['ink']
        variables[role+'-stroke']=colors[role] if min(contrast(colors[role],colors[s]) for s in ['paper','surface'])>=3 else colors['ink']
    return {'colors':colors,'css_variables':variables,'sources':sources,
            'policy':'explicit override > established deck palette > template mapping > example fallback',
            'template_extraction':'not_performed_here; template input is a reviewed semantic mapping',
            'readability_policy':'derived text/muted >=4.5 and connectors >=3 on both paper and surface; original brand fills retained'}
