#!/usr/bin/env python3
"""Post the xr-02 pack as quotes on X via cookie session (Firefox, Playwright).

Usage:
  PLAYWRIGHT_BROWSERS_PATH=~/.cache/ms-playwright \
  /opt/lightclaw-python/bin/python3 xpost.py --check
  ... xpost.py --post            # posts every pack not yet posted
Cookies come from env X_AUTH_TOKEN / X_CT0 or ~/xr-entry/.xcookies.json (600).
Never prints cookie values.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PACKS = HERE / 'packs.json'
POSTED = HERE / 'posted.json'
POSTS_JSON = HERE / 'POSTS.json'
COOKIE_FILE = HERE / '.xcookies.json'


def load_cookies():
    at, ct = os.environ.get('X_AUTH_TOKEN'), os.environ.get('X_CT0')
    if not (at and ct) and COOKIE_FILE.exists():
        d = json.loads(COOKIE_FILE.read_text())
        at, ct = d.get('auth_token'), d.get('ct0')
    if not (at and ct):
        sys.exit('no cookies: set X_AUTH_TOKEN / X_CT0 or write ' + str(COOKIE_FILE))
    return at, ct


def browser_ctx(p, at, ct):
    b = p.firefox.launch(headless=True)
    ctx = b.new_context(
        viewport={'width': 1280, 'height': 900},
        locale='en-US',
        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0',
    )
    cookies = []
    for name, value in (('auth_token', at), ('ct0', ct)):
        cookies.append({'name': name, 'value': value, 'domain': '.x.com',
                        'path': '/', 'httpOnly': name == 'auth_token', 'secure': True})
    ctx.add_cookies(cookies)
    return b, ctx


def check(ctx):
    pg = ctx.new_page()
    pg.goto('https://x.com/home', wait_until='domcontentloaded')
    time.sleep(4)
    ok = pg.locator('[data-testid="AppTabBar_Profile_Link"]').count() > 0
    handle = None
    if ok:
        try:
            handle = pg.locator('[data-testid="SideNav_AccountSwitcher_Button"]').inner_text().split('\n')[1].strip()
        except Exception:
            handle = 'unknown'
    body = '' if ok else pg.locator('body').inner_text()[:200]
    return ok, handle, body, pg


def post_one(pg, text, tie_url):
    pg.goto('https://x.com/compose/post', wait_until='domcontentloaded')
    pg.wait_for_selector('[data-testid="tweetTextarea_0"]', timeout=45000)
    box = pg.locator('[data-testid="tweetTextarea_0"]')
    box.click()
    time.sleep(0.6)
    payload = text + '\n\n' + tie_url
    pg.keyboard.insert_text(payload)
    time.sleep(1.5)
    with pg.expect_response(lambda r: 'CreateTweet' in r.url and r.request.method == 'POST', timeout=60000) as resp:
        btn = pg.locator('[data-testid="tweetButton"]')
        if btn.count() == 0:
            pg.keyboard.press('Control+Enter')
        else:
            btn.first.click()
    data = resp.value.json()
    res = (((data.get('data') or {}).get('create_tweet') or {}).get('tweet_results') or {}).get('result') or {}
    sid = ((res.get('rest_id')) or ((res.get('tweet') or {}).get('rest_id')))
    if not sid:
        raise RuntimeError('no rest_id in response: ' + json.dumps(data)[:300])
    return sid


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else '--check'
    packs = json.loads(PACKS.read_text())
    posted = json.loads(POSTED.read_text()) if POSTED.exists() else []
    done = {p['pool_post'] for p in posted}
    at, ct = load_cookies()
    with sync_playwright() as p:
        b, ctx = browser_ctx(p, at, ct)
        try:
            ok, handle, body, pg = check(ctx)
            print('login:', 'OK' if ok else 'FAIL', '| handle:', handle)
            if not ok:
                print('page says:', re.sub(r'\s+', ' ', body))
                return 2
            if mode == '--check':
                return 0
            for pk in packs:
                if pk['pool_post'] in done:
                    print('skip', pk['pool_post'])
                    continue
                try:
                    sid = post_one(pg, pk['text'], pk['pool_post'])
                except Exception as ex:
                    print('FAIL', pk['pool_post'], type(ex).__name__, str(ex)[:200])
                    continue
                url = f"https://x.com/{handle}/status/{sid}"
                posted.append({'url': url, 'pool_post': pk['pool_post'], 'id': sid,
                               'text': pk['text'], 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
                POSTED.write_text(json.dumps(posted, indent=1))
                POSTS_JSON.write_text(json.dumps({'posts': [x['url'] for x in posted]}, indent=1))
                print('posted', url)
                time.sleep(12)
        finally:
            b.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())