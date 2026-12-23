import * as THREE from 'three';
import { ROOM_HALF } from './robot-office.mjs';

function paintYinYang(g,w,h) {
  g.translate(w/2,h/2);
  const pi=Math.PI, r=216;
  const circle=(y,radius,color)=>{
    g.fillStyle=color;
    g.beginPath();
    g.arc(0,y,radius,0,2*pi);
    g.fill();
  };
  const halo=g.createRadialGradient(0,0,r,0,0,w/2);
  halo.addColorStop(0,'#ffba48ff');
  halo.addColorStop(.2,'#ff932886');
  halo.addColorStop(1,'#ff801000');
  circle(0,w/2,halo);
  circle(0,r+21,'#632b15');
  circle(0,r+16,'#fff3b6');
  circle(0,r+7,'#743916');

  const bronze=g.createLinearGradient(-r,-r,r,r);
  bronze.addColorStop(0,'#b55b23');
  bronze.addColorStop(.7,'#3d1f1d');
  bronze.addColorStop(1,'#241724');
  circle(0,r,bronze);
  const ivory='#fff1bc';
  g.fillStyle=ivory;
  g.beginPath();
  g.arc(0,0,r,-pi/2,pi/2,true);
  g.arc(0,r/2,r/2,pi/2,-pi/2);
  g.arc(0,-r/2,r/2,pi/2,-pi/2,true);
  g.fill();
  circle(-r/2,29,bronze);
  circle(r/2,29,ivory);
}

function landscape(g,w,h) {
  const sky=g.createLinearGradient(0,0,0,h);
  ['#435bb4','#c299ef','#ffcdac','#6874aa'].forEach((c,i)=>sky.addColorStop(i/3,c));
  g.fillStyle=sky;
  g.fillRect(0,0,w,h);
  g.fillStyle='#fff2ca';
  g.beginPath(); g.arc(620,293,34,0,Math.PI*2); g.fill();
  ['#9d8ac1','#625f99','#333e76','#172651'].forEach((color,i)=>{
    g.fillStyle=color;
    g.beginPath(); g.moveTo(0,h);
    for(let x=0;x<=w;x+=4) {
      g.lineTo(x,315+i*66-120*Math.abs(x/w-.56)*2+30*Math.sin(x/75+i*4)+6*Math.sin(x/11+i));
    }
    g.lineTo(w,h); g.fill();
  });
  g.fillRect(805,122,6,350);
  for(let i=0;i<3;i++) {
    const y=160+i*72, r=75+i*17;
    g.fillRect(808-r/2,y+32,r,100);
    g.beginPath(); g.moveTo(808,y-24);
    g.quadraticCurveTo(808+r*.6,y+35,808+r,y+20);
    g.quadraticCurveTo(808,y+85,808-r,y+20);
    g.quadraticCurveTo(808-r*.6,y+35,808,y-24); g.fill();
  }
}

