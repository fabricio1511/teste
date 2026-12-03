// Copia fiel de painel_robertao/web/camera_tracking.js (mesma geometria do painel atual).
"use strict";

export const cameraGeometry = (() => {
 const clamp = (v,lo,hi) => Math.max(lo,Math.min(hi,v));
 const v = p => [p.x,p.y,p.z];
 const sub = (a,b) => a.map((x,i)=>x-b[i]);
 const dot = (a,b) => a.reduce((n,x,i)=>n+x*b[i],0);
 const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 const unit = a => {
  const n=Math.hypot(...a);
  return n>1e-5?a.map(x=>x/n):null;
 };
 const mid = (a,b) => a.map((x,i)=>(x+b[i])/2);
 const rad = Math.PI/180;
 const finitePoints = (points,indices) => !!points&&indices.every(i=>points[i]&&v(points[i]).every(Number.isFinite));
 const valid = (points,indices,min=.65) => finitePoints(points,indices)&&indices.every(i=>
  (points[i].visibility??1)>=min&&(points[i].presence??1)>=min);
 const angle = (a,b,c) => {
  const ab=unit(sub(v(a),v(b))),cb=unit(sub(v(c),v(b)));
  return ab&&cb?Math.acos(clamp(dot(ab,cb),-1,1))/rad:NaN;
 };
 const distance=(a,b,aspect)=>Math.hypot((a.x-b.x)*aspect,a.y-b.y);
 function path(marks,id,points,indices){
  if(finitePoints(points,indices))marks[id]=indices.map(i=>({x:points[i].x,y:points[i].y}));
 }
 function body(results,out,marks){
  if(results.landmarks?.length!==1)return null;
  const p=results.worldLandmarks[0], image=results.landmarks[0];
  if(!valid(p,[11,12,23,24])||!valid(image,[11,12,23,24]))return null;
  const shoulder=mid(v(p[11]),v(p[12])),hip=mid(v(p[23]),v(p[24]));
  const up=unit(sub(shoulder,hip)), across=unit(sub(v(p[12]),v(p[11])));
  if(!up||!across)return null;
  const forward=unit(cross(up,across));
  if(!forward)return null;
  const right=unit(cross(forward,up));
  if(!right)return null;
  for(const [side,shoulderId,elbow,wrist,sign] of [['e',11,13,15,-1],['d',12,14,16,1]]){
   if(valid(p,[shoulderId,elbow,wrist])){
    const flex=angle(p[shoulderId],p[elbow],p[wrist]);
    if(Number.isFinite(flex)){
     const id='braco_'+side+'.biceps';
     out[id]=clamp((170-flex)/100,0,1);
     path(marks,id,image,[shoulderId,elbow,wrist]);
    }
   }
   if(!valid(p,[shoulderId,elbow]))continue;
   const upper=unit(sub(v(p[elbow]),v(p[shoulderId])));
   if(!upper)continue;
   const down=-dot(upper,up);
   out['estomago.lateral_'+side]=clamp(Math.atan2(sign*dot(upper,right),Math.max(.001,down))/(Math.PI/2),0,1);
   out['estomago.frente_'+side]=clamp(Math.atan2(dot(upper,forward),Math.max(.001,down))/(Math.PI/2),0,1);
   path(marks,'estomago.lateral_'+side,image,[shoulderId,elbow]);
   path(marks,'estomago.frente_'+side,image,[side==='e'?23:24,shoulderId,elbow]);
  }
  return {image,p,up,right,forward,center:{x:(image[11].x+image[12].x)/2,y:(image[11].y+image[12].y)/2},
   shoulder:mid(v(image[11]),v(image[12])),hip:mid(v(image[23]),v(image[24]))};
 }
 function hands(result,pose,out,aspect,marks){
  if(!pose)return;
  const candidates={e:[],d:[]};
  const shoulderWidth=distance(pose.image[11],pose.image[12],aspect);
  for(const [i,landmarks] of (result.landmarks||[]).entries()){
   const confidence=(result.handedness||result.handednesses)?.[i]?.[0]?.score;
   if(!(confidence>=.65)||!finitePoints(landmarks,[0]))continue;
   const distances=[['e',15],['d',16]].filter(([,w])=>valid(pose.image,[w]))
    .map(([side,w])=>[side,distance(landmarks[0],pose.image[w],aspect)]).sort((a,b)=>a[1]-b[1]);
   if(!distances.length||distances[0][1]>shoulderWidth*.40||
      distances[1]&&distances[1][1]-distances[0][1]<shoulderWidth*.15)continue;
   candidates[distances[0][0]].push({world:result.worldLandmarks[i],image:landmarks});
  }
  for(const side of ['e','d']){
   if(candidates[side].length!==1)continue;
   const {world:p,image}=candidates[side][0],prefix='braco_'+side+'.';
   for(const [name,ids] of [['polegar',[1,2,3,4]],['indicador',[5,6,7,8]],['medio',[9,10,11,12]],['anelar',[13,14,15,16]],['mindinho',[17,18,19,20]]]){
    if(!finitePoints(p,ids))continue;
    const [a,b,c,d]=ids.map(i=>p[i]);
    const bend=(angle(a,b,c)+angle(b,c,d))/2;
    if(Number.isFinite(bend)){
     out[prefix+name]=clamp((165-bend)/80,0,1);
     path(marks,prefix+name,image,[0,...ids]);
    }
   }
   const elbow=side==='e'?13:14,wrist=side==='e'?15:16;
   if(!finitePoints(p,[0,5,17])||!valid(pose.p,[elbow,wrist]))continue;
   const axis=unit(sub(v(pose.p[wrist]),v(pose.p[elbow])));
   const palm=unit(cross(sub(v(p[5]),v(p[0])),sub(v(p[17]),v(p[0]))));
   if(!axis||!palm)continue;
   const ref=unit(sub(pose.forward,axis.map(x=>x*dot(pose.forward,axis))));
   const normal=unit(sub(palm,axis.map(x=>x*dot(palm,axis))));
   if(ref&&normal){
    out[prefix+'punho']=clamp(Math.atan2(dot(axis,cross(ref,normal)),dot(ref,normal))/Math.PI,-1,1);
    path(marks,prefix+'punho',image,[5,0,17,9,5]);
   }
  }
 }
 function face(result,pose,out,aspect,marks){
  if(result.faceLandmarks?.length!==1)return null;
  const points=result.faceLandmarks[0],center=points[1];
  if(!finitePoints(points,[1]))return null;
  // Face Landmarker tem confiança por detecção e pode retornar visibility=0.
  // Compare os dois detectores apenas quando o nariz da pose estiver confiável.
  if(pose&&valid(pose.image,[0])&&
    distance(center,pose.image[0],aspect)>distance(pose.image[11],pose.image[12],aspect)*.65)return null;
  const scores=Object.fromEntries((result.faceBlendshapes?.[0]?.categories||[]).map(c=>[c.categoryName,c.score]));
  const put=(id,value)=>{if(Number.isFinite(value))out['cabeca.'+id]=clamp(value,-1,1);};
  for(const [side,tag,sign] of [['e','Left',1],['d','Right',-1]]){
   put('bochecha_'+side,scores['mouthSmile'+tag]);
   put('testa_'+side,scores.browInnerUp);
   put('sobrancelha_'+side,scores['browOuterUp'+tag]-scores['browDown'+tag]);
   put('palpebra_sup_'+side,scores['eyeBlink'+tag]);
   put('palpebra_inf_'+side,scores['eyeBlink'+tag]);
   put('olho_'+side+'_h',sign*(scores['eyeLookIn'+tag]-scores['eyeLookOut'+tag]));
   put('olho_'+side+'_v',scores['eyeLookUp'+tag]-scores['eyeLookDown'+tag]);
  }
  put('mandibula',scores.jawOpen);
  put('labio',Math.max(scores.mouthUpperUpLeft,scores.mouthUpperUpRight));
  const m=result.facialTransformationMatrixes?.[0]?.data;
  if(m?.length===16){
   put('pescoco_h',Math.atan2(m[2],m[10])/(40*rad));
   put('pescoco_v',Math.atan2(-m[6],Math.hypot(m[2],m[10]))/(35*rad));
  }
  const facePaths={
   bochecha_e:[454,425,291],bochecha_d:[234,205,61],
   sobrancelha_e:[276,283,282,295,285],sobrancelha_d:[46,53,52,65,55],
   testa_e:[10,338,297,332],testa_d:[10,109,67,103],
   palpebra_sup_e:[362,385,386,387,263],palpebra_inf_e:[362,380,374,373,263],
   palpebra_sup_d:[33,160,159,158,133],palpebra_inf_d:[33,144,145,153,133],
   olho_e_h:[362,473,263],olho_e_v:[386,473,374],
   olho_d_h:[33,468,133],olho_d_v:[159,468,145],
   labio:[61,39,0,269,291],mandibula:[61,17,291,152,61],
   pescoco_h:[234,1,454],pescoco_v:[10,1,152],
  };
  for(const [id,indices] of Object.entries(facePaths)){
   const key='cabeca.'+id;
   if(key in out)path(marks,key,points,indices);
  }
  return center;
 }
 function features(poseResult,handResult,faceResult,aspect){
  if(poseResult.landmarks?.length>1||faceResult.faceLandmarks?.length>1)return {values:{},marks:{},center:null,ambiguous:true};
  const out={},marks={},pose=body(poseResult,out,marks);
  if(pose){
   out['estomago.tronco']=clamp(Math.atan2((pose.shoulder[0]-pose.hip[0])*aspect,pose.hip[1]-pose.shoulder[1])/(30*rad),-1,1);
   marks['estomago.tronco']=[{x:pose.hip[0],y:pose.hip[1]},{x:pose.shoulder[0],y:pose.shoulder[1]}];
   hands(handResult,pose,out,aspect,marks);
  }
  const faceCenter=face(faceResult,pose,out,aspect,marks);
  return {values:out,marks,center:pose?.center||faceCenter,ambiguous:false};
 }
 const goesLow = id => /(?:mindinho|anelar|medio|indicador|polegar|biceps|lateral_[ed]|frente_[ed]|palpebra_inf_e|palpebra_sup_d|testa_d)$/.test(id);
 const bipolar = id => /(?:punho|tronco|pescoco_[hv]|olho_[ed]_[hv]|sobrancelha_[ed])$/.test(id);
 function mapAngle(id,signal,limits,invert=false){
  if(!Number.isFinite(signal)||!limits)return null;
  const {min,max,rest}=limits;
  if(![min,max,rest].every(Number.isInteger)||min>rest||rest>max)return null;
  let s=clamp(signal,-1,1);
  if(Math.abs(s)<.035)s=0;
  if(bipolar(id)){
   if(invert)s=-s;
   return Math.round(rest+s*(s>=0?max-rest:rest-min));
  }
  const end=goesLow(id)!==invert?min:max;
  return Math.round(rest+clamp(s,0,1)*(end-rest));
 }
 const testDirection=(id,invert)=>goesLow(id)!==invert?-1:1;
 return {features,mapAngle,distance,testDirection};
})();
