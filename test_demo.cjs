const assert=require('node:assert/strict'),fs=require('node:fs');
function element(){return {children:[],value:'',append(e){this.children.push(e)},replaceChildren(){this.children=[]}}}
const nodes={},document={getElementById:id=>nodes[id]??=element(),createElement:tagName=>({...element(),tagName})};
let yes=true;
const confirm=()=>yes;
eval(fs.readFileSync('CloudPilot.html','utf8').split('<script>')[1].split('</script>')[0]);
(async()=>{
 assert.equal(nodes.total.textContent,3);
 const button=(i,name)=>nodes.rows.children[i].children.find(b=>b.className==='actions').children.find(b=>b.textContent===name);
 const click=i=>nodes.rows.children[i].children.find(b=>b.className==='actions').children.find(b=>['Start','Stop'].includes(b.textContent)&&!b.disabled).onclick();
 assert.equal(button(0,'Stop').disabled,false);
 assert.equal(button(1,'Stop').disabled,true);
 assert.equal(button(1,'Start').disabled,false);
 await click(1);assert.equal(nodes.onCount.textContent,2);
 yes=false;await click(1);assert.equal(nodes.onCount.textContent,2);
 yes=true;await click(1);assert.equal(nodes.onCount.textContent,1);
 nodes.query.value='ubuntu';nodes.query.oninput();assert.equal(nodes.rows.children.length,1);
 nodes.filter.value='running';nodes.filter.onchange();assert.equal(nodes.rows.children[0].textContent,'No matching PCs');
 nodes.query.value='';nodes.filter.value='stopped';nodes.filter.onchange();
 nodes.all.checked=true;nodes.all.onchange();
 assert.equal(nodes['bulk-stop'].disabled,true);
 assert.equal(nodes['bulk-start'].disabled,false);
 await nodes['bulk-start'].onclick();
 assert.equal(nodes.onCount.textContent,3);
 assert.equal(nodes.capacity.textContent,'178 GiB');
 nodes.filter.value='';nodes.filter.onchange();
 assert.equal(nodes.filter.value,'');
 button(0,'Manage').onclick();
 assert.equal(nodes.rows.children[0].children.at(-1).className,'details');
 assert.match(nodes.log.textContent,/Simulated/);
 nodes.wizard??=element();nodes.wizard.showModal=()=>{};nodes.wizard.close=()=>{};
 button(0,'New PC like this').onclick();
 await nodes.configForm.onsubmit({preventDefault(){}});
 assert.equal(nodes.total.textContent,4);
 const manage=nodes.rows.children[0].children.at(-1);
 manage.children.find(b=>b.tagName==='section').children.find(b=>b.textContent.startsWith('Expand disk')).onclick();
 for(const v of [0,-1,1.5,16384]){
  nodes.gib.value=v;nodes.gib.oninput();assert.equal(nodes.reviewBtn.disabled,true);
 }
 nodes.gib.value=17;nodes.gib.oninput();assert.equal(nodes.growth.textContent,'64 + 17 = 81 GiB');
 nodes.gib.value=10;nodes.gib.oninput();
 await nodes.configForm.onsubmit({preventDefault(){}});
 assert.equal(nodes.capacity.textContent,'252 GiB');
 nodes.tools??=element();nodes.tools.showModal=()=>{};nodes.tools.close=()=>{};
 await nodes.newPC.onclick();
 const field=label=>nodes.fields.children.find(e=>e.textContent===label).children[0];
 assert.equal(field('Existing key pair').children.length,2);
 field('Operating system').value='Ubuntu 24.04 LTS'; field('Operating system').onchange();
 assert.equal(field('Existing key pair').children.length,3);
 field('VPC').value='vpc-two';field('VPC').onchange();
 assert.equal(field('Security group').value,'sg-two');
 await nodes.toolForm.onsubmit({preventDefault(){}});
 assert.equal(nodes.total.textContent,5);
 await nodes.bill.onclick();assert.match(nodes.money.textContent,/87.20/);
 document.documentElement={};document.querySelectorAll=()=>[];
 nodes.lang.onclick();assert.equal(document.documentElement.lang,'si');
 nodes.lang.onclick();assert.equal(document.documentElement.lang,'en');
 console.log('Demo checks passed')
})();
