const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const path = require("node:path");
const base = process.argv[2];
const whole = process.argv.includes("--both");
const screens = process.argv.includes("--screens");
(async () => {
  if (screens) require('node:fs').mkdirSync(path.join(__dirname,'logs'),{recursive:true});
  const browser = await chromium.launch({executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome', headless: true});
  try {
    for (const width of [375, 1440]) {
      const page = await browser.newPage({ viewport: {width,height:900}, reducedMotion:'reduce' });
      const errors = [];
      page.setDefaultTimeout(4500);
      page.on('console', m => { if(m.type()==='error')errors.push(m.text()) });
      page.on('pageerror', e => errors.push(e.message));
      page.on('request', r => {if(!r.url().startsWith(base+'/') && !r.url().startsWith('data:')) errors.push(r.url())});
      page.on('response', r => {if(r.status()>=400)errors.push(r.status()+' '+r.url())});
      async function view(viewPath,name) {
        assert.equal((await page.goto(base+viewPath,{waitUntil:"networkidle"})).status(), 200);
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1),true,name+' overflow');
        if(screens)await page.screenshot({path:path.join(__dirname,'logs',name+'-'+width+'.png'),fullPage:true});
        console.log(width,name,await page.title());
      }
      await view('/dossier','dossier');
      await page.locator('#delta').getByText(/Surfacturation de 3,60/).waitFor();
      assert.match(await page.locator('#clauses').innerText(),/45 jours/);
      await page.locator('#review').getByText(/Atlas/).first().waitFor();
      await page.getByRole('button',{name:'Écarter cette offre'}).click();
      await page.getByText('Offre écartée pour cette version.').waitFor();
      await page.reload({waitUntil:'networkidle'});
      await page.getByText('Offre écartée pour cette version.').waitFor();
      await page.route('**/compare/a1',async route=>{
        const response=await route.fetch();
        const json=await response.json();
        json.comparables[0].offer.price_cents++;
        await route.fulfill({response,json});
      });
      await page.reload({waitUntil:'networkidle'});
      await page.getByText('Examen en attente.').waitFor();
      await page.unroute('**/compare/a1');
      await page.locator('#reviewRef').selectOption('c1');
      await page.getByText('Aucune offre à valider pour cette référence.').waitFor();
      await page.locator('#reviewRef').selectOption('a1');
      await page.getByText('Offre écartée pour cette version.').waitFor();
      await page.getByRole('button',{name:'Retenir pour examen'}).click();
      await page.getByText('Offre retenue pour examen. Aucune commande créée.').waitFor();
      await page.locator('#amount').fill('50,40');
      assert.equal(await page.locator('#delta').innerText(),'');
      await page.locator('#amount').press('Enter');
      await page.getByText('Montant conforme').waitFor();
      await page.locator('#question').fill("Quel délai de livraison ?");
      await page.locator('#question').press('Enter');
      await page.locator('#clauses').getByText(/Boreal · 5 jours/).waitFor();
      assert.match(await page.locator('#clauses').innerText(),/Cedar · À vérifier/);
      await page.locator('#question').fill('Quel taux de TVA ?');
      await page.locator('#terms').click();
      await page.waitForFunction(()=>document.querySelectorAll('#clauses article').length>=3);
      assert.doesNotMatch(await page.locator('#clauses').innerText(),/jours/);
      if(whole) {
        await view('/retail','retail');
        const row=page.locator('tr').filter({has:page.locator('[data-alternative="b1"]')});
        assert.match(await row.innerText(),/0,30 € de moins par lot/);
        assert.equal(await page.locator('[data-alternative="c1"]').count(),0);
        await page.locator('[data-filter=haute]').click();
        assert.equal(await page.locator('[data-filter=haute]').getAttribute('aria-pressed'),'true');
        assert.equal(await page.locator('[data-severity=moyenne]:visible').count(),0);
        await page.locator('[data-filter=all]').click();
        assert.ok(await page.locator('[data-severity]:visible').count()>=2);
        await view('/','achats');
        await page.locator('#question').fill("Puis-je remplacer a1 par c1 ?");
        await page.locator('#ask-button').click();
        await page.locator('#answer-panel.is-refusal').waitFor();
        await page.locator('#question').fill("Comparer a1 et b1");
        assert.ok(await page.locator('#answer-panel').isHidden());
        await page.locator('#ask-button').click();
        await page.locator('#answer-panel:not(.is-refusal)').waitFor();
        assert.match(await page.locator('#answer-text').innerText(),/30/);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
