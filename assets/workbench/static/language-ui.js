// Language changes affect display only: no API mutations and no form reinitialization.
(() => {
 const picker=document.getElementById('ui-language');
 function apply(){
  picker.value=I18n.language;
  document.documentElement.lang=I18n.language==='en'?'en':'zh-CN';
  for(const element of document.querySelectorAll('[data-i18n]'))element.textContent=I18n.t(element.dataset.i18n);
  for(const attribute of ['placeholder','aria-label','content'])for(const element of document.querySelectorAll('[data-i18n-'+attribute+']'))element.setAttribute(attribute,I18n.t(element.getAttribute('data-i18n-'+attribute)));
  document.title=I18n.t('直播监控工作台');
  document.getElementById('help').href='/help.html?lang='+I18n.language;
  if(typeof state!=='undefined'&&state){
   const x=scrollX,y=scrollY;
   switchView(view);
   if(disconnected){
    $('#accounts-table').innerHTML=empty(I18n.t('服务连接中断，状态待确认'));
    $('#summary').innerHTML=empty(I18n.t('连接中断，实时状态暂不可用'));
    $('.auto-tag').textContent=I18n.t('监控状态待确认');
   }
   window.scrollTo(x,y);
  }
  $('#connection').textContent=I18n.t(typeof disconnected!=='undefined'&&disconnected?'本地服务未连接 · 正在重连':'本地服务运行中');
  if(typeof tick==='function')tick();
 }
 picker.addEventListener('change',()=>I18n.setLanguage(picker.value));
 document.addEventListener('workbench-language',apply);
 apply();
})();
