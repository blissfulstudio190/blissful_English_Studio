import json
import os
import re
import sqlite3
from datetime import datetime
from email.utils import formatdate
from html import escape
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree as ET

from flask import Response, abort, redirect, render_template_string, request, session

import studio_member_sessions as member_sessions
import studio_request_context as context
import studio_settings as settings
import studio_shared_post as shared_post
import studio_site_content as site_content
import studio_teacher_profile as teacher_profile
from studio_assets import startup_shell
from studio_diary_search import search_publications
from studio_diary_community import journal_search_available
from studio_page import select_initial_studio_view
from studio_schedule import hm, weekday_groups, weekly_ranges


# Public, server-rendered search pages. Do not expose staging APIs or reviewer data.
SEO_ENDPOINTS = frozenset(('seo_sitemap','seo_robots','seo_rss','seo_archive','seo_article','seo_about','seo_journal'))
SEO_SITE_NAME = '블리스풀 영어 스튜디오 Blissful English Studio'
# Every name people search for. Keep the preferred spellings first.
SEO_SITE_ALTERNATE_NAMES = ['Blissful English Studio', '블리스풀 영어 스튜디오', '블리스풀 스튜디오',
                            'Blissful Studio', '블리스풀 영어', 'Blissful English']
SEO_TITLE = '영어로 소통하는 즐거움 블리스풀 스튜디오'
SEO_DESCRIPTION = '영등포구청역·방배역 대면 및 화상 영어회화 수업. 억지로 공부하는 영어가 아닌, 즐거운 일상의 대화로 만나는 영어. 편안한 분위기 속에서 자신의 생각과 마음을 자유롭게 표현해 보세요. 맞춤형 1:1 영어회화, 비즈니스 영어, 오픽, 토익스피킹, 영어 원서 읽기.'
SEO_SECTIONS = {'beatitudes':'The Beatitudes'}
SEO_FOOTER = ''
# Public Search Console ownership tag for https://blissful-english-studio.com/
SEO_GOOGLE_VERIFICATION = 'Nf5rUzb3Rac7t0h2aEfGRaODDL8HD_gYQWtvxD6d4Xo'


def seo_origin():
    # Never build canonical URLs from a caller-controlled Host header.
    for value in (settings.BASE_URL,os.environ.get('RENDER_EXTERNAL_URL',''), 'https://blissful-english-studio.com'):
        try:
            u=urlsplit(value.rstrip('/'))
            if u.scheme=='https' and u.hostname and not (u.username or u.password or u.path or u.query or u.fragment):
                return value.rstrip('/')
        except ValueError: pass
    return 'https://blissful-english-studio.com'


def seo_enabled():
    # Ordinary private staging stays private. The existing review landing is already public.
    return settings.PUBLIC or settings.REVIEW_MODE or not settings.STAGING


def seo_business_schema():
    origin=seo_origin(); name='Blissful English Studio'
    org={'@type':'LocalBusiness' if settings.BUSINESS.get('BUSINESS_ADDRESS') else 'Organization', '@id':origin+'/#studio',
         'name':name,'alternateName':list(dict.fromkeys(filter(None,[settings.BUSINESS.get('BUSINESS_NAME'),*SEO_SITE_ALTERNATE_NAMES[1:]]))),
         'url':origin+'/', 'description':SEO_DESCRIPTION, 'image':origin+'/static/top-banner.webp'}
    for key,prop in [('BUSINESS_PHONE','telephone'),('BUSINESS_EMAIL','email')]:
        if settings.BUSINESS.get(key): org[prop]=settings.BUSINESS[key]
    if settings.BUSINESS.get('BUSINESS_ADDRESS'):
        org['address']={'@type':'PostalAddress','streetAddress':settings.BUSINESS['BUSINESS_ADDRESS'],'addressCountry':'KR'}
        # Search engines get the same regular hours as the booking calendar.
        names=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')
        try:
            with context.db() as c: weekly=weekly_ranges(c)
        except sqlite3.Error: weekly=[]
        org['openingHoursSpecification']=[{'@type':'OpeningHoursSpecification','dayOfWeek':[names[day] for day in days],'opens':hm(a),'closes':hm(b)}
            for days,ranges in weekday_groups(weekly) for a,b in ranges]
    return org


