"""Exercise the generated file:// dashboard in Chrome with networking disabled."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright
from app.appliance_analysis import load_reviews, tag_concerns, summarize_scope, rank_listings
from app.dashboard_data import RAW_REVIEWS, CLEAN_REVIEWS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'verification'


def verify():
    OUT.mkdir(exist_ok=True)
    reviews = load_reviews(CLEAN_REVIEWS, RAW_REVIEWS)
    tags = tag_concerns(reviews)
    passed, errors, requests = [], [], []
    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        passed.append(name)
        print('PASS:', name)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        context = browser.new_context(viewport={'width': 1600, 'height': 1100}, device_scale_factor=1, offline=True)
        context.route('http://**/*', lambda r: r.abort())
        context.route('https://**/*', lambda r: r.abort())
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda r: requests.append(r.url) if r.url.startswith(('http:', 'https:')) else None)
        page.goto((ROOT / 'output/dashboard.html').as_uri())
        page.wait_for_function('window.dashboardScope && document.querySelector("#concern-chart").data')
        def scope():
            return page.evaluate('''() => ({reviews: dashboardScope.reviews.length, low: dashboardScope.low.length, parents: dashboardScope.parents.length,
              concerns:Object.fromEntries(dashboardScope.concerns.map(c=>[c.id,c.count])), ratings:dashboardScope.ratings,
              ranking:dashboardScope.ranking.map(({incomplete,...r})=>r)})''')
        def compare(frame, name):
            expected = summarize_scope(frame, tags)
            actual = scope()
            check(all(actual[k] == expected[k] for k in ['reviews', 'low', 'parents', 'concerns', 'ratings']), name)
            check(actual['ranking'] == rank_listings(frame, tags), name + ': ranking reconciles to Python')

        compare(reviews, 'Default scope reconciles to Python')
        check(page.locator('#match-value').inner_text() == 'Not supplied', 'No metadata shown as Not supplied')
        check(not page.locator('#type-control').is_visible(), 'Product Type omitted without metadata')
        check(page.locator('#reviews-value').inner_text() == f'{len(reviews):,}', 'Thousands separators on cards')
        check(page.evaluate('''() => !document.getElementById('dashboard-data').textContent.includes('user_id')'''), 'Reviewer identifiers excluded from embedded data')
        check(page.evaluate('''() => Array.from(document.querySelectorAll('script[src],link[rel="stylesheet"]')).length === 0'''), 'No external scripts or stylesheets')
        page.screenshot(path=str(OUT / 'dashboard-desktop.png'), full_page=True)

        for rating in ['low','1','2','3','4','5']:
            page.select_option('#rating-filter', rating)
            frame=reviews[reviews.rating.le(2)] if rating=='low' else reviews[reviews.rating.eq(int(rating))]
            compare(frame, f'Rating {rating}')
        page.click('#reset')
        year='2020'
        page.select_option('#year-filter',year)
        compare(reviews[reviews.date.dt.year.eq(2020)], 'Year filter')
        page.select_option('#verified-filter','yes')
        page.select_option('#rating-filter','1')
        frame=reviews[reviews.date.dt.year.eq(2020)&reviews.verified_purchase&reviews.rating.eq(1)]
        compare(frame,'Combined year, verified, rating filters')
        page.click('#reset')
        page.select_option('#verified-filter','no')
        compare(reviews[~reviews.verified_purchase], 'Not verified filter')
        page.click('#reset')

        initial=scope()
        parent=rank_listings(reviews,tags)[0]['parent_asin']
        page.locator(f'[data-parent="{parent}"]').click()
        check(scope()==initial,'Product selection leaves global summary and ranking unchanged')
        check(parent in page.locator('#product-selection').inner_text(),'Selected parent displayed')
        source=reviews[reviews.parent_asin.eq(parent)]
        check(str(len(source)) in page.locator('#product-detail').inner_text(),'Selected-product metrics use its filtered reviews')
        page.select_option('#concern-select','dimensions')
        check(scope()==initial,'Concern selection leaves summary, denominators, and ranking unchanged')
        page.click('[data-clear-concern]')
        check(page.evaluate('dashboardState.parent')==parent,'Clearing concern preserves product selection')
        page.locator('#product-detail details.review summary').first.click()
        check(page.locator('#product-detail details.review[open] blockquote').count()==1,'Review evidence expands')
        page.click('[data-clear-parent]')
        check(scope()==initial and page.evaluate('dashboardState.parent')=='','Clearing product preserves global scope')
        page.fill('#product-search',parent)
        page.press('#product-search','Enter')
        check(page.evaluate('dashboardState.parent')==parent,'Search selects exact parent ASIN with keyboard')
        page.select_option('#rating-filter','3')
        check('no reviews under the active filters' in page.locator('#product-detail').inner_text(),'Retained selected parent has empty evidence without stale metrics')
        check(page.evaluate('dashboardState.parent')==parent,'Product selection retained across filter changes')
        page.click('#reset')
        check(all(page.evaluate('dashboardState.'+k)==v for k,v in [('parent',''),('concern',''),('sort','default'),('rating','all')]),'Reset clears filters and independent selections')

        # Verify event handlers survive Plotly purge/empty scopes/reset.
        page.select_option('#rating-filter','5')
        page.click('#reset')
        page.evaluate('''() => document.querySelector('#concern-chart').emit('plotly_click',{points:[{customdata:'dimensions'}]})''')
        check(page.evaluate('dashboardState.concern')=='dimensions','Chart selection works after empty concern chart and reset')
        page.click('#reset')
        page.click('[data-sort="total"]')
        displayed=page.locator('#ranking-body tr td:nth-child(2)').all_text_contents()
        check(list(map(int,displayed))==sorted(map(int,displayed),reverse=True),'User sorting orders table by review count')
        check(page.locator('[aria-sort="descending"]').count()==1,'Table sorting exposes accessible state')
        page.click('#next')
        check(page.evaluate('dashboardState.page')==1,'Ranking pagination works')
        page.click('#reset')
        check(page.evaluate('dashboardState.page')==0,'Reset restores default ranking page')

        empty=None
        for year in sorted(set(reviews.date.dt.year)):
            for rating in range(1,6):
                if not len(reviews[reviews.date.dt.year.eq(year)&reviews.rating.eq(rating)&~reviews.verified_purchase]):
                    empty=(str(year),str(rating));break
            if empty:break
        year_options=page.locator('#year-filter option').count()
        page.select_option('#year-filter',empty[0]);page.select_option('#rating-filter',empty[1]);page.select_option('#verified-filter','no')
        compare(reviews.iloc[:0],'Empty scope')
        check(page.locator('#low-note').inner_text().startswith('N/A'),'Empty review percentages are N/A')
        check('No reviews match' in page.locator('#ranking-body').inner_text(),'Empty ranking retains table with explicit message')
        check(page.locator('#year-filter option').count()==year_options,'Filter options retained in empty scope')
        page.click('#reset')
        page.focus('#rating-filter');page.keyboard.press('Tab')
        check(page.evaluate('document.activeElement.id')=='year-filter','Keyboard tab navigation follows labeled controls')
        page.set_viewport_size({'width':390,'height':844})
        page.wait_for_timeout(400)
        check(page.evaluate('document.documentElement.scrollWidth<=innerWidth'),'Phone width has no page-level horizontal overflow')
        page.screenshot(path=str(OUT / 'dashboard-mobile.png'),full_page=True)
        page.set_viewport_size({'width':1280,'height':900})
        page.wait_for_timeout(400)
        check(page.evaluate('document.documentElement.scrollWidth<=innerWidth'),'Laptop width has no page-level horizontal overflow')

        # A temporary metadata fixture exercises the optional UI, not validation of real listing metadata.
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'metadata.jsonl'
            p=parent
            record=dict(parent_asin=p,product_title='</script><script>window.injected=1</script>',product_type='Fixture type',features='',description='',details={})
            path.write_text(json.dumps(record)+'\n')
            path.with_suffix('.jsonl.mapping.json').write_text(json.dumps(dict(source='Temporary browser-test fixture',extraction_date=None,
                fields={f:f for f in record})))
            output=Path(tmp)/'fixture.html'
            subprocess.run([sys.executable,'-m','scripts.build_dashboard','--metadata',str(path),'--output',str(output)],check=True,capture_output=True,cwd=ROOT)
            page.goto(output.as_uri());page.wait_for_function('window.dashboardScope && document.querySelector("#coverage-chart").data')
            check(page.locator('#type-control').is_visible(),'Metadata fixture enables source-provided Product Type')
            check(page.locator('#match-note').inner_text().startswith(f'1 / {reviews.parent_asin.nunique():,}'),'Metadata coverage counts distinct matched parents')
            check(page.evaluate('window.injected===undefined'),'Malicious listing text is escaped, not executed')
            page.select_option('#type-filter','Fixture type')
            check(page.evaluate('dashboardScope.parents.length')==1,'Known Product Type filtering')
            page.select_option('#type-filter','__unknown__')
            check(page.evaluate('dashboardScope.parents.length')==reviews.parent_asin.nunique()-1,'Unknown Product Type retains unmatched reviewed parents')
            page.click('#reset')
            unmatched=next(x for x in reviews.parent_asin if x!=p)
            page.fill('#product-search',unmatched);page.press('#product-search','Enter')
            check('No matching metadata record' in page.locator('#metadata-state').inner_text(),'Unmatched parent uses explicit metadata unavailable state')
            page.fill('#product-search',p);page.press('#product-search','Enter')
            check(page.locator('#comparison-evidence').inner_text().find('Full listing fields')>=0,'Matched parent exposes source listing fields')

        check(not requests, 'No HTTP/HTTPS requests during offline browser checks')
        check(not errors, 'No browser JavaScript errors')
        browser.close()
    report={'passed':passed,'count':len(passed),'browser_errors':errors,'external_requests':requests,
            'mode':'review-only; optional metadata tested only with temporary fixtures',
            'blocked':['Real metadata-enabled workflow pending separately supplied listing metadata']}
    (OUT/'browser-results.json').write_text(json.dumps(report,indent=2))
    print(f'{len(passed)} browser checks passed.')


if __name__=='__main__':
    verify()
