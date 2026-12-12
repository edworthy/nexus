#!/usr/bin/env python3
"""Optional browser regression with intercepted HTTP, no live server or commands.
Run with Python Playwright and a disposable Chromium browser installed.
"""
import argparse
import json
from pathlib import Path
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

PUBLIC=Path(__file__).resolve().parents[1]/'public'

def report(blocked=False, state='completed', plan=True):
    now=int(time.time())
    return {'ok':True,'hostname':'nexus-qa-fixture','job':None,'maintenance':{
        'version':2,'state':state,'stage':'recovered' if state=='completed' and not plan else 'complete',
        'message':'Mocked QA fixture - no host commands executed.', 'checked_epoch':now,'reboot_required':True,
        'workload_blockers':['urbackupsrv.service: drain and mask first.'] if blocked else [],
        'plan':{'source':'nexus_apt_simulation_v2','data_simulated':False,'operation':'upgrade','plan_id':'A'*32,
                'expires_epoch':now+300,'blockers':[], 'rows':[
                  {'action':'install','package':'example-package','old':'1.0','new':'1.1','arch':'amd64'},
                  {'action':'configure','package':'example-package','old':None,'new':'1.1','arch':'amd64'},
                  {'action':'remove','package':'unused-example','old':'1.0','new':None,'arch':'all'}]} if plan else None}}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--chromium',default='/usr/bin/chromium');ap.add_argument('--screenshot',type=Path);args=ap.parse_args()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1280,'height':900},device_scale_factor=1)
        errors=[];posts=[];state={'role':'owner','report':report()}
        page.on('pageerror',lambda error:errors.append(str(error)))
        def route_handler(route):
            path=urlsplit(route.request.url).path
            if path=='/console/components-setup.html':
                return route.fulfill(path=str(PUBLIC/'components-setup.html'),content_type='text/html')
            if path.startswith('/console/assets/'):
                file=PUBLIC/'assets'/path.rsplit('/',1)[-1]
                if file.is_file():return route.fulfill(path=str(file),content_type='text/css' if file.suffix=='.css' else 'text/javascript')
            if path=='/api/v1/auth/me':data={'role':state['role'],'csrf':'qa-csrf'}
            elif path=='/api/v1/admin/maintenance/status':data=state['report']
            elif path=='/api/v1/admin/setup/status':data={'ok':True,'urbackup':{'package_status':'installed'},'applications':{},'virtualisation':{}}
            elif path=='/api/v1/admin/setup/action':
                body=json.loads(route.request.post_data);posts.append(body)
                assert route.request.headers.get('x-csrf-token')=='qa-csrf'
                if body['action']=='system-update-review':state['report']=report()
                elif body['action']=='system-update-apply':state['report']=report(state='running',plan=False)
                elif body['action']=='system-reboot':state['report']=report(state='reboot_pending',plan=False)
                return route.fulfill(status=202,content_type='application/json',body=json.dumps({'ok':True,'job':{'state':'running'}}))
            else:return route.fulfill(status=404,body='not found')
            return route.fulfill(status=200,content_type='application/json',body=json.dumps(data))
        page.route('http://127.0.0.1:18768/**',route_handler)
        url='http://127.0.0.1:18768/console/components-setup.html'
        page.goto(url)
        expect(page.get_by_role('table',name='Reviewed package transaction')).to_be_visible()
        expect(page.get_by_text('unused-example')).to_be_visible()
        expect(page.get_by_role('button',name='Apply reviewed full upgrade')).to_be_enabled()
        if args.screenshot:
            page.screenshot(path=str(args.screenshot),full_page=False)
        page.get_by_role('button',name='Review dependency repair').click()
        page.locator('#typed-confirmation').fill('WRONG');page.locator('#owner-password').fill('test-password')
        page.locator('#submit-action').click();expect(page.locator('#dialog-error')).to_have_text('The confirmation phrase does not match.')
        assert posts==[]
        page.locator('#typed-confirmation').fill('REVIEW PACKAGE TRANSACTION');page.locator('#submit-action').click()
        expect(page.locator('#confirm-dialog')).not_to_be_visible()
        assert posts[-1]['action']=='system-update-review' and posts[-1]['arguments']=={'operation':'repair'}
        state['report']=report(blocked=True);page.reload()
        expect(page.get_by_text('Maintenance blocked',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='Apply reviewed full upgrade')).to_be_disabled()
        expect(page.get_by_role('button',name='Reboot server')).to_be_disabled()
        state['report']=report();page.reload()
        page.get_by_role('button',name='Apply reviewed full upgrade').click()
        page.locator('#typed-confirmation').fill('APPLY REVIEWED TRANSACTION');page.locator('#owner-password').fill('test-password')
        page.locator('#submit-action').click();assert posts[-1]['action']=='system-update-review'
        page.locator('input[name=backup_confirmed]').check();page.locator('#submit-action').click()
        expect(page.locator('#confirm-dialog')).not_to_be_visible()
        assert posts[-1]['action']=='system-update-apply' and posts[-1]['arguments']=={'plan_id':'A'*32,'backup_confirmed':'true'}
        expect(page.get_by_role('button',name='Reboot server')).to_be_disabled()
        state['report']=report(plan=False);page.reload()
        page.get_by_role('button',name='Reboot server').click()
        page.locator('#typed-confirmation').fill('REBOOT NEXUS SERVER');page.locator('#owner-password').fill('test-password')
        page.locator('input[name=backup_confirmed]').check();page.locator('#submit-action').click()
        expect(page.locator('#confirm-dialog')).not_to_be_visible()
        assert posts[-1]['action']=='system-reboot'
        expect(page.locator('#notice')).to_contain_text('Reboot requested')
        state['report']=report(plan=False);page.reload();expect(page.locator('#job-status')).to_contain_text('recovered')
        state['role']='viewer';page.reload();expect(page.get_by_role('button',name='Check for updates')).to_be_disabled()
        state['role']='owner';state['report']=report();page.set_viewport_size({'width':375,'height':812});page.reload()
        expect(page.get_by_role('table',name='Reviewed package transaction')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
        assert not errors, errors
        browser.close()
    print('Browser QA passed: owner/review/confirmation/workload/reboot/viewer/mobile; intercepted fixture only.')
if __name__=='__main__':main()
