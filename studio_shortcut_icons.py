import os
import tempfile
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image
from flask import Response, abort, request, send_from_directory

import studio_settings as settings
from studio_request_context import error
from studio_web import app


# Reuse the exact studio wordmark from the local banner, without remote assets.
@lru_cache(maxsize=1)
def studio_wordmark_image():
    with Image.open(Path(app.static_folder)/'top-banner.webp') as banner:
        w,h=banner.size
        logo=banner.crop((round(w*.386),round(h*.012),round(w*.617),round(h*.89))).convert('RGBA')
    # Remove the pale banner background while retaining the original purple,
    # lavender and golden artwork. The square itself uses studio ivory.
    pixels=[]
    for r,g,b,a in logo.getdata():
        chroma=max(r,g,b)-min(r,g,b)
        opacity=max(0,min(255,max((chroma-23)*6,(220-max(r,g,b))*6)))
        pixels.append((r,g,b,opacity))
    logo.putdata(pixels)
    bounds=logo.getbbox()
    if bounds: logo=logo.crop(bounds)
    return logo


def resized_wordmark(width):
    logo=studio_wordmark_image()
    height=max(1,round(logo.height*width/logo.width))
    return logo.resize((width,height),Image.Resampling.LANCZOS)


@lru_cache(maxsize=1)
def studio_footer_wordmark_png():
    out=BytesIO()
    resized_wordmark(480).save(out,format='PNG',optimize=True)
    return out.getvalue()


@lru_cache(maxsize=1)
def studio_footer_wordmark_webp():
    out = BytesIO()
    resized_wordmark(360).save(out, format='WEBP', method=6, quality=88)
    return out.getvalue()


@lru_cache(maxsize=4)
def studio_shortcut_png(size,maskable=False):
    logo=studio_wordmark_image()
    canvas=Image.new('RGBA',(size,size),'#faf7ed')
    width=round(size*(.75 if maskable else .90))
    height=max(1,round(logo.height*width/logo.width))
    logo=logo.resize((width,height),Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo,((size-width)//2,(size-height)//2))
    out=BytesIO()
    canvas.convert('RGB').save(out,format='PNG',optimize=True)
    return out.getvalue()


# Versioned, ordinary PNG files for browsers that discover icons without JS.
SHORTCUT_ICON_VARIANTS={'180':(180,False),'192':(192,False),'512':(512,False),'512-maskable':(512,True)}


def prepare_studio_shortcut_icons():
    folder=Path(app.static_folder)
    for variant,dimensions in SHORTCUT_ICON_VARIANTS.items():
        target=folder/f'blissful-home-v3-{variant}.png'
        temp=None
        try:
            data=studio_shortcut_png(*dimensions)
            if target.is_file() and target.read_bytes()==data: continue
            with tempfile.NamedTemporaryFile(dir=folder,prefix='.shortcut-',suffix='.tmp',delete=False) as handle:
                temp=Path(handle.name)
                handle.write(data)
            os.chmod(temp,0o644)
            os.replace(temp,target)
        except Exception:
            app.logger.warning('Could not prepare shortcut icon %s; serving directly instead.',variant)
        finally:
            if temp is not None: temp.unlink(missing_ok=True)


def studio_shortcut_icon(variant):
    if variant not in SHORTCUT_ICON_VARIANTS: abort(404)
    filename=f'blissful-home-v3-{variant}.png'
    if (Path(app.static_folder)/filename).is_file():
        return send_from_directory(app.static_folder,filename,mimetype='image/png')
    try:
        return Response(studio_shortcut_png(*SHORTCUT_ICON_VARIANTS[variant]),mimetype='image/png')
    except Exception:
        # Retain a recognizable icon even on a damaged or incomplete deployment.
        return send_from_directory(app.static_folder,'blissful-icon-512.png' if variant.startswith('512') else 'blissful-icon-192.png',mimetype='image/png')


def draw_studio_leaf_mark(draw, side, ink):
    """Shared three-leaf geometry for the favicon and notification badge."""
    scale=side/24
    width=round(1.8*scale)
    radius=width/2
    def cubic(p0,p1,p2,p3):
        return [tuple((1-t)**3*p0[j]+3*(1-t)**2*t*p1[j]+3*(1-t)*t*t*p2[j]+t**3*p3[j] for j in (0,1))
                for t in (i/48 for i in range(49))]
    def stroke(points):
        points=[(round(x*scale),round(y*scale)) for x,y in points]
        draw.line(points,fill=ink,width=width,joint='curve')
        for x,y in (points[0],points[-1]):
            draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=ink)
    stroke([(12,21),(12,12)])
    stroke(cubic((12,16),(6,16),(3,12),(3,7))+cubic((3,7),(8,7),(12,10),(12,16))[1:])
    stroke(cubic((12,12),(12,7),(15,3),(20,3))+cubic((20,3),(20,8),(17,12),(12,12))[1:])
    stroke(cubic((12,19),(12,15),(15,12),(20,12))+cubic((20,12),(20,16),(17,19),(12,19))[1:])


@lru_cache(maxsize=1)
def studio_push_badge_png():
    """Android Web Push masks the alpha channel: only the leaf strokes are opaque."""
    from PIL import ImageDraw
    side=768
    mask=Image.new('L',(side,side),0)
    draw_studio_leaf_mark(ImageDraw.Draw(mask),side,255)
    badge=Image.new('RGBA',(96,96),(255,255,255,0))
    badge.putalpha(mask.resize(badge.size,Image.Resampling.LANCZOS))
    out=BytesIO()
    badge.save(out,format='PNG',optimize=True)
    return out.getvalue()


@lru_cache(maxsize=2)
def studio_favicon_bytes(png):
    """Lavender browser icon matching the three-leaf Studio introduction symbol."""
    from PIL import ImageDraw
    side=768
    image=Image.new('RGB',(side,side),'#eee6f5')
    draw_studio_leaf_mark(ImageDraw.Draw(image),side,'#684687')
    icon=image.resize((192,192),Image.Resampling.LANCZOS)
    out=BytesIO()
    if png:
        icon.save(out,format='PNG',optimize=True)
    else:
        icon.save(out,format='ICO',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(192,192)])
    return out.getvalue()


