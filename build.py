#!/usr/bin/env python3
"""Builds index.html from apps.json and each app's GitHub releases.

Run:  python3 build.py --local-shots shots
      Uses the GitHub API (set GITHUB_TOKEN to avoid rate limits) and saves small copies of each
      app's screenshots in shots/, so the page loads quickly on a phone. Needs Pillow.
      Add --cache DIR to read DIR/<repo>.rel.json instead of the API, for testing.
"""
import argparse, datetime, html, io, json, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = 'https://api.github.com'
SHOTS_PER_APP = 4


def get_json(url):
    req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'apps-site-build'})
    tok = os.environ.get('GITHUB_TOKEN')
    if tok:
        req.add_header('Authorization', 'Bearer ' + tok)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


class Releases:
    def __init__(self, owner, cache=None):
        self.owner, self.cache, self.seen = owner, cache, {}

    def list(self, repo):
        if repo not in self.seen:
            if self.cache:
                self.seen[repo] = json.load(open(os.path.join(self.cache, repo + '.rel.json')))
            else:
                self.seen[repo] = get_json(f'{API}/repos/{self.owner}/{repo}/releases?per_page=100')
        return [r for r in self.seen[repo] if not r.get('draft')]

    def find(self, app):
        rels = self.list(app['repo'])
        if 'tag' in app:
            rels = [r for r in rels if r['tag_name'] == app['tag']]
        elif 'tagPrefix' in app:
            rels = [r for r in rels if r['tag_name'].startswith(app['tagPrefix'])]
        elif app.get('latest'):
            rels = [r for r in rels if not r.get('prerelease')]
        rels.sort(key=lambda r: r.get('published_at') or '', reverse=True)
        return rels[0] if rels else None


def natural(name):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', name.lower())]


def pick_apk(app, rel):
    apks = [a for a in rel['assets'] if a['name'].endswith('.apk')]
    if 'apk' in app:
        return next((a for a in apks if a['name'] == app['apk']), None)
    pat = re.compile(app['apkPattern'])
    hits = [a for a in apks if pat.fullmatch(a['name'])]
    return max(hits, key=lambda a: natural(a['name']), default=None)


def version_label(app, rel, apk):
    m = re.search(r'\(build (\d+)\)', rel.get('name') or '')
    if app.get('channel') == 'test':
        n = m.group(1) if m else (re.findall(r'\d+', apk['name']) or [''])[-1]
        return f'Test build {n}'.strip()
    if m:
        return f'Build {m.group(1)}'
    v = re.search(r'(\d+(?:\.\d+)+)', rel['tag_name'])
    return f'Version {v.group(1)}' if v else rel['tag_name']


def nice_date(iso):
    d = datetime.datetime.strptime(iso[:10], '%Y-%m-%d')
    return f'{d.day} {d:%b %Y}'


def mb(n):
    return f'{n / 1048576:.0f} MB' if n >= 10 * 1048576 else f'{n / 1048576:.1f} MB'


def save_shot(url, path):
    from PIL import Image
    req = urllib.request.Request(url, headers={'User-Agent': 'apps-site-build'})
    with urllib.request.urlopen(req, timeout=60) as r:
        im = Image.open(io.BytesIO(r.read())).convert('RGB')
    im.thumbnail((360, 800))
    im.save(path, 'JPEG', quality=78)


e = html.escape


def row(app, info, fresh):
    name = e(app['name'])
    local = f'<span class="ta" lang="ta">{e(app["local"])}</span>' if app.get('local') else ''
    flags = ''
    if app.get('channel') == 'test':
        flags += '<span class="flag test">Test build</span>'
    if info and info['date_iso'][:10] >= fresh:
        flags += '<span class="flag new">New this week</span>'
    if info:
        meta = f'<span>{e(info["version"])}</span><span>Updated {e(info["date"])}</span>'
        btn = (f'<a class="get" href="{e(info["url"])}" aria-label="Download {name}, {e(info["size"])}">'
               f'<span>Download</span><small>{e(info["size"])}</small></a>')
    else:
        meta, btn = '<span>No download right now</span>', ''
    hl = ''.join(f'<li>{e(h)}</li>' for h in app.get('highlights', []))
    shots = ''
    if info and info['shots']:
        shots = '<div class="shots">' + ''.join(
            f'<img src="{e(s)}" alt="{name}, screen {i + 1}" loading="lazy" width="200" height="433">'
            for i, s in enumerate(info['shots'])) + '</div>'
    note = f'<p class="note">{e(app["note"])}</p>' if app.get('note') else ''
    code = app.get('code') or f'https://github.com/{OWNER}/{app["sources"][0]["repo"]}'
    links = f'<a href="{e(code)}">Source code</a>'
    if info:
        links += f'<a href="{e(info["page"])}">Release notes</a>'
    if app.get('also'):
        links += f'<a href="{e(app["also"]["url"])}">{e(app["also"]["label"])}</a>'
    return f'''
<article class="app" id="{e(app['id'])}">
 <img class="icon" src="icons/{e(app['id'])}.svg" alt="" width="64" height="64">
 <div class="head">
  <h3>{name}{local}</h3>
  <p class="line">{e(app['tagline'])}</p>
  <p class="meta">{meta}{flags}</p>
 </div>
 {btn}
 <details>
  <summary>Screens and details</summary>
  <div class="more">
   {shots}
   <div class="text">
    <p>{e(app.get('about', ''))}</p>
    {f'<ul>{hl}</ul>' if hl else ''}
    {note}
    <p class="links">{links}</p>
   </div>
  </div>
 </details>
</article>'''


