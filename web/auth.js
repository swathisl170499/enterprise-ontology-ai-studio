// OIDC authorization code with PKCE. Access tokens stay in this browser session.
let settings;
const tokenKey='studio.access', stateKey='studio.oauth';
export function accessToken(){return sessionStorage.getItem(tokenKey)}
function b64url(bytes){return btoa(String.fromCharCode(...bytes)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')}
function random(){return b64url(crypto.getRandomValues(new Uint8Array(32)))}
export async function initAuth(){
  const response=await fetch('/api/v1/auth/config');
  if(!response.ok)throw Error('Unable to load authentication configuration');
  settings=await response.json();
  if(settings.mode==='oidc'&&new URL(location.href).searchParams.has('code')){
    const url=new URL(location.href), saved=JSON.parse(sessionStorage.getItem(stateKey)||'null');
    sessionStorage.removeItem(stateKey);
    history.replaceState({},'',url.pathname);
    if(!saved||url.searchParams.get('state')!==saved.state)throw Error('Invalid sign-in state');
    const r=await fetch(settings.token_url,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},
      body:new URLSearchParams({grant_type:'authorization_code',code:url.searchParams.get('code'),
        redirect_uri:settings.redirect_uri,client_id:settings.client_id,code_verifier:saved.verifier})});
    const data=await r.json();
    if(!r.ok||!data.access_token)throw Error('Sign-in token exchange failed');
    sessionStorage.setItem(tokenKey,data.access_token);
  }
  const button=document.querySelector('#auth-action');
  if(button){
    button.hidden=settings.mode!=='oidc';
    button.textContent=accessToken()?'Sign out':'Sign in';
    button.onclick=async()=>{
      if(accessToken()){sessionStorage.removeItem(tokenKey);location.assign('/');return}
      const verifier=random(), state=random();
      const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier));
      sessionStorage.setItem(stateKey,JSON.stringify({verifier,state}));
      const url=new URL(settings.authorization_url);
      url.search=new URLSearchParams({response_type:'code',client_id:settings.client_id,
        redirect_uri:settings.redirect_uri,scope:settings.scope,state,
        code_challenge:b64url(new Uint8Array(digest)),code_challenge_method:'S256'});
      location.assign(url);
    };
  }
  return settings.mode;
}
