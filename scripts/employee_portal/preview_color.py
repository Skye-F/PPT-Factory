"""Classify the visible cover, using the same thumbnail the visitor sees."""
from collections import Counter
import colorsys

from PIL import Image


def swatch(pixel):
    red, green, blue = (value / 255 for value in pixel)
    hue, saturation, light = colorsys.rgb_to_hsv(red, green, blue)
    if light < .18 or light < .27 and saturation < .25:
        return '黑色'
    if saturation < .13:
        return '白色' if light >= .89 else '灰色'
    hue *= 360
    if 20 <= hue < 70 and saturation < .34 and light > .68:
        return '米色'
    if 16 <= hue < 53 and light < .55:
        return '棕色'
    for upper, name in [(17,'红色'), (44,'橙色'), (68,'黄色'), (163,'绿色'),
                        (251,'蓝色'), (296,'紫色'), (347,'粉色'), (361,'红色')]:
        if hue < upper:
            return name


def cover_color(path):
    with Image.open(path) as original:
        width, height = original.size
        # Ignore the outer edge, which often contains a frame from the browser capture.
        core = original.crop((width*.07,height*.07,width*.93,height*.93)).convert('RGB')
        core.thumbnail((112,72))
        counts = Counter(swatch(pixel) for pixel in core.get_flattened_data())
    total = counts.total()
    if not total:
        return None
    if counts['黑色'] > total*.55:
        return '黑色'
    accents = {name: count for name, count in counts.items() if name not in ('白色','灰色','黑色')}
    if accents:
        name = max(accents,key=accents.get)
        if accents[name] >= total*.075:
            return name
    dominant, count = counts.most_common(1)[0]
    return dominant if count >= total*.42 else None


def classify(output, assets):
    for asset in assets:
        if asset['kind'] in ('component','raw_ppt'):
            continue
        if asset['kind'].startswith('official_') and asset.get('preview_origin') != 'original':
            continue
        for variant in asset['variants']:
            if variant['images']:
                variant['preview_color'] = cover_color(output/variant['images'][0])
                if asset['kind'].startswith('official_'):
                    variant['preview_page_colors'] = [variant['preview_color'],
                        *(cover_color(output/path) for path in variant['images'][1:])]