def seo_apply_head(page,title,description,path,kind='page',post=None):
    origin=seo_origin(); url=origin+path; e=escape
    page, separator, rest=page.partition('</head>')
    if not separator: raise ValueError('HTML head missing')
    title=' '.join(str(title).split()) or SEO_TITLE
    description=' '.join(str(description).split())[:170] or SEO_DESCRIPTION
    page=re.sub(r'<title\b[^>]*>.*?</title>',lambda _: '<title>'+e(title)+'</title>',page,count=1,flags=re.S|re.I)
    # Only replace tags managed by SEO, not verification, fonts, PWA, scripts, or CSS.
    page=re.sub(r'<meta\b(?=[^>]*\b(?:name|property)\s*=\s*["\'](?:description|robots|og:[^"\']+|twitter:[^"\']+|google-site-verification)["\'])[^>]*>',
        lambda m:m.group(0) if re.search(r'google-site-verification',m.group(0),re.I) and not os.environ.get('GOOGLE_SITE_VERIFICATION','').strip() else '',page,flags=re.I)
    page=re.sub(r'<link\b(?=[^>]*\brel\s*=\s*["\']canonical["\'])[^>]*>','',page,flags=re.I)
    def meta(key,value,property=False): return '<meta '+('property' if property else 'name')+'="'+e(key,quote=True)+'" content="'+e(str(value),quote=True)+'">'
    tags=[meta('description',description),'<link rel="canonical" href="'+e(url,quote=True)+'">',
          meta('robots','index, follow, max-image-preview:large' if seo_enabled() else 'noindex, nofollow'),
          meta('og:type','article' if post else 'website',True),meta('og:site_name',SEO_SITE_NAME,True),
          meta('og:locale','ko_KR',True),meta('og:title',title,True),meta('og:description',description,True),meta('og:url',url,True),
          meta('twitter:card','summary'),meta('twitter:title',title),meta('twitter:description',description)]
    # The banner is representative of the studio, not each independent article.
    slides=(post or {}).get('slides')
    if slides:
        # A shared link shows the post's own first picture.
        cover=origin+'/api/post-slide/'+post['id']+'/'+slides[0]['id']
        tags.extend([meta('og:image',cover,True),meta('og:image:alt',post['title'],True),meta('twitter:image',cover)])
    elif kind in ('home','about','article'):
        tags.extend([meta('og:image',origin+'/static/top-banner.webp',True),meta('og:image:alt','Blissful English Studio 영어회화 스튜디오 배너',True),meta('twitter:image',origin+'/static/top-banner.webp')])
    if kind=='home':
        # The environment token keeps the original address verified; Google allows several tags.
        for token in dict.fromkeys((os.environ.get('GOOGLE_SITE_VERIFICATION','').strip(),SEO_GOOGLE_VERIFICATION)):
            if token and re.fullmatch(r'[A-Za-z0-9_+=/-]{10,256}',token): tags.append(meta('google-site-verification',token))
    graph=[]
    if seo_enabled():
        if kind in ('home','about'):
            graph.append(seo_business_schema())
            graph.append({'@type':'WebSite','@id':origin+'/#website','name':SEO_SITE_NAME,'alternateName':SEO_SITE_ALTERNATE_NAMES,'url':origin+'/','inLanguage':'ko','publisher':{'@id':origin+'/#studio'}})
        entity={'@type':'AboutPage' if kind=='about' else 'CollectionPage' if kind=='archive' else 'WebPage','@id':url+'#page','url':url,'name':title,'description':description,'inLanguage':'ko'}
        graph.append(entity)
        if kind=='about':
            entity['about']=[{'@id':origin+'/#studio'},{'@id':origin+'/public/about#profile'}]
            graph.append({'@type':'Person','@id':origin+'/public/about#profile','url':origin+'/public/about','alumniOf':[{'@type':'CollegeOrUniversity','name':'University of Toronto','alternateName':'토론토대학'},{'@type':'CollegeOrUniversity','name':'University of London','alternateName':'런던대학'}],'hasCredential':{'@type':'EducationalOccupationalCredential','name':'TESOL Certificate'},'knowsAbout':['English Conversation','Business English','OPIc','TOEIC Speaking']})
        if post:
            article={'@type':'Article','@id':url+'#article','mainEntityOfPage':{'@id':url+'#page'},'headline':post['title'],'description':description,'inLanguage':'ko','datePublished':datetime.fromtimestamp(post['created'],settings.KST).isoformat(),'publisher':{'@type':'Organization','name':'Blissful English Studio','url':origin+'/'}}
            if post.get('updated'): article['dateModified']=datetime.fromtimestamp(post['updated'],settings.KST).isoformat()
            if post.get('category'): article['articleSection']=post['category']
            graph.append(article)
        if path!='/':
            crumbs=[('홈',origin+'/')]
            if post:
                section=post['section']; crumbs.append((SEO_SECTIONS[section],origin+'/public/'+section))
            crumbs.append((post['title'] if post else ('About Blissful Studio' if kind=='about' else title.split(' | ')[0]),url))
            graph.append({'@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i,'name':n,'item':u} for i,(n,u) in enumerate(crumbs,1)]})
        tags.append('<script type="application/ld+json">'+site_content.seo_json({'@context':'https://schema.org','@graph':graph})+'</script>')
    return page+'\n'+'\n'.join(tags)+'\n</head>'+rest


def seo_posts(section=None, ident=None):
    # Explicit main DB, never the isolated Toss reviewer DB. Public flags are authoritative.
    result=[]
    with context.db(settings.DB) as c:
        if section in (None,'beatitudes'):
            sql="SELECT id,payload,created FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'"
            args=()
            if ident is not None: sql+=' AND id=?'; args=(ident,)
            for r in c.execute(sql,args):
                try: p=json.loads(r['payload'])
                except (ValueError,TypeError): continue
                if not isinstance(p,dict) or p.get('published') is not True: continue
                result.append(dict(id=r['id'],section='beatitudes',created=r['created'],title=str(p.get('title') or ''),content=str(p.get('content') or ''),category=str(p.get('category') or ''),expression=str(p.get('expression') or ''),url=str(p.get('url') or ''),source=str(p.get('source') or '')))
    return sorted(result,key=lambda p:p['created'],reverse=True)


def seo_path(p): return '/public/'+p['section']+'/'+quote(p['id'],safe='')


def seo_summary(p): return ' '.join((p.get('expression','')+' '+p['content']).split())[:155]


def seo_date(value): return datetime.fromtimestamp(value,settings.KST).date().isoformat()


def seo_shared_rows(section, ident=None):
    rows=[]
    with context.db(settings.DB) as c:
        if section=='student-board':
            sql="SELECT id,title,content,category,pinned,created,updated,visibility,shareable,rich,CASE WHEN author_id IS NULL OR author_id='' THEN 1 ELSE 0 END AS studio_authored, EXISTS(SELECT 1 FROM studio_post_videos WHERE post_id='board:'||board_posts.id) AS studio_video FROM board_posts WHERE visibility='public'"
            if ident is not None: sql+=' AND id=?'
            for r in c.execute(sql, (ident,) if ident is not None else ()):
                rows.append(dict(r,comments=[],scrapped=False,attachment=None,studio_video=bool(r['studio_video'])))
        elif section=='beatitudes':
            sql="SELECT id,payload,created FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'"
            if ident is not None: sql+=' AND id=?'
            for r in c.execute(sql,(ident,) if ident is not None else ()):
                try: p=json.loads(r['payload'])
                except (ValueError,TypeError): continue
                if not isinstance(p,dict) or p.get('published') is not True: continue
                rows.append(dict(id=r['id'],created=r['created'],published=True,comments=[],attachment=None,
                    shareable=p.get('shareable',True),promotion=p.get('promotion',False),cta=p.get('cta',False),cards=p.get('cards',[]),slides=p.get('slides',[]),music=p.get('music'),studio_video=bool(p.get('studio_video')),
                    **{k:str(p.get(k) or '') for k in ('title','content','category','expression','url','source','rich')}))
    return sorted(rows,key=lambda r:(bool(r.get('pinned')),r['created']),reverse=True)


def seo_shared_html(title,description,path,section,ident=None, *, rows=None):
    # Reuse the exact regular site template, including styles, navigation and About tabs.
    # No private API is made public, even while the payment-review site is active.
    if settings.REVIEW_MODE or context.review_request():
        page=site_content.studio_page_with_business()
    else:
        # A shared link gets the site's cached styles and scripts, not a copy of them all (owner report, December 31, 2026).
        role='teacher' if context.auth() else 'member' if session.get('student_id') else 'guest'
        fields=tuple((item['label'],item['value']) for item in site_content.public_business_details())
        page=startup_shell(context.now().date(),fields,role)
    if rows is None:
        rows = [] if section == 'about' else seo_shared_rows(section, ident)
    if ident is not None and not rows: abort(404)
    view={'beatitudes':'dailyBeatitudes','student-board':'board','about':'about'}[section]
    e=escape
    post=dict(rows[0],section=section) if ident is not None else None
    page=seo_apply_head(page,title,description,path,kind='about' if section=='about' else 'article' if post else 'archive',post=post)
    # Server-rendered visible content and crawlable links remain available without JavaScript.
    page=select_initial_studio_view(page,view)
    if section!='about':
        cards=[]
        for r in rows:
            link=e('/public/'+section+'/'+quote(r['id'],safe=''),quote=True)
            cls='daily-post' if section=='beatitudes' else 'board-post'+(' pinned' if r.get('pinned') else '')
            bodycls='daily-text' if section=='beatitudes' else 'board-content'
            text=r['content'] if ident is not None else r['content'][:160]
            cards.append('<article class="'+cls+'"><span class="pill">'+e(r['category'])+'</span><h3><a href="'+link+'">'+e(r['title'])+'</a></h3>'+('<p>'+e(r.get('expression',''))+'</p>' if r.get('expression') else '')+'<div class="'+bodycls+'">'+e(text)+'</div></article>')
        marker='<div class="daily-grid" id="dailyPosts"></div>' if section=='beatitudes' else '<div aria-live="polite" id="boardPosts"></div>'
        page=page.replace(marker,marker[:-6]+(''.join(cards) or '<p>아직 공개 게시글이 없습니다.</p>')+'</div>',1)
    # Data is serialized as inert JSON, escaped against script termination.
    payload=dict(view=view,section=section,post=ident,rows=rows,business=site_content.public_business_details(),review=settings.REVIEW_MODE,
        loginBase='/studio' if settings.REVIEW_MODE else '/',trialEnabled=bool((settings.GUEST_TRIAL_NO_SMS_ENABLED or settings.GUEST_TRIAL_ENABLED) and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE),contact=settings.CONTACT)
    data=json.dumps(payload,ensure_ascii=True).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    page=page.replace('</head>','<script type="application/json" id="publicPageData">'+data+'</script></head>',1)
    if not settings.REVIEW_MODE:
        page=open_shared_post(member_sessions.add_studio_bootstrap(page),post if section=='beatitudes' else None)
    response=Response(page,mimetype='text/html')
    response.vary.add('Cookie')
    return response


def open_shared_post(page, post):
    """Send the opened post's first picture ahead of the rest of the page."""
    if not post: return page
    with context.db(settings.DB) as c: author=teacher_profile.teacher_identity(c)['username']
    return shared_post.first_look(page,post,request.args.get('slide'),author)


def journal_search_enabled():
    # Public learning content may be served by the payment-review landing;
    # personal journals never use that exception.
    return seo_enabled() and journal_search_available()


def journal_search_html(post, path):
    title = post['title'] or 'Daily Beatitude'
    # Standalone, server-rendered text-only view for indexing and search visitors.
    # The ordinary community remains the interactive home of the post.
    page = render_template_string("""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }}</title><link rel="icon" href="/favicon.ico"><link rel="stylesheet" href="/static/fonts/gelasio.css?v=1"><link rel="stylesheet" href="/static/fonts/gowun-dodum.css">
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f7f4;color:#312e35;font:16px/1.7 system-ui,sans-serif}
main,nav{max-width:760px;margin:auto;padding:20px}nav{display:flex;flex-wrap:wrap;gap:16px;align-items:center}
a{color:#594578}article{background:white;border:1px solid #e6e1eb;border-radius:16px;padding:clamp(18px,4vw,36px)}
h1,h2{font-family:'Studio Georgia Latin','Gowun Dodum',sans-serif;font-weight:400;font-synthesis:none}
h1{font-size:clamp(24px,5vw,36px);line-height:1.3;margin:0 0 8px;overflow-wrap:anywhere}
time{color:#6b6571;font-size:14px}.journal-text{white-space:pre-wrap;overflow-wrap:anywhere;font:18px/1.8 Georgia,serif}
</style></head><body><nav aria-label="Studio"><a href="/">Blissful English Studio</a>
<a href="/?page=neighbors">Treedays</a></nav><main><article>
<h1>{{ title }}</h1><time datetime="{{ post.day }}">{{ post.day }}</time>
<p class="journal-text">{{ post.content }}</p></article></main></body></html>""",
        title=title, post=post)
    return seo_apply_head(page, title+' | Favbread | Blissful English Studio',
                          ' '.join(post['content'].split())[:155], path)


def register_routes(app):
    @app.get('/public/about')
    def seo_about():
        if not seo_enabled(): abort(404)
        return seo_shared_html('스튜디오 소개·개인 영어회화 수업 | 블리스풀 스튜디오', '영등포구청역·방배역 대면 및 화상 영어회화 수업. 토론토대학(University of Toronto)·런던대학(University of London) 졸업 및 TESOL 자격 보유. 일상 회화·비즈니스 영어·오픽·토익스피킹 수업 안내.', '/public/about','about')

    @app.get('/public/<section>')
    def seo_archive(section):
        if not seo_enabled(): abort(404)
        if section == 'student-board': return redirect('/?page=neighbors', code=302)
        if section not in SEO_SECTIONS: abort(404)
        name=SEO_SECTIONS[section]
        descriptions={'beatitudes':'일상 영어회화 표현, 비즈니스 영어, 영화 영어, 영어 원서 추천 등 블리스풀 스튜디오의 공개 영어 학습 콘텐츠.'}
        return seo_shared_html(name+' | Blissful English Studio',descriptions[section],'/public/'+section,section)

    @app.get('/public/journal/<key>')
    def seo_journal(key):
        if not journal_search_enabled() or not re.fullmatch(r'[0-9a-f]{64}', key):
            abort(404)
        with context.db(settings.DB) as c:
            rows = search_publications(c, context.now().date().isoformat(), key)
        if not rows:
            abort(404)
        return Response(journal_search_html(rows[0], '/public/journal/'+key), mimetype='text/html')

    @app.get('/public/<section>/<ident>')
    def seo_article(section,ident):
        if not seo_enabled(): abort(404)
        if section == 'student-board': return redirect('/?page=neighbors', code=302)
        if section not in SEO_SECTIONS: abort(404)
        rows = seo_shared_rows(section, ident)
        if not rows: abort(404)
        post = dict(rows[0], section=section)
        return seo_shared_html(post['title'] + ' | ' + SEO_SECTIONS[section] + ' | Blissful English Studio',
                               seo_summary(post), seo_path(post), section, ident, rows=rows)

    @app.get('/sitemap.xml')
    def seo_sitemap():
        if not seo_enabled(): abort(404)
        root=ET.Element('urlset',xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
        def add(path,updated=None):
            item=ET.SubElement(root,'url'); ET.SubElement(item,'loc').text=seo_origin()+path
            if updated is not None: ET.SubElement(item,'lastmod').text=seo_date(updated)
        add('/')
        add('/public/about')
        for section in SEO_SECTIONS: add('/public/'+section)
        for p in seo_posts(): add(seo_path(p),p.get('updated') or p.get('created'))
        if journal_search_enabled():
            with context.db(settings.DB) as c:
                for post in search_publications(c, context.now().date().isoformat()):
                    add('/public/journal/'+post['post_key'])
        return Response(ET.tostring(root,encoding='utf-8',xml_declaration=True),mimetype='application/xml')

    @app.get('/robots.txt')
    def seo_robots():
        if not seo_enabled(): return Response('User-agent: *\nDisallow: /\n',mimetype='text/plain')
        return Response('User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /review\nDisallow: /studio\nDisallow: /payment/\nDisallow: /static/index.html\nSitemap: '+seo_origin()+'/sitemap.xml\n',mimetype='text/plain')

    @app.get('/rss.xml')
    def seo_rss():
        if not seo_enabled(): abort(404)
        root=ET.Element('rss',version='2.0'); channel=ET.SubElement(root,'channel')
        for k,v in [('title','Blissful English Studio · 공개 게시글'),('link',seo_origin()+'/'),('description',SEO_DESCRIPTION),('language','ko')]: ET.SubElement(channel,k).text=v
        for p in seo_posts()[:50]:
            item=ET.SubElement(channel,'item'); url=seo_origin()+seo_path(p)
            for k,v in [('title',p['title']),('link',url),('guid',url),('description',seo_summary(p)),('pubDate',formatdate(p['created'],usegmt=True))]: ET.SubElement(item,k).text=v
        return Response(ET.tostring(root,encoding='utf-8',xml_declaration=True),mimetype='application/rss+xml')