def main():
    global OWNER
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache')
    ap.add_argument('--local-shots')
    args = ap.parse_args()
    cat = json.load(open(os.path.join(HERE, 'apps.json'), encoding='utf-8'))
    OWNER = cat['owner']
    rel = Releases(OWNER, args.cache)
    infos, missing = {}, []
    for app in cat['apps']:
        # An app can be built in more than one repo; link whichever build is newest.
        r = apk = src = None
        for s in app['sources']:
            try:
                sr = rel.find(s)
                sa = sr and pick_apk(s, sr)
            except Exception as ex:
                print(f'warning: {app["id"]} in {s["repo"]}: {ex}', file=sys.stderr)
                continue
            if sa and (not apk or sa['updated_at'] > apk['updated_at']):
                r, apk, src = sr, sa, s
        if not apk:
            missing.append(app['id'])
            infos[app['id']] = None
            continue
        pngs = sorted((a for a in r['assets'] if a['name'].lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))),
                      key=lambda a: natural(a['name']))
        # Lead with screens that show the app in use, not set-up or empty screens.
        setup = re.compile(r'welcome|empty|permission|onboard|allow|downloading|installed|disclaimer', re.I)
        pngs = ([a for a in pngs if not setup.search(a['name'])] + [a for a in pngs if setup.search(a['name'])])[:SHOTS_PER_APP]
        shots = [a['browser_download_url'] for a in pngs]
        if args.local_shots:
            os.makedirs(args.local_shots, exist_ok=True)
            local = []
            for a in pngs:
                # Named after the release file, so a new build's screenshots replace the old ones.
                p = os.path.join(args.local_shots, f'{app["id"]}-{a["id"]}.jpg')
                try:
                    if not os.path.exists(p):
                        save_shot(a['browser_download_url'], p)
                    local.append(os.path.relpath(p, HERE))
                except Exception as ex:
                    print(f'warning: screenshot {a["name"]}: {ex}', file=sys.stderr)
            shots = local
        infos[app['id']] = dict(url=apk['browser_download_url'], size=mb(apk['size']),
                                date=nice_date(apk.get('updated_at') or r['published_at']),
                                version=version_label(app, r, apk), page=r['html_url'], repo=src['repo'], shots=shots,
                                date_iso=(apk.get('updated_at') or r['published_at']))
    tpl = open(os.path.join(HERE, 'template.html'), encoding='utf-8').read()
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    checked = f'{now.day} {now:%b %Y}, {now:%I:%M %p}'.replace(', 0', ', ') + ' India time'
    fresh = (now - datetime.timedelta(days=7)).strftime('%Y-%m-%d')
    live = [a for a in cat['apps'] if infos[a['id']]]
    groups, index = [], []
    for g in cat['groups']:
        apps = [a for a in cat['apps'] if a['group'] == g['id']]
        index.append(f'<a href="#{g["id"]}">{e(g["title"])}<span>{len(apps)}</span></a>')
        groups.append(f'''<section class="group" id="{g["id"]}" aria-labelledby="{g["id"]}-h">
 <header class="side"><h2 id="{g["id"]}-h">{e(g["title"])}</h2><p>{e(g["blurb"])}</p><span class="count">{len(apps)} apps</span></header>
 <div class="list">{''.join(row(a, infos[a['id']], fresh) for a in apps)}</div>
</section>''')
    phones = []
    for app_id, k in cat.get('hero', []):
        i = infos.get(app_id)
        if i and len(i['shots']) > k:
            name = next(a['name'] for a in cat['apps'] if a['id'] == app_id)
            phones.append(f'<a class="phone" href="#{e(app_id)}"><img src="{e(i["shots"][k])}" alt="{e(name)}" width="200" height="433"><span>{e(name)}</span></a>')
    fresh_count = sum(1 for a in live if infos[a['id']]['date_iso'][:10] >= fresh)
    web = ''.join(f'<a href="{e(u)}">{e(n)}</a>' for n, u in cat.get('webApps', []))
    out = (tpl.replace('{{count}}', str(len(live)))
              .replace('{{fresh}}', str(fresh_count))
              .replace('{{phones}}', '\n'.join(phones))
              .replace('{{index}}', '\n'.join(index))
              .replace('{{groups}}', '\n'.join(groups))
              .replace('{{web}}', web)
              .replace('{{owner}}', OWNER)
              .replace('{{checked}}', checked))
    open(os.path.join(HERE, 'index.html'), 'w', encoding='utf-8').write(out)
    if args.local_shots and not missing:  # tidy screenshots that no build uses any more
        used = {os.path.basename(p) for i in infos.values() if i for p in i['shots']}
        for f in os.listdir(args.local_shots):
            if f.endswith('.jpg') and f not in used:
                os.remove(os.path.join(args.local_shots, f))
    print(f'{len(live)} apps with a download; missing: {", ".join(missing) or "none"}')


if __name__ == '__main__':
    main()
