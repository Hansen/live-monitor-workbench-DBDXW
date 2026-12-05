"""Locale changes preserve user content, API values, and stored preferences."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node.js is needed for JavaScript unit checks')
class LocaleTests(unittest.TestCase):
    def test_translation_preferences_and_user_content(self):
        code = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const events=[],stored=new Map([['live-monitor-help-language','en']]);
let storageListener;
const context={window:{addEventListener(name,fn){if(name==='storage')storageListener=fn}},
 document:{documentElement:{},dispatchEvent(e){events.push(e.detail)}},
 localStorage:{getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v)},
 CustomEvent:class{constructor(type,args){this.detail=args.detail}}};
vm.createContext(context);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
const i=context.window.I18n;
assert.equal(i.language,'en');assert.equal(i.t('监控总览'),'Overview');
const user='工作台监控已暂停';
assert.equal(i.tpl`<b>账号</b>${user}`,'<b>Account</b>'+user);
assert.equal(i.message(user),user); // Do not translate arbitrary platform/user text.
assert.equal(i.message('账号不存在'),'Account not found');
const el={isConnected:true,textContent:''};
i.bindText(el,()=>i.t('删除“')+user+i.t('”的监控后，将停止该账号的录制与评论采集。已录制的素材和历史数据会保留，可重新添加同一链接恢复监控。'));
assert.ok(el.textContent.includes(user));assert.ok(el.textContent.startsWith('Delete'));
i.setLanguage('zh');assert.equal(stored.get(i.storageKey),'zh');assert.equal(i.t('监控总览'),'监控总览');assert.ok(el.textContent.startsWith('删除'));
storageListener({key:i.storageKey,newValue:'en'});assert.equal(i.language,'en');assert.equal(stored.get(i.storageKey),'zh');
assert.equal(i.locale(),'en-US');assert.equal(context.document.documentElement.lang,'en');
const offline={window:{addEventListener(){}},document:{documentElement:{},dispatchEvent(){}},CustomEvent:context.CustomEvent,
 localStorage:{getItem(){throw Error('disabled')},setItem(){throw Error('disabled')}}};
vm.createContext(offline);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),offline);
offline.window.I18n.setLanguage('en');assert.equal(offline.window.I18n.language,'en');
'''
        subprocess.run(['node','-e',code,str(ROOT/'static/i18n.js')],check=True,capture_output=True,text=True)

    def test_request_errors_and_success_preserve_payload(self):
        code = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{addEventListener(){}},document:{documentElement:{},dispatchEvent(){}},
 localStorage:{getItem(){return 'en'},setItem(){}},CustomEvent:class{}};
vm.createContext(context);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
context.I18n=context.window.I18n;
const app=fs.readFileSync(process.argv[2],'utf8');
// Load request helpers without timers, page startup, or any real network request.
vm.runInContext(app.slice(0,app.indexOf('async function refresh()')),context);
vm.runInContext("state={token:'fixture-token'}",context);
let request,refreshCount=0;
context.refresh=async()=>{refreshCount++};
(async()=>{
 context.fetch=async(path,options)=>{request={path,options};return {ok:false,json:async()=>({error:'账号不存在'})}};
 await assert.rejects(vm.runInContext("post('/api/accounts',{name:'监控总览'})",context),{message:'Account not found'});
 assert.equal(refreshCount,0);assert.equal(request.options.headers['X-Workbench-Token'],'fixture-token');
 assert.equal(JSON.parse(request.options.body).name,'监控总览');
 context.fetch=async()=>({ok:false,json:async()=>({error:'保存设置原始诊断'})});
 await assert.rejects(vm.runInContext("post('/api/accounts',{})",context),{message:'保存设置原始诊断'});
 context.fetch=async()=>({ok:true,json:async()=>({name:'监控总览'})});
 const result=await vm.runInContext("post('/api/accounts',{name:'监控总览'})",context);
 assert.equal(result.name,'监控总览');assert.equal(refreshCount,1);
})().catch(e=>{console.error(e);process.exitCode=1});
'''
        subprocess.run(['node','-e',code,str(ROOT/'static/i18n.js'),str(ROOT/'static/app.js')],check=True,capture_output=True,text=True)