export function furnishOffice({S,box,cyl,soft,screen,cv,front}) {
  const wood='#bc7546', oak='#ffbd78', ink='#222944', cream='#ffe4cf';
  const wall=ROOM_HALF, side=-Math.PI/2;
  const disc=(r,h,c,x,y,z)=>cyl(r,r,h,c,x,y,z,S,32);
  const glow=(w,h,d,x,y,z)=>{
    const strip=box(w,h,d,'#fff1bd',x,y,z);
    strip.material=new THREE.MeshBasicMaterial({color:'#ffe0a4'});
    strip.castShadow=false;
  };
  const tile=cv(256,256,(g,w,h)=>{
    g.fillStyle='#979fc8'; g.fillRect(0,0,w,h);
    g.strokeStyle='#858eb9'; g.lineWidth=3; g.strokeRect(0,0,w,h);
  });
  tile.wrapS=tile.wrapT=THREE.RepeatWrapping;
  tile.repeat.set(wall/1.5,(front+8)/3);
  const floor=new THREE.Mesh(new THREE.PlaneGeometry(wall*2,front+8),new THREE.MeshStandardMaterial({map:tile}));
  floor.rotation.x=-Math.PI/2;
  floor.position.set(0,.105,(front-8)/2); floor.receiveShadow=true; S.add(floor);
  soft(S,26,.02,front-4.8,'#bfc6ff',-2,.12,(front-15)/2,.01);
  box(wall*2,.36,.36,ink,0,9,-8);
  box(.52,.36,front+8,ink,wall+.25,9,(front-8)/2);

  // Coffee station at the open end of the issues wall.
  soft(S,1.8,1.05,5,ink,-16.85,.64,-5.3);
  soft(S,2,.15,5.1,oak,-16.85,1.23,-5.3);
  glow(.08,.08,5,-15.93,.2,-5.3);
  box(.08,.92,1.55,'#55749b',-15.92,.65,-3.75);
  for(const y of [.27,.56,.85]) {
    box(.1,.04,1.5,cream,-15.86,y,-3.75);
    for(const z of [-4.2,-3.75,-3.3]) disc(.12,.21,oak,-15.84,y+.13,z);
  }
  soft(S,1.1,1.2,1.45,'#313549',-16.9,1.9,-6);
  soft(S,.5,.35,1.5,'#8890a8',-16.27,2.31,-6);
  disc(.22,.35,cream,-16.15,1.49,-6);
  disc(.31,.55,wood,-16.7,1.57,-4.45);

  // Right wall library and illuminated timber panel.
  for(const z of [-7.85,-4.25]) box(1.2,8.1,.14,wood,17.35,4.2,z);
  for(let i=0;i<5;i++) {
    const y=1+i*1.48;
    box(1.2,.12,3.6,wood,17.35,y,-6);
    for(let j=0;j<8;j++) {
      const h=.65+((i*3+j*7)%5)*.12;
      box(.72,h,.27,[cream,ink,oak,'#979bc2'][(j+i)%4],17.22,y+.06+h/2,-7.48+j*.39);
    }
  }
  for(let i=0;i<16;i++) box(.14,8.3,.22,i%2?wood:'#8b4a31',17.88,4.27,-4+i*.29);
  const emblem=screen(4.6,4.6,17.72,5.35,-1.8,side,cv(768,768,paintYinYang));
  emblem.material.toneMapped=false;
  soft(S,1.6,.72,1.65,ink,16.5,.5,-1.8);
  cyl(.64,.48,.32,wood,16.5,1,-1.8);
  cyl(.1,.18,1.45,'#603e25',16.5,1.84,-1.8).rotation.x=.23;
  for(const [y,z,r] of [[2,-2.45,.73],[2.42,-1.24,.86],[2.96,-1.94,.86]]) {
    const branch=cyl(.06,.1,.96,'#603e25',16.5,y-.35,(z-1.8)/2);
    branch.rotation.x=z < -1.8 ? -.85 : .85;
    const crown=new THREE.Mesh(new THREE.IcosahedronGeometry(1,1),
      new THREE.MeshStandardMaterial({color:y>2.5?'#8dbf32':'#598b27',flatShading:true}));
    crown.scale.set(.65,.4,r); crown.position.set(16.5,y,z);
    crown.castShadow=true; S.add(crown);
  }
  soft(S,1,1.1,9,ink,17.4,.8,5.6);
  glow(.12,.09,9,16.87,.28,5.6);
  box(.24,4.5,7.9,'#101629',17.74,4,5.6);
  screen(7.62,4.26,17.6,4,5.6,side,cv(1024,576,landscape));

  // Facing sofas, coffee table and lamp.
  disc(3,.045,'#e4c6bf',13.6,.14,5.7);
  for(const sign of [-1,1]) {
    const z=5.7+sign*3;
    soft(S,4.5,.78,1.8,cream,13.6,.58,z,.32);
    soft(S,4.5,1.6,.58,cream,13.6,1,z+sign*.78,.27);
    for(const x of [11.6,15.6]) soft(S,.52,1.18,1.86,cream,x,.78,z,.22);
    for(const x of [12.8,14.35]) soft(S,.88,.9,.34,'#ffa931',x,1.39,z+sign*.36,.16).rotation.z=.18;
  }
  disc(.72,.65,wood,13.6,.5,5.7);
  disc(1.28,.16,oak,13.6,.9,5.7);
  disc(.19,.43,cream,13.6,1.2,5.7);
  disc(.42,.12,ink,16.9,.18,11);
  disc(.055,3.4,wood,16.9,1.85,11);
  cyl(.45,.7,.76,'#ffdb88',16.9,3.55,11,S,32);
  const lamp=new THREE.PointLight('#ffbd72',12,7);
  lamp.position.set(16.25,3.25,10.6); S.add(lamp);

  // Move both games forward when another desk row is needed.
  const z=front-3.9;
  soft(S,7,.06,5,'#e2c7c1',-2,.15,z);
  const tableX=-2, square=1.4/8;
  for(const side of [-1,1]) {
    const x=tableX+side*2.15;
    soft(S,1.9,.85,2,'#415582',x,.61,z,.4);
    soft(S,.8,1.75,2,'#415582',x+side*.66,1.1,z,.39).rotation.z=-side*.22;
    for(let file=0;file<8;file++) {
      const pieceZ=z+(file-3.5)*square;
      const color=side>0?ink:oak;
      const h=[.23,.27,.3,.36,.33,.3,.27,.23][file];
      cyl(.04,.075,h,color,tableX+side*3.5*square,1.31+h/2,pieceZ);
      cyl(.035,.065,.16,color,tableX+side*2.5*square,1.39,pieceZ);
    }
  }
  disc(.28,1,wood,tableX,.68,z);
  disc(1.1,.14,oak,tableX,1.23,z);
  const board=screen(1.4,1.4,tableX,1.31,z,0,cv(256,256,g=>{
    for(let i=0;i<64;i++) {
      g.fillStyle=(i+(i>>3))%2?ink:cream;
      g.fillRect(i%8*32,(i>>3)*32,32,32);
    }
  }));
  board.rotation.x=-Math.PI/2;
  // Keep the grips at the robots' bent-arm height.
  const gripY=1.07;
  for(const sign of [-1,1]) {
    for(const end of [-1,1]) box(.22,.71,.22,ink,6+end*1.8,.465,z+sign);
    box(4.5,.52,.14,wood,6,gripY-.14,z+sign*1.2);
    box(.14,.52,2.4,wood,6+sign*2.2,gripY-.14,z);
  }
  box(4.4,.16,2.4,'#176f69',6,gripY-.36,z);
  for(const [i,dx] of [-1.75,-1.25,-.79,-.34,.34,.79,1.25,1.75].entries()) {
    const x=6+dx;
    box(.055,.055,3.2,ink,x,gripY,z);
    for(const side of [-1,1]) {
      cyl(.06,.06,.26,ink,x,gripY,z+side*1.48,S,12).rotation.x=Math.PI/2;
    }
    for(const offset of [-.68,0,.68]) box(.15,.39,.18,i%2?cream:'#eb5935',x,gripY-.03,z+offset);
  }
}