def register_routes(app):
    @app.get('/blissful-footer-wordmark.webp')
    def studio_footer_wordmark_mobile():
        return Response(studio_footer_wordmark_webp(), mimetype='image/webp')

    @app.get('/blissful-footer-wordmark.png')
    def studio_footer_wordmark():
        return Response(studio_footer_wordmark_png(),mimetype='image/png')

    app.get('/blissful-studio-icon-<variant>.png')(app.get('/studio-shortcut-icon/<variant>.png')(app.get('/static/blissful-home-v3-<variant>.png')(studio_shortcut_icon)))

    @app.get('/apple-touch-icon.png')
    @app.get('/apple-touch-icon-precomposed.png')
    def studio_apple_touch_icon():
        return studio_shortcut_icon('180')

    @app.get('/favicon.ico')
    @app.get('/blissful-bookmark-icon.png')
    def studio_favicon():
        png=request.path.endswith('.png')
        return Response(studio_favicon_bytes(png),mimetype='image/png' if png else 'image/x-icon')

    @app.get('/blissful-push-badge.png')
    def studio_push_badge():
        return Response(studio_push_badge_png(),mimetype='image/png')

    @app.get('/blissful-studio.webmanifest')
    @app.get('/manifest.webmanifest')
    def pwa_manifest():
        if settings.REVIEW_MODE and request.path!='/blissful-studio.webmanifest': return error('Not found.',404)
        return send_from_directory(app.static_folder,'manifest.webmanifest',mimetype='application/manifest+json')

    @app.get('/service-worker.js')
    def pwa_worker():
        if settings.REVIEW_MODE: return error('Not found.',404)
        response=send_from_directory(app.static_folder,'service-worker.js',mimetype='application/javascript')
        response.headers['Service-Worker-Allowed']='/'
        return response
