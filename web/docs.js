import {initAuth,accessToken} from './auth.js';
const $=id=>document.getElementById(id);
await initAuth();
const spec=await (await fetch('/openapi.json')).json();
const endpoints=[];
for(const [path,methods] of Object.entries(spec.paths)){
  for(const method of Object.keys(methods))if(['get','post','put','patch','delete'].includes(method))
    endpoints.push({path,method:method.toUpperCase()});
}
endpoints.forEach((e,i)=>{const opt=document.createElement('option');opt.value=i;opt.textContent=e.method+' '+e.path;$('endpoint').append(opt)});
function select(){$('path').value=endpoints[Number($('endpoint').value)].path}
$('endpoint').onchange=select;select();
$('send').onclick=async()=>{
  try{
    const path=$('path').value, method=endpoints[Number($('endpoint').value)].method;
    if(!path.startsWith('/api/v1/'))throw Error('Use a local /api/v1/ path');
    const token=accessToken();
    const res=await fetch(path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},
      ...(['POST','PUT','PATCH'].includes(method)?{body:$('body').value}:{})});
    $('output').textContent=res.status+' '+res.statusText+'\n'+await res.text();
  }catch(e){$('output').textContent=e.message}
};
