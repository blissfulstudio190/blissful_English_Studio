// Run with Node and ImageMagick 7 from the repository root. These small strips
// let the browser request just the alternate views for the species on screen.
import {execFileSync} from 'node:child_process';

const output='static/garden',source='scripts/garden-source',size=128,columns=12;
function sheet(path,rows=5){
  const file=path+'.webp';
  const [width,height]=execFileSync('magick',['identify','-format','%w %h',file]).toString().split(' ').map(Number);
  const cell=width/6;
  if(!Number.isInteger(cell)||height!==cell*rows)throw Error('Expected six columns of square cells in '+file);
  const pixels=execFileSync('magick',[file,'-depth','8','rgba:-'],{maxBuffer:16<<20});
  return {pixels,width,cell};
}
const leaf=sheet(output+'/leaves',6),face=sheet(output+'/flowers'),bud=sheet(output+'/buds');
const cup=sheet(source+'/profiles'),petal=sheet(source+'/petals');

// Turn or fold across the diagonal midrib, keeping the petiole in place.
function blade(width,length,bend,tint){
  return [leaf,(x,y)=>{
    const along=((x-.085)-(y-.945))/2;
    const curve=bend*Math.sin(Math.PI*Math.max(0,Math.min(1,(along-.075)/.75)));
    const across=((x+y-1.03)/2-curve)/width;
    return [.085+along/length+across,.945-along/length+across];
  },tint];
}
// The centre of a face is halfway down the cell. Profiles and buds are
// registered at their calyx, so a narrow cup still joins the same stalk.
function flower(image,width=1,height=1,lean=0,tint=[1,1,1]){
  const base=image===face?.5:.95;
  return [image,(x,y)=>[.5+(x-.5-lean*(y-base))/width,base+(y-base)/height],tint];
}
const views=[
  blade(-1.02,.99,.006,[1.12,1.07,.98]),blade(.53,.96,.06,[.87,.95,1.1]),
  blade(-.81,.93,-.07,[1.04,1.05,1.06]),blade(-.36,.95,-.035,[.9,.94,1.06]),
  blade(.94,.96,.04,[1.18,1,.85]),
  flower(cup),flower(face,-.84,.95,-.105,[1.04,.97,.96]),
  flower(cup,-.86,1.02,.055,[.96,.94,1.06]),flower(cup,1,.88,0,[1.06,1.01,.92]),
  flower(cup,.65,1.02,-.13,[.97,1.01,1.12]),flower(bud,-.84,.96,0,[.96,.97,1.06]),flower(petal)
];

// Interpolate premultiplied colours so the transparent border of a petal
// picks up neither black nor a neighbouring flower at small sizes.
function pack(strip,species,slot,[{pixels,width,cell},map,tint]){
  const start=cell*(species%6+Math.floor(species/6)*width);
  for(let y=3;y<size-3;y++)for(let x=3;x<size-3;x++){
    const [u,v]=map((x+.5)/size,(y+.5)/size);
    const px=u*cell-.5,py=v*cell-.5;
    if(px<0||py<0||px>=cell-1||py>=cell-1)continue;
    const dx=px%1,dy=py%1,origin=start+Math.floor(px)+Math.floor(py)*width;
    const rgb=[0,0,0];
    let alpha=0;
    for(let j=0;j<2;j++)for(let i=0;i<2;i++){
      const pos=4*(origin+i+j*width),weight=(i?dx:1-dx)*(j?dy:1-dy)*pixels[pos+3];
      alpha+=weight;
      for(let channel=0;channel<3;channel++)rgb[channel]+=pixels[pos+channel]*weight;
    }
    if(!alpha)continue;
    const dest=4*(slot*size+x+y*columns*size);
    for(let channel=0;channel<3;channel++)strip[dest+channel]=Math.min(255,Math.round(rgb[channel]*tint[channel]/alpha));
    strip[dest+3]=Math.round(alpha);
  }
}
for(let species=0;species<30;species++){
  const strip=Buffer.alloc(columns*size*size*4);
  views.forEach((view,index)=>pack(strip,species,index,view));
  execFileSync('magick',['-size',columns*size+'x'+size,'-depth','8','rgba:-','-define','webp:method=5',
    '-quality','78',output+'/species-'+species+'.webp'],{input:strip});
}
