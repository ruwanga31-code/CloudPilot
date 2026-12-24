const assert=require('node:assert/strict'),fs=require('node:fs');
function element(){return {children:[],value:'',append(e){this.children.push(e)},replaceChildren(){this.children=[]}}}
const nodes={},document={getElementById:id=>nodes[id]??=element(),createElement:element};
let yes=true;
const confirm=()=>yes;
eval(fs.readFileSync('CloudPilot.html','utf8').split('<script>')[1].split('</script>')[0]);
(async()=>{
 assert.equal(nodes.total.textContent,3);
 const click=i=>nodes.rows.children[i].children.at(-1).onclick();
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
 nodes.rows.children[0].children.at(-2).onclick();
 assert.equal(nodes.rows.children[0].children.at(-1).className,'details');
 assert.match(nodes.log.textContent,/Simulated/);
 console.log('Demo checks passed')
})();
