// Deploy only after privacy and security acceptance tests. No request-body or credential logging.
import { createClient } from "npm:@supabase/supabase-js@2";
const origin="https://gimpo-rebuilding.github.io";
const url=Deno.env.get("SUPABASE_URL")||"";
const key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")||"";
const ready=Deno.env.get("VOICE_ENABLED")!=="false" && !!url && !!key;
const db=ready?createClient(url,key,{auth:{persistSession:false,autoRefreshToken:false}}):null;
const headers={"Access-Control-Allow-Origin":origin,"Access-Control-Allow-Headers":"content-type","Access-Control-Allow-Methods":"POST, OPTIONS","Vary":"Origin","Cache-Control":"no-store, private","Content-Type":"application/json; charset=utf-8","X-Content-Type-Options":"nosniff"};
const reply=(status:number,data:unknown)=>new Response(JSON.stringify(data),{status,headers});
const fail=(status:number,message:string)=>reply(status,{ok:false,message});
Deno.serve(async req=>{
 if(req.headers.get("Origin")!==origin)return fail(403,"접근할 수 없습니다.");
 if(req.method==="OPTIONS")return new Response(null,{status:204,headers});
 if(req.method!=="POST"||!req.headers.get("content-type")?.toLowerCase().startsWith("application/json"))return fail(405,"요청 형식을 확인해 주세요.");
 let input:Record<string,unknown>;
 try{
  const reader=req.body?.getReader();if(!reader)return fail(400,"요청을 확인해 주세요.");
  let size=0;const chunks:Uint8Array[]=[];
  while(true){const {done,value}=await reader.read();if(done)break;if(value){size+=value.byteLength;if(size>16000){await reader.cancel();return fail(413,"입력이 너무 깁니다.");}chunks.push(value);}}
  const raw=new Uint8Array(size);let pos=0;for(const c of chunks){raw.set(c,pos);pos+=c.length;}
  input=JSON.parse(new TextDecoder().decode(raw));if(!input||typeof input!=="object"||Array.isArray(input))throw Error();
 }catch{return fail(400,"요청을 확인해 주세요.");}
 if(input.action==="health")return reply(200,{ok:true,ready});
 if(!ready||!db)return fail(503,"온라인 접수 준비 중입니다.");
 try{
  let name="",args:Record<string,unknown>={};
  if(input.action==="list"){name="voice_list";args={p_offset:Number.isInteger(input.offset)?input.offset:0};}
  else if(input.action==="submit"){
   if(!["district","title","body","visibility","password"].every(k=>typeof input[k]==="string")||input.confirm!==true)return fail(400,"입력 항목을 확인해 주세요.");
   name="voice_submit";args={p_district:input.district,p_title:input.title,p_body:input.body,p_visibility:input.visibility,p_password:input.password,p_confirm:true};
  }else if(input.action==="read"||input.action==="delete"){
   if(typeof input.id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(input.id)||typeof input.password!=="string")return fail(400,"접수번호 또는 비밀번호를 확인해 주세요.");
   name="voice_access";args={p_id:input.id,p_password:input.password,p_delete:input.action==="delete"};
  }else return fail(400,"요청을 확인해 주세요.");
  const {data,error}=await db.rpc(name,args);
  if(error||!data)return fail(503,"처리할 수 없습니다. 잠시 후 다시 시도해 주세요.");
  return reply(data.ok?200:400,data);
 }catch{return fail(503,"처리할 수 없습니다. 잠시 후 다시 시도해 주세요.");}
});
