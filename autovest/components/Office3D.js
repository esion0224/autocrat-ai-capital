'use client';
import {useEffect,useRef,useState} from 'react';
import * as THREE from 'three';
export default function Office3D({staff,t}){
  const ref=useRef(null); const [failed,setFailed]=useState(false);
  useEffect(()=>{
    const el=ref.current; let gl;
    try{gl=new THREE.WebGLRenderer({antialias:true,alpha:true});}catch{setFailed(true);return;}
    const scene=new THREE.Scene(), cam=new THREE.PerspectiveCamera(45,1,.1,100), room=new THREE.Group();
    cam.position.set(0,9,13); cam.lookAt(0,0,0);
    scene.add(room,new THREE.HemisphereLight(0xffffff,0x223355,2.5));
    const box=(w,h,d,color,x,y,z)=>{const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial({color}));m.position.set(x,y,z);room.add(m);};
    box(13,.2,10,0x12264a,0,-.1,0);
    staff.forEach((s,i)=>{const x=(i%5-2)*2.4,z=(Math.floor(i/5)-1)*3;
      box(1.6,.15,.9,0xd4af37,x,.7,z); box(.8,.5,.08,0x0b1a33,x,1.1,z-.2);
      box(.5,.8,.4,s.active?0x6fa8ff:0x55607a,x,.7,z+.8); box(.4,.4,.4,0xf0d9b5,x,1.35,z+.8);});
    el.appendChild(gl.domElement); gl.setPixelRatio(Math.min(devicePixelRatio,2));
    const draw=()=>gl.render(scene,cam);
    const size=()=>{const w=el.clientWidth,h=el.clientHeight;gl.setSize(w,h);cam.aspect=w/h;cam.fov=w<600?70:45;cam.updateProjectionMatrix();draw();};
    let last=null;
    el.onpointerdown=e=>{last=e.clientX;el.setPointerCapture(e.pointerId);};
    el.onpointermove=e=>{if(last!==null){room.rotation.y+=(e.clientX-last)/150;last=e.clientX;draw();}};
    el.onpointerup=el.onpointercancel=()=>{last=null;};
    const ro=new ResizeObserver(size); ro.observe(el); size();
    return()=>{ro.disconnect();room.children.forEach(m=>{m.geometry.dispose();m.material.dispose();});gl.dispose();gl.forceContextLoss();gl.domElement.remove();};
  },[staff]);
  return <section><p>{t('Drag sideways to rotate. Blue: active. Grey: inactive.','左右拖动旋转。蓝色：在岗；灰色：停用。')}</p>
    {failed&&<p>{t('3D is unavailable on this device.','此设备无法显示 3D。')}</p>}<div ref={ref} className="office"/></section>;
}
