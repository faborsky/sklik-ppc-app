# Changelog

Verze aplikace je v `sklik/__init__.py` (`__version__`, SemVer). Formát vychází z [Keep a Changelog](https://keepachangelog.com/). Datum je vydání dané verze.

## [Nevydáno]

- **NOVÉ: e-mailová publika** (`retargeting.emails.*`): `retargeting-email-terms`, `retargeting-emails`, `retargeting-email-create`, `-update`, `-add` (`--file` / `--emails`), `-remove-emails`, `-clear`. Adresy se normalizují, deduplikují a posílají po 1 000, CLI je nikdy nevypisuje, jen počty (grunapavel-dev, #12).
  - Dávka odmítnutá kvůli běžícímu zpracování předchozí (`rus_process_is_already_running`) se zkusí znovu po 10, 20 a 40 s. Při jiné chybě CLI vypíše, kolik adres už odešlo.
  - Když kontrola podmínek e-mailového retargetingu nic nevrátí, bere se to jako nepřijaté.
  - README a skill doporučují `--file`, ať adresy zákazníků nekončí v historii shellu.

## [1.14.0] — 2026-12-27 — jednotné statistiky, správa umístění, cílení a lookalike publik, `budget-check` a `change-check`

Přispěli grunapavel-dev (#13, #15–#17, #19–#28, #30–#36) a bujnovskyf (#14).

### Statistiky včetně dneška

- **OPRAVENO: statistiky za dnešek.** Okno jen s dneškem končilo chybou `400` („current day statistics aren't wanted“), denní rozpad končící dneškem taky. Okno s celkovým součtem končící dneškem dnešek **potichu vynechalo**: výchozích „posledních 30 dní“ i `pulse` za 7 dní tak počítaly o den méně, než hlásily. `_fetch_report` teď pošle `includeCurrentDayStats: true`, kdykoli okno končí dneškem. Dnešek je neúplný den, `pulse` na to dál upozorní.

### Vyloučené weby kampaně: stav PŘED a úprava bez přepisu

- **`fenix-campaign-update`** si u vyloučených webů vždy nejdřív přečte současný seznam a vypíše stav PŘED a PO (`excludedUrlsBefore` v `--json`). Zápis totiž nahrazuje celý seznam a historie změn ve webu Skliku ho nezaznamenává, takže přepsaný seznam pak nejde dohledat.
- **NOVÉ: `--add-excluded-urls`** přidá weby k současnému seznamu (duplicity přeskočí), **`--remove-excluded-urls`** je odebere. `--excluded-urls` dál nahrazuje celý seznam.
- **`fenix-campaigns`** vypisuje vyloučené weby (sloupec `Excl` s počtem, v `--json` celý seznam). Dřív o ně výpis nežádal, takže vypadaly jako prázdné.

### Opravy `api.limits` s `--user-id` a `ad-update` u nativních reklam

- **OPRAVENO: `api.limits` se volá bez `userId`.** Limity patří přihlášení a s `--user-id` spravovaného účtu API vracelo `400`. Selhalo tím `api-limits` a chybová hláška z kontroly limitů se dostala i do výstupu `--json` jiných příkazů. Teď se limity čtou bez `userId` a selhání výstup nezmění, CLI pojede s výchozími limity.
- **OPRAVENO: `ad-update --status` u nativních (kombinovaných) reklam.** API bez typu reklamy vracelo `406 not_allowed_for_campaign_type`. Příkaz si typ nejdřív načte a pošle ho se stavem (u dynamických bannerů jako `dynamicBanner`); obrázkový banner odmítne s odkazem na `banner-update`.

### `account --user-id`, `--json` před příkazem, `retargeting-remove --rename-first`, typy aukce v `nakupy-campaigns`

- **OPRAVENO: `account --user-id` končil chybou 400** („Struct user cannot contain field 'userId'“). `client.get` se teď volá za login a spravovaný účet se vybere ze `foreignAccounts`; když tam není, příkaz skončí srozumitelnou chybou (ověřeno živě 9. 12. 2026).
- `--json` funguje i před příkazem (`sklik_cli.py --json campaigns`), dřív to argparse odmítl.
- `retargeting-remove --rename-first`: před smazáním publikum přejmenuje na „ZRUŠENO <název>“. Smazané publikum jinak název dál blokuje (`406 retargeting_list_name_unique`).
- `nakupy-campaigns` u typu aukce ukazuje i název z rozhraní: `offer` = „Vyhledávání“, `detail` = „Produkt - doporučené“ (ověřeno na jednom účtu 8. 12. 2026).

### Dokumentace: jednotka `pno`

- **DOKUMENTACE:** `pno` v `*-stats --json` (sloupec DRAK API) je v procentech (`7.44` = 7,4 %), kdežto `nakupy-stats` ho počítá jako zlomek 0-1 (`0.199` = 19,9 %). Upřesněno v CLAUDE.md a docs/api-notes.md, aby skripty nesrovnávaly obě čísla napřímo. Hodnoty se nemění (změna by rozbila stávající skripty).

### Síť u vylučujících slov, statistiky sestavy, `placement-stats`, kontrola textu reklam

- **NOVÉ: `--network fulltext|context` u `fenix-negatives`, `fenix-negative-add` a `fenix-negative-remove`.** Fénix 1.40.0 (13. 11. 2026) přiřazuje každé vylučující slovo k síti. Výpis síť ukazuje. **Mazání bez `--network` maže z obou sítí.** Kampaň přijme jen síť svého typu: obsahová kampaň odmítne `fulltext` chybou `403 network_not_allowed_for_campaign_type` (ověřeno živě 22. 11.).
- **OPRAVENO: `keyword-stats` a `ad-stats` s `--group-id` a `--granularity daily` padaly na `406`** („limit is 5000 and you are requiring 145000 data“). Limit platí pro entity × období. Report se teď počítá jen ze slov nebo reklam dané sestavy (restrikce `ids`, ověřeno živě: 24 slov sestavy místo ~15 000 v účtu) a stránka reportu se zmenšuje podle počtu období, což pomáhá všem statistikám s `--granularity`.
- **NOVÉ: `placement-stats`**: náklady, prokliky, konverze a hodnota po umístěních z reportu `patterns` (`--campaign-id`, `--group-id`, `--granularity`). Report `patterns` nepřijímá `ishContext`/`ishSum`, seznam sloupců je ověřený živě.
- **OPRAVENO: `ad-replace` hlásil `newAdId: null`, i když změna proběhla.** Když API změní jen URL, ID zůstane (ověřeno živě); výstup má teď `updatedInPlace: true` a `adId`.
- **NOVÉ: `ad-create` a `ad-replace` si inzerát po zápisu přečtou** a upozorní, když API některý text zahodilo nebo změnilo (`droppedFields`, varování na stderr).
- **OPRAVENO: `shop-items --product-detail` vypisoval `cpcToWin`.** Podle specifikace je to naše CPC na kartě produktu po modifikátoru pro desktop, ne CPC potřebná k výhře (na 30 položkách přesně `maxCpcSearch × 1,2` při modifikátoru +20 %). Sloupec se teď jmenuje `detailCpc`.
- `docs/api-notes.md`: změny Fénixu 1.35.0-1.41.0 (mimo jiné `regions: null` maže geotargeting, update kampaně odmítá `null` u vybraných polí, token pro službu `sklik`).

### Nákupy podle Fénixu 1.49-1.57: okna nad 31 dní, desetinné modifikátory

- **OPRAVENO: `nakupy-stats` s oknem delším než 31 dní** končilo `422` (limit API od Fénixu 1.49.0, 7. 12. 2026). Okno se teď rozdělí na úseky po 31 dnech a výsledky se sečtou. Řádky se slučují podle dimenzí, poměry (CTR, CPC, PNO, konverzní poměr, cena konverze) se přepočítají ze součtů. Ověřeno živě: říjen a listopad zvlášť dávají stejné součty jako sloučený dotaz.
- **Dokumentace:** `maxCpcMultiplier` může být od Fénixu 1.56.0 desetinné číslo, kdežto `campaign-update --device-bids` bere jen celá procenta, takže se hodnota musí před kopírováním zaokrouhlit.
- `fenix-campaigns --json` vrací i `biddingStrategy` (Fénix 1.57.0).

### Nákupy bez `premiseId` u účtu s jedním obchodem

- **Nákupy příkazy** (`feed-status`, `feed-diagnostics`, `nakupy-campaigns`, `nakupy-stats`, `shop-items`) si bez `--premise-id` a bez `SKLIK_FENIX_PREMISE` zjistí obchod samy ze Zboží kampaně účtu. Má-li účet obchodů víc, chyba je vypíše i s názvy kampaní. Hodí se hlavně s `--user-id`, kde jedno výchozí `SKLIK_FENIX_PREMISE` na přihlášení nesedí na všechny spravované účty.

### Správa lookalike publik

- **NOVÉ: `lookalike-update`** (název, popis, stav, přesnost, zdrojový seznam), **`lookalike-remove`** (s `--confirm`, jde vrátit) a **`lookalike-restore`**. Dosud šlo lookalike publikum jen založit.
- Tvar požadavků API přijalo (neexistující ID vrátí `retargeting_list_not_found`). Ostrý zápis zatím nebyl spuštěný naživo.

### `retargeting --detail`: velikost publik

- **NOVÉ: `retargeting --detail`** doplní k seznamům velikost publika (`users`), délku členství a podmínky URL přes `retargeting.lists.get` (po 100 ID). `retargeting.lists.list` velikost nevrací. DRTG seznamy návštěvníků produktů a seznamy z SEM konverzí API nevrací vůbec, jejich velikost ukáže jen webový Sklik.

### CPC a stav umístění, cílení a publik bez mazání

- **NOVÉ: `placement-update`, `targeting-update` (`--type interest|theme|intend`) a `retargeting-attached-update`** mění CPC, CPM a stav (aktivní / pozastaveno) umístění, položky cílení a publika napojeného na sestavu. Dřív to šlo jen smazat a založit znovu, a to u cílení naráží na `409 entity_already_exists`. `--default-cpc` / `--default-cpm` vrátí výchozí hodnotu sestavy.
- Ověřeno živě na pozastavené testovací sestavě. Všechny tři úpravy prošly a čtení je potvrdilo, test je uklizený.

### `--dry-run` u `campaign-create` a `campaign-update`

- **NOVÉ: `campaign-create --dry-run` a `campaign-update --dry-run`** pošlou stejný payload do `campaigns.check`. Sklik ho ověří a nic nezapíše. Chybu vrátí i s názvem pole, např. `campaign_dayBudget_is_too_low`. Ověřeno živě na testovací kampani: rozpočet ani kampaně se nezměnily.

### Statistiky účtu, publik a sitelinků

- **NOVÉ: `account-stats`**: statistiky celého účtu jedním voláním (`client.stats`), výchozí včetně Zboží. Ověřeno živě: součty sedí s `pulse` na korunu. Volitelně bez Zboží, vyhledávání nebo obsahu a rozpad podle konverzí.
- **NOVÉ: `retargeting-stats`**: výkon publik napojených na sestavy (náklady, prokliky, konverze, hodnota).
- **NOVÉ: `sitelink-stats`**: výkon sitelinků a popisků po přiřazeních ke kampaním a sestavám.
- Pozor na jednotky u `client.stats`: všechny peníze jsou tam v haléřích včetně hodnoty konverzí a `ctr` je v procentech. CLI je převádí na Kč.

### `budget-check`: kampaně omezené denním rozpočtem

- **NOVÉ: `budget-check`** najde kampaně omezené denním rozpočtem z výdeje proti rozpočtu: výdej ≥ `--threshold` % rozpočtu (výchozí 90) aspoň `--min-days` dní (2) z posledních `--days` (7, okno končí včerejškem). Webový Sklik ukazuje štítek „Nízký rozpočet“, API ho nevrací a `exhaustedBudgetShare` / `missImpressions` můžou u kampaní na stropu hlásit 0 (ověřeno živě). Kampaně se sdíleným rozpočtem se sčítají. Den nad 130 % rozpočtu značí, že se rozpočet v okně měnil (API nezná jeho historii).
- U každého rozpočtu vypíše i výsledky za okno (`cost_czk`, `conversions`, `conversionValue_czk`, `pno` jako zlomek 0-1) a pozná kampaň, která začala utrácet až v okně (`newInWindow`, `daysWithSpend`, `firstSpendDay`; hranice `--min-history`, výchozí 3 dny). Kampaň na stropu po dvou dnech nebo bez konverzí tak není důvod zvyšovat rozpočet.

### `change-check`: výsledky před a po změně a pojistka PNO

- **NOVÉ: `change-check --change-date D`** porovná kampaně (včetně Nákupů) a celý účet před změnou nabídek nebo rozpočtů (`--before-days`, výchozí 7) a po ní (do `--date-to`, výchozí včera). Čísla jsou za den, aby šla srovnat různě dlouhá okna. PNO počítá z `totalMoney` a `conversionValue` a v `--json` ho vrací jako zlomek 0-1 (sloupec `pno` z API je v procentech). Hlásí pojistku: kolik posledních dní po sobě je PNO nad `--pno-limit` (25 %), a při `--streak-days` (3) ji označí. Den s útratou bez hodnoty konverzí se počítá jako nad limitem.

### `fenix-group-update`

- **NOVÉ: `fenix-group-update`**: úprava sestavy přes Fénix (název, stav, max. CPC a CPM, frekvenční strop sestavy včetně minimálního odstupu zobrazení) s `--dry-run`.
- Ověřeno živě na pozastavené testovací sestavě: zápis názvu, CPC i stropu funguje. Dvě omezení API: **strop sestavy nejde odebrat** (Fénix `capping: null` vrátí 204 a nic nezmění, DRAK odmítne 0 i null) a **náhled se stropem končí HTTP 500**, proto `--dry-run` ověří jen ostatní pole a upozorní na to.

### Jednotné chování napříč příkazy

- **ZMĚNA: všechny statistiky mají stejné výchozí okno**, posledních 30 celých dní do včerejška. Dřív braly 30 dní zpátky od dneška a Nákupy každý příkaz jinak.
- **ZMĚNA: chyby jdou s `--json` vždy jako JSON na stdout.** Zhruba 40 hlášek (chybějící `--confirm`, špatná kombinace přepínačů, nenalezené ID) se dřív vypsalo jen jako text na stderr.
- Textový výpis statistik má u všech příkazů stejný tvar a ukazuje i hodnotu konverzí, pokud ji report má.
- Uvnitř: společné parsování přepínačů v `sklik/args.py`, lookalike publika ve vlastním modulu, seznamy sloupců reportů na jednom místě.

### Statistiky ve výpisech Fénixu a sitelinky účtu

Podle návrhu grunapavel-dev v #37, napsané znovu.

- **NOVÉ: `fenix-campaigns`, `fenix-groups` a `fenix-ads`** umí `--date-from` / `--date-to` (přidá statistiky) a `--where SLOUPEC:OP:HODNOTA`, které filtruje přímo API, např. `--where pno:gt:0.25 --where totalMoney:gt:1000`. Peníze se zadávají v Kč, `pno` a `ctr` jako zlomek.
- **NOVÉ: `fenix-sitelinks-account` a `fenix-sitelinks-account-set`**: sitelinky a popisky přiřazené celému účtu. Zápis nahrazuje celou sadu, proto vypíše stav PŘED a PO a chce `--confirm`.
- Naživo tady nevyzkoušené, chování API je podle ověření autora návrhu.

### `pulse`, limit požadavků, `keyword-set`, umístění a lookalike publika

- **ZMĚNA: `pulse` končí včerejškem** a srovnává jen celé dny; `--include-today` přidá i neúplný dnešek. V přehledu jsou i kampaně s opožděnými konverzemi bez zobrazení, mezi hlavními pohyby i kampaně, které přestaly utrácet. Okno sahající na dnešek ohlásí `todayWarning`.
- **ZMĚNA: `keyword-set --remove-others` chce `--confirm`** a prázdný `--keywords-json` odmítne vždy.
- **OPRAVENO: počítadlo limitu požadavků** má zámek a atomický zápis, souběžné procesy si už nepřepisují historii.
- **OPRAVENO: `placements`** nevypisuje odebraná umístění jako aktivní; `--include-deleted` je přidá označená.
- **NOVÉ: `lookalikes` a `lookalike-create`**: výpis (velikost, přesnost, zdroj) a založení podobných publik.
- **NOVÉ: `nakupy-item-stats`**: výkon Nákupů po produktech, i pro okna delší než 31 dní. Dny počítá v pražském čase, i když je počítač jinde.
- `run.sh` a `setup.sh` fungují i ve Windows (Git Bash). `ad-stats` u bannerů ukazuje typ místo `None | None`.

## [1.13.0] — 2026-11-06 — SEM konverze přes Fénix (`sem-*`) a kombinace publik (`retargeting-combination*`)

Obojí přispěl grunapavel-dev (PR #10 a #11, nabídka v issue #8).

### Přidáno

- **SEM konverze přes API Fénix** (PR #10): `sem-status`, `sem-conversions`,
  `sem-conversion-create`, `sem-conversion-update`, `sem-conversion-remove`
  (`--restore` obnoví). Na účtech se zapnutým SEM jsou DRAKové `conversions.*`
  zablokované. Každá SEM konverze zároveň založí retargetingový seznam, takže
  jdou udělat publika podle události a hodnoty (`--condition
  value:greater_than:1500`, částka v Kč, API ji dostane v haléřích). Create
  a update mají `--dry-run` s ověřením na straně API, remove chce `--confirm`.
  Stejný Fénix token jako `fenix-*`, bez `premiseId`. Odpovídá specifikaci
  Fénixu 1.36.4. Naostro ověřené jen čtení a `--dry-run` (od přispěvatele).
- **Kombinace publik** (PR #11): `retargeting-combinations` (`--detail` přidá
  skupiny seznamů a počet uživatelů), `retargeting-combination-create`
  (`--and` / `--or` / `--not`, každý výskyt je jedna skupina, skupiny se
  spojují přes AND), `-update` (název, popis, pozastavení), `-remove`,
  `-attach` / `-detach` k sestavě a `retargeting-combinations-attached`.
  Mazání a odpojení chtějí `--confirm`. Celý cyklus vytvoření, úpravy,
  připojení, odpojení a smazání je ověřený naostro.

### Testy

- Offline testy pro `sem-*` a kombinace publik. Test výpisu připojených
  publik nově podvrhuje velikost stránky, dřív při prvním běhu sahal na
  `api.limits`.

 — 2026-11-01 — příkazy `fenix-*`, popisky `callout-*`, opravy `negative-remove`, `suggest-stats`, HTTP 429 a skrytí tajných parametrů URL feedu

Vydání spojuje dva příspěvky od Ivety Dudové (PR #2 a #9: příkazy `fenix-*`,
úpravy kampaní a reklam přes Fénix, PR #5: popisky) s opravami nahlášenými
v issues #3, #4, #6 a #7. Verze 1.11.0 samostatně nevyšla, její obsah je níže
a je součástí tohoto vydání.

### Opraveno

- **`negative-remove` po změně DRAKu 11.27.0 (14. 9. 2026) nefungoval** (#3).
  `keywords.negative.remove` od té verze nebere ID, ale `groupId` a seznam
  `{name, matchType}`, a maže trvale (`keywords.negative.restore` zmizelo).
  Nově `negative-remove --group-id X --name "…" --match-type … --confirm`.
  `--keyword-id` zůstává: CLI záznam nejdřív dohledá a smaže podle textu
  a typu shody. `--match-type` bere i krátké tvary `broad`/`phrase`/`exact`,
  ve kterých typ vrací `negatives`. Kampaňová negativa maže
  `fenix-negative-remove`.
- **`negative-add` a `negative-add-batch` hlásily „ID ?“ a 0 přidaných**,
  protože `keywords.negative.create` už nevrací `negativeKeywordIds`. Teď
  hlásí počet odeslaných slov (dávka je všechno, nebo nic), v `--json` jako
  `added`.
- **`suggest-stats` nad 100 dotazů padal** na `406 Number of provided queries
  exceeds limit of 100` (limit od DRAKu 11.19.0) (#7). Dotazy se posílají po
  stovkách a výsledky se spojí.
- **HTTP 429 bez JSON těla končil chybou „non-JSON response“** (#7). Od DRAKu
  11.24.3 přichází překročení limitu i jako HTTP 429, někdy bez těla. Teď
  projde stejným čekáním a opakováním jako 429 v těle odpovědi.
- **`feed-status` vypisoval URL feedu i s přístupovým klíčem** (#6), např.
  `?hash=…`, a to v terminálu, v `--json` i v přepisu konverzace s Claude Code.
  Hodnoty parametrů jako `hash`, `token`, `key`, `secret`, `auth`, `password`,
  `signature` (i s předponou, např. `feed_token`) a přihlašovací údaje v URL
  jsou nahrazené `***`. Doména, cesta a názvy parametrů zůstávají.

### Přidáno

- **Popisky jako samostatné příkazy** (#4, PR #5): `callouts`,
  `callout-create`, `callout-remove`, `callout-assign` (nahradí popisky,
  ponechá sitelinky; `--dry-run`) a `callouts-assigned`. Popisek je v DRAKu
  sitelink bez URL (changelog DRAKu 10.2.0), CLI je přesto drží odděleně.
  `sitelink-update` popisek odmítne, protože URL by z něj udělala sitelink.

### Změněno

- **`sitelink-assign` ponechá přiřazené popisky.** API má pro sitelinky
  a popisky jednu sadu a `set` ji přepisuje celou. Dřív tak přiřazení
  sitelinků potichu smazalo popisky, teď je příkaz pošle znovu (zrcadlo
  `callout-assign`). `--sitelink-ids ""` odpojí jen sitelinky. V `--json`
  přibylo `keptCallouts`.

### Testy

- Nová offline sada `tests/` (stdlib `unittest`, bez sítě a bez nových
  závislostí): tvary požadavků `negative-remove`, dělení `suggest-stats`,
  429 bez těla, maskování URL feedu, sitelinky × popisky, `Retry-After`
  a 204 u Fénixu, data kampaní. Spuštění:
  `python -m unittest discover -s tests`.

### Úpravy kampaní a reklam přes API Fénix 1.34.0 (PR #9)

Při zakládání obsahových kampaní chyběly tři věci: konec kampaně, frekvenční
strop kampaně a konec bannerů. Šly nastavit jen ve webovém Skliku nebo vlastním
skriptem. Příčina:

- **DRAK** datum začátku a konce kampaně umí (`campaigns.create` /
  `campaigns.update`, `startDate` / `endDate`, v update `null` = smazat), CLI
  ho ale jen četlo.
- **DRAK** frekvenční strop kampaně nemá vůbec (jen strop sestavy
  `maxUserDailyImpression`) a banner ani reklama v něm datum nemají.
- **Fénix** od specifikace 1.34.0 umí obojí (`PATCH /sklik/campaigns/{id}/`
  s objektem `capping`, `PATCH …/ads/{adId}/` s `startDate` / `endDate` u všech
  typů reklam). CLI úpravy přes Fénix nebalilo vůbec.

#### Přidáno

- **`fenix-campaign-update`**: stav, název, denní a celkový rozpočet (Kč),
  začátek a konec (`YYYY-MM-DD`, `none` smaže), frekvenční strop kampaně
  (`--capping-max`, `--capping-period daily|weekly|monthly|whole`,
  `--capping-min-delay`, `--capping-min-delay-period`, `--no-capping`) a
  vyloučené weby (`--excluded-urls`, nahrazuje celý seznam;
  `--no-excluded-urls`). Typ kampaně, který API v těle vyžaduje, si příkaz
  dohledá, nebo ho vezme z `--type`.
- **`fenix-ad-update`**: stav, začátek a konec u libovolného typu reklamy
  včetně bannerů, u banneru a brandingu i název. Bere víc `--ad-id` z jedné
  sestavy; typy dohledá jedním výpisem sestavy. Když API reklamu místo úpravy
  nahradí novou (200 s novým `id`), výstup to hlásí v `replaced`.
- Oba příkazy mají `--dry-run` = `dryRun=true`, API požadavek ověří a nic
  nezmění.
- DRAK `campaign-create` / `campaign-update`: `--start-date`, `--end-date`
  (v update `none` datum smaže).
- `fenix-campaigns` vypisuje začátek, konec a frekvenční strop, `fenix-ads`
  začátek a konec.

#### Ověření

- Stejné požadavky, jaké příkazy posílají, prošly 22. 10. 2026 na živém účtu
  vlastním skriptem: `PATCH` kampaně typu `context` s `endDate` a
  `capping {maxImpressions, maxImpressionsPeriod: daily}`, `PATCH` bannerů
  s `endDate`, kontrolní výpis s `ids` a `capping.maxImpressions`. Samotné
  příkazy jsou otestované proti specifikaci 1.34.0 s podvrženými odpověďmi.
- Neověřeno naživo: `--start-date`, `--no-capping`, `--excluded-urls`,
  `--total-budget`, `--dry-run` u úprav, `fenix-ad-update` u jiných typů než
  banner, DRAKové `--start-date` / `--end-date`.

#### Co API neumí ani teď

- Vyloučení dezinformačních webů: přepínač není v DRAKu ani ve Fénixu 1.34.0.
  Jde jen vlastním seznamem přes `--excluded-urls`.
- Volba konverzí pro konkrétní kampaň: Fénix má
  `/sklik/event-measurement/conversions/`, ale žádné pole, které by konverzi
  přiřadilo kampani.

## [1.11.0] — nevydána samostatně, součást 1.12.0 — API Fénix 1.30.0: příkazy `fenix-*` (kampaně, sestavy, inzeráty, vylučující slova), `Retry-After` a volitelně tokeny ve správci hesel

Fénix od verze 1.26.1, proti které vznikla podpora Nákupů, dorostl o správu
kampaní. Appka ho teď umí použít i mimo Nákupy. DRAK zůstává výchozí cesta:
Fénix 1.30.0 nemá klíčová slova, návrhy klíčových slov ani report
vyhledávacích dotazů.

Každý požadavek (metoda, cesta, query parametry, tělo) je zkontrolovaný proti
OpenAPI specifikaci 1.30.0. Část je navíc ověřená na živém účtu (2. 10. 2026),
část ne — a u Nákupů se specifikace ve dvou polích spletla (viz 1.10.1), takže
na tom rozdílu záleží:

**Ověřeno na živém účtu:**

- `fenix-me` (uživatel, `actor`, seznam oprávnění), `fenix-accounts` (účet bez
  propojených účtů vrací prázdný seznam).
- `fenix-credit` vrací stejné číslo jako `credit` nad DRAKem → **koruny**.
- `fenix-campaigns`: prázdný účet vrací prázdný seznam; kampaně založené přes
  DRAK pak vypíše se `status: suspend` a `budget.dayBudget: 3000` u rozpočtu
  30 Kč → **haléře**.
- `fenix-groups`: `cpc: 300` u nabídky 3 Kč → **haléře**.
- `fenix-negatives --campaign-id` vypsal 33 vylučujících slov kampaně zapsaných
  přes DRAK (`negative-add-batch --campaign-id`). Typ `negativeBroad` z DRAKu
  vrací jako `negative` → volná shoda se ve Fénixu opravdu jmenuje `negative`.
- ID kampaní a sestav jsou v obou API stejná.
- `fenix-campaign-create --dry-run`: platný požadavek API přijme
  (`{"items": []}`) a nic nezaloží (zkontrolováno výpisem přes obě API);
  s `--day-budget 0` odpoví `422` a pojmenuje pole (`budget.dayBudget`).

**Neověřeno, jen podle specifikace:** jakékoli zakládání bez `--dry-run`,
`--dry-run` u sestavy a inzerátu, `fenix-negative-add`, `fenix-negative-remove`,
`fenix-ads`, `fenix-negatives --group-id`, úpravy příkazů pro Nákupy a čekání
podle `Retry-After` (to je vyzkoušené jen na podvržených odpovědích).

### Přidáno

- **Skupina příkazů `fenix-*`** (stejný token jako Nákupy, bez `premiseId`):
  - čtení: `fenix-me` (za koho token jedná a jaká má oprávnění),
    `fenix-credit`, `fenix-accounts` (účty dostupné tokenu, ID pro
    `--user-id`), `fenix-campaigns`, `fenix-groups`, `fenix-ads` a
    **`fenix-negatives`** — ten vypíše i vylučující slova **na úrovni kampaně**,
    která DRAK umí jen zapsat;
  - zápis: `fenix-campaign-create`, `fenix-group-create`, `fenix-ad-create`
    (ETA), `fenix-negative-add`, `fenix-negative-remove` (vyžaduje `--confirm`).
- **`--dry-run` u zakládání** kampaní, sestav a inzerátů posílá `dryRun=true`:
  API požadavek ověří a nic neuloží.
- **Nová kampaň se zakládá pozastavená** (`status: suspend`), dokud nepřidáš
  `--status active`.
- `feed-status` ukazuje ID feedu (pole `id`, ve specifikaci od 1.27.0).
- **Volitelně: tokeny ve správci hesel místo v `.env`.** Nový skript
  `run-op.sh` spustí appku přes 1Password CLI (`op run`): v `.env` jsou jen
  odkazy `op://trezor/položka/pole` a skutečný token se dosadí do prostředí
  jednoho procesu. Dlouhodobý token tak neleží na disku v čistém textu.
  Krátkodobé přihlášení (session DRAKu, access token Fénixu) se do
  `.session_cache_*.json` a `.fenix_cache_*.json` ukládá dál. Stejný princip
  funguje s čímkoli, co umí nastavit proměnné prostředí; návod je v README.
  **Přihlášení tokenem v `.env` přes `./run.sh` se nemění** — `run.sh` ani
  `setup.sh` se nezměnily a `op` není závislost.
- Když v tokenu zůstane nevyřešený odkaz `op://…` (spuštění přes `./run.sh`
  místo `./run-op.sh`), appka skončí srozumitelnou chybou dřív, než cokoli
  odešle. Dřív by odkaz poslala do API jako token.

### Opraveno (kontrola existujícího kódu proti specifikaci 1.30.0)

Požadavky, které posílají příkazy pro Nákupy, specifikaci 1.30.0 odpovídají
beze změny. Rozdíly byly na straně klienta:

- **Engine ignoroval hlavičku `Retry-After`.** Po `429` čekal vlastních
  3/6/9 s. Teď čeká přesně tak dlouho, jak API řekne; vlastní odstup použije
  jen když hlavička chybí. Čekání delší než 120 s odmítne a řekne proč.
- **`shop-items --all` stránkoval rychleji, než endpoint dovoluje.** Specifikace
  dává `GET /nakupy/shop-items/` limit 1 požadavek za sekundu, CLI mezi
  stránkami čekalo 0,6 s a spoléhalo na opakování po `429`. Nově 1,1 s.
- **`feed-status` tiskl `None`** u feedu bez denního limitu stahování. `null`
  v poli `maxFeedDownloadsPerDay` znamená „stahuje se tak často, jak to jde“.
- **Engine neuznával odpověď `204`.** Stávající příkazy ji nedostávají, ale
  zápisové endpointy Fénixu ji vrací běžně.
- Dokumentace tvrdila, že Fénix nemá zveřejněný limit požadavků. Má: 5 za
  sekundu, některé endpointy Nákupů míň (`docs/api-notes.md`).
- Chybová hláška Fénixu teď i v lidském výstupu jmenuje pole a důvod
  (`budget.dayBudget: Invalid field value`); dřív byl detail jen v `--json`.
- Když přihlášení k Fénixu selže a odpověď API by obsahovala odeslaný refresh
  token, appka odpověď do chybového výstupu nepropíše. Pojistka: takovou
  odpověď jsme neviděli.

### Na co si dát pozor

- **`--dry-run` u `fenix-negative-add` a `fenix-negative-remove` nic neověřuje.**
  Endpointy vylučujících slov parametr `dryRun` nemají. Přepínač proto jen
  vypíše požadavek a nic neodešle.
- **Vylučující slova nemají ve Fénixu ID.** Mažou se textem a typem shody a
  smazání je trvalé. Volná shoda se jmenuje `negative` (v DRAKu
  `negativeBroad`; příkazy přijmou obojí).
- **`--json` u příkazů `fenix-*` vrací částky v haléřích** (syrová odpověď API),
  kdežto `campaigns --json` a `groups --json` vrací koruny. Přepínače
  `--day-budget`, `--cpc` a `--cpm` berou koruny v obou rodinách příkazů.
- Otevřené nejasnosti specifikace (co vrací výpis bez parametru `a`, jednotka
  `agencyLimit`, význam `maxCpcMultiplier` u kampaní) jsou sepsané v
  `docs/api-notes.md`.
- **Otevřené na straně DRAKu:** u sestav, kde Fénix vrací `cpc: 300`, vypsal
  `groups --json` `maxCpc: null`. Název sloupce odpovídá dokumentaci DRAKu,
  příčina není známá (`docs/api-notes.md`). Nabídku sestavy zatím čti přes
  `fenix-groups`.

## [1.10.1] — 2026-09-07 — oprava jednotek u nákupních kampaní (rozpočet 100× vyšší, obrácené modifikátory)

Verze 1.10.0 se u dvou polí spolehla na OpenAPI specifikaci Fénixu a ta lže.
Ověřeno proti živému účtu (stejná kampaň přečtená naráz přes Fénix i DRAK) —
díky za doložení patří opět [ArkAngelMichael](https://www.arkangelmichael.cz/).
Týká se to jenom výpisu `nakupy-campaigns`; statistiky, feed ani položky
obchodu se nemění.

### Opraveno

- **`nakupy-campaigns` ukazoval denní rozpočet 100× vyšší** — kampaň s 250 Kč
  se vypsala jako 25 000 Kč. `budget.dayBudget` je v haléřích, přesně jako
  všude jinde ve Skliku (a jako sousední `exhaustedDayBudget`); specifikace u
  něj tvrdí koruny a sama si dvě schémata dál protiřečí („in hellers").
  Endpoint nákupních kampaní podává hodnotu rovnou z DRAKu: Fénix vrátí
  `25000` a DRAK pro tutéž kampaň taky `25000` haléřů = 250 Kč.
- **Modifikátory nabídek se tiskly obráceně.** `maxCpcMultiplier` navzdory
  jménu **není** násobič se základnou 100 %, ale znaménkové procento se stejnou
  konvencí jako DRAK: `0` = beze změny, `+20` = +20 %, `-100` = umístění
  vypnuté. Živá data (`seznam +10`, `zbozi -25`, `tablet -50`,
  `multimedia -100`) sedí 1:1 na `devicesPriceRatio` téže kampaně v DRAKu —
  a násobič nikdy nemůže být `-100`. Hodnota se tedy mezi `nakupy-campaigns`
  a `campaign-update --device-bids` **přepisuje beze změny**; dřívější rada
  odečíst 100 by nastavila úplně jinou nabídku.
- **Umístění bez nastaveného modifikátoru se v odpovědi vůbec nevrací** — není
  tam s hodnotou `100`, prostě chybí. Dokumentace i výpis to teď říkají
  nahlas, aby se nikdo (ani agent) neptal na „neutrální hodnotu", která nikdy
  nepřijde.

Poučení do dokumentace: u Fénixu má přednost živá odpověď před specifikací —
`/nakupy/campaigns/` je průchodka na DRAK a drží jeho konvence, zatímco
statistiky a CPC u položek feedu opravdu jsou koruny.

## [1.10.0] — 2026-09-07 — API Fénix: Seznam Nákupy (feed, diagnostika, statistiky podle umístění) 🛒

U nákupních kampaní byla appka až dosud poloslepá: DRAK, na kterém stojí zbytek
CLI, vidí u Seznam Nákupů (dřív Zboží.cz) jen agregát na úrovni kampaně a sestavy
— ne feed, ne jednotlivé produkty, ne rozpad výkonu podle umístění. Diagnostika
typu „proč nám ta nákupovka nejede" tak končila ve webovém rozhraní.

Nová skupina příkazů **Nákupy / feed** to doplňuje přes **API Fénix**
(`api.sklik.cz/v1`) — novější REST rozhraní Seznamu určené právě pro Nákupy.

**Za nápad, průzkum API a první funkční implementaci děkuji uživateli
[ArkAngelMichael](https://www.arkangelmichael.cz/)** — přišel s hotovým modulem
i s poznatky o tom, jak se Fénix chová v praxi (asynchronní reporty, 425 „ještě
se to peče"). Verze v appce je jeho práce přepsaná do konvencí projektu a
prověřená proti OpenAPI specifikaci Fénixu.

### Přidáno

- **`feed-status`** — URL feedu, čas posledního úspěšného importu, kolikrát denně
  se smí stahovat.
- **`feed-diagnostics`** — zdraví nabídek: kolik je OK / s chybou / neviditelných
  / „lze vylepšit" / bez kategorie (počty i procenta). Servírování blokují jen
  *chyba* a *neviditelné*; „lze vylepšit" znamená chybějící nepovinná data.
- **`nakupy-campaigns`** — nákupní kampaně **včetně modifikátorů nabídek** podle
  webu (seznam / zbozi / partner), zařízení a typu aukce (detail / nabídka).
  Tyhle hodnoty přes DRAK vůbec nejdou přečíst.
- **`nakupy-stats`** — statistiky rozpadlé přes
  `--split webType,deviceType,productType,conversionId` nebo `--by-category`,
  s `--granularity`. Asynchronní report (POST → čekání na `/sklik/reports/{id}`),
  vrací i souhrnný řádek `sums`.
- **`shop-items`** — položky feedu: párování na produkt, CPC po položce a
  s `--product-detail` i pozice v aukci a CPC potřebná na výhru TOP pozice.
  `--all` prochází celý feed přes kurzorové stránkování.
- **`sklik/fenix.py`** — samostatný engine: vlastní autentizace
  (`SKLIK_FENIX_REFRESH_TOKEN` → hodinový access token v
  `.fenix_cache_<account>.json`), per-účet stejně jako DRAK, podpora `--user-id`
  (Fénix bere spravovaný účet už při vydání tokenu), kurzorové stránkování,
  vlastní odstup mezi voláními a backoff na 429.

### Na co si dát pozor (jiné konvence než zbytek appky)

- **Peníze jsou v Kč, ne v haléřích.** Fénix posílá částky jako desetinná čísla
  v korunách — nesmí se hnát přes `_format_money` / `_convert_stats_to_czk`.
  Výjimka uvnitř Fénixu: `exhaustedDayBudget` u kampaně je v haléřích.
- **`maxCpcMultiplier` je násobič v procentech, ne přirážka.** 100 % = beze změny,
  120 % = +20 %. DRAK má u `campaign-update --device-bids` opačnou konvenci
  (0 = beze změny) — mezi oběma je posun o 100 bodů. Appka to při výpisu
  převádí a píše obojí.
- Modifikátory podle **webu a typu aukce jde přes API jen číst** — zapsat je lze
  pouze ve webovém rozhraní Skliku. Podle **zařízení** zapisuje DRAK
  (`campaign-update --device-bids`).
- CTR a PNO se v lidském výstupu **dopočítávají** z kliků/impresí a útraty/hodnoty
  konverzí; sloupce `ctr` a `pno` z API jdou nedotčené do `--json`. Fénix nikde
  nedokumentuje, jestli jsou to zlomky nebo procenta, a špatný odhad by je
  posunul 100× (přesně ta chyba, co v appce byla u `ctr` a `conversionValue`).

## [1.9.0] — 2026-08-20 — Výpisy vrací kompletní data (konec tichého usekávání) 📄

Appka četla z API vždycky jen **první stránku** a tvářila se, že je to celý účet.
Nahlásil to student kurzu AI First na výpisu kampaní; kontrola ukázala, že stejný
strop měl každý výpis v appce. **Nejde o kosmetiku — na Jindrově vlastním účtu měl
`ads` 521 inzerátů a vypisoval jich 500.**

- **FIX: `campaigns` bralo z API jen prvních 100 kampaní** (`limit: 100, offset: 0`)
  a `--status` filtroval **až nad touhle useknutou stovkou** — takže `--status active`
  a `--status suspend` dohromady nikdy nedaly víc než 100 řádků. Účet se 130 kampaněmi
  o 30 z nich tiše přišel; API na to neupozorní (v odpovědi není celkový počet).
- **FIX: stejný strop v dalších výpisech** — `groups`, `ads`, `banners` a `banner-download`
  po 500 řádcích, `keywords` a `negatives` po 5000. Nově se všechny stránkují až do konce.
- **FIX: `campaign-update` hledal typ kampaně v seznamu prvních 100 kampaní** — u většího
  účtu tedy úprava kampaně #101 a dál skončila hláškou „Campaign not found", i když
  kampaň existovala. Teď se ptá přímo na to jedno ID (levnější **a** správné).
- **FIX: statistiky se usekávaly na 5000 řádcích.** `readReport` víc než `statsDataLimit`
  nevrátí a CLI si o zbytek neřeklo — u velkých účtů (`keyword-stats`, `search-queries`,
  výpisy umístění) prostě chyběl konec dat. Report se teď dočte celý, uživatelský
  `--limit` funguje dál jako strop.
- **Jak to funguje:** stránkování je centrálně v enginu — `api._fetch_all()` pro `*.list`
  a `reports._read_report_rows()` pro reporty; velikost stránky se bere z `api.limits`
  (`statsDataLimit`, obvykle 5000), takže se sama přizpůsobí účtu. Runaway pojistka na
  200 000 řádků **hlásí useknutí na stderr** — appka už nikdy nevrátí neúplný seznam mlčky.
- **FIX: `search-queries --campaign-id/--group-id` filtrovalo až nad useknutým reportem** —
  úplně stejná past jako u `campaigns --status`: přečetlo se prvních `--limit` řádků z celého
  účtu a teprve na nich se hledala daná kampaň. Na testovacím účtu tak jedna kampaň místo
  **124** dotazů ukázala 6. Nově se při filtru čte celý report a `--limit` ořezává až výsledek
  (lidský výstup pak píše `showing first N of M`).
- **Odolnost proti 413:** `retargeting-attached` posílal ID všech sestav v jednom poli;
  na velkém účtu by přetekl per-call limit. Teď se dotazuje po dávkách.
- **Zjištěno při testování stránkování reportů:** v `readReport` jsou `offset`/`limit`/`totalCount`
  v jednotkách **entit, ne vrácených řádků**. U reportu vyhledávacích dotazů (`queries`) to není
  totéž — vrací všechny dotazy klíčových slov na dané stránce, takže žádost o 5 klíčových slov
  vrátí 6 řádků a 138 klíčových slov dá 127 řádků dotazů. Stránkovat podle počtu řádků by data
  duplikovalo; appka proto posouvá offset o velikost stránky. Popsáno v `docs/api-notes.md`.
- **Cena:** velký účet znamená víc requestů na jeden výpis (20 000 klíčových slov = 4 volání).
  Request-budget to hlídá jako dřív; při skriptování nevoláním výpisy zbytečně dokola.
- **Kontrola zbytku appky:** metody, které stránkovací parametry vůbec nemají
  (`conversions.list`, `sitelinks.list`, `retargeting.lists.list`, `sharedbudgets.list`,
  `images.constraints.list`), vrací všechno v jednom volání — tam problém není.
  Ověřeno živě: offsety se nepřekrývají a stránkovaný i nestránkovaný běh vrací
  identická data (kampaně, klíčová slova i report po 2/5/7 řádcích na stránku).

## [1.8.1] — 2026-08-20 — Cílení kampaní opraveno: geo, modifikátory zařízení, rozvrh 🎯

Celá trojice přepínačů pro cílení kampaní posílala do API špatné datové tvary, takže
**žádný z nich nikdy nefungoval** — vždycky skončil chybou `400 Bad arguments`. Nahlásil
student kurzu AI First (`--regions`); zbylé dvě chyby vyplavala kontrola zbytku téhle
rodiny přepínačů proti dokumentaci API a živé ověření přes `campaigns.check`.

- **FIX: `--regions` posílalo holá čísla místo structů.** API čeká
  `[{"predefinedId": 100001}, …]`, CLI posílalo `[100001]` → `400 Parameter
  campaigns[0].regions[0] must be struct, not int`. Geo cílení tedy nešlo nastavit
  vůbec — ani při `campaign-create`, ani při `campaign-update`.
- **FIX: `--device-bids` posílalo desetinná čísla.** Hodnoty se parsovaly přes `float()`,
  takže i `0:-30:-30:-100` odešlo jako `0.0/-30.0/…` → `400 … devicesPriceRatio.desktop
  must be int, not double`. Nově jdou jako celá čísla; desetinný vstup (`-30.5`) CLI
  odmítne s vysvětlením místo záhadné chyby z API.
- **FIX: `--schedule-json` byl dokumentovaný v tvaru, který API odmítá.** README i nápověda
  ukazovaly `{"daySchedule":[{"value":[…]}, …]}` — což je tvar, v jakém API rozvrh **vrací**,
  ne v jakém ho přijímá (`400 … schedule must be array or nil, not struct`). Zápis chce
  **7 polí po 24 hodnotách 0–100** (`[[0,…,100,…], …×7]`, týden od pondělí). CLI teď přijme
  oba tvary a převede, `null` rozvrh smaže, a špatný počet dní/hodin odchytí lokálně
  (dřív z toho bylo `406 campaign_invalid_schedule_size`).
- **Zrušení geo cílení přes API nejde** — a `--regions ""` to dřív tiše slibovalo. API
  odmítá prázdné pole (`400 Array cannot be empty`) i `nil` (`400 … regions cannot be nil`),
  takže regiony jde odebrat jedině ve webovém rozhraní Skliku. CLI to teď řekne rovnou
  místo odeslání payloadu, který vždycky spadne. Nastavení regionů navíc **nahrazuje
  celou sadu**, což je nově v dokumentaci.
- **Kontrola zbytku appky:** všechny ostatní zapisované payloady byly porovnány s oficiální
  dokumentací API metod (structy vs. skaláry, int vs. double). Další chybu stejného druhu
  nenašla — peněžní hodnoty jdou do API vždy přes `_czk_to_halere()` jako `int`, ostatní
  číselné přepínače jsou `type=int`. Ověřen i tvar `--conditions-json`
  (`retargeting-create`), který dosud nikde nebyl popsaný.
- **Dokumentace:** `docs/api-notes.md` má nově u kampaňového cílení explicitně **zápisový vs.
  čtecí tvar** všech tří polí (liší se u regionů i rozvrhu) a poznámku, že **`campaigns.check`
  ověří payload zadarmo** — stejné vstupy jako create/update, žádný zápis, jedno volání.
  Do `CLAUDE.md` přibylo pravidlo kontrolovat tvar payloadu při každé změně zápisu.

## [1.8.0] — 2026-08-11 — Win rate, granularita statistik a oprava zobrazení CTR 📊

- **NOVÉ: `winRate` ve statistikách sestav** (`group-stats`) — podíl vyhraných aukcí.
  Do teď nebyl v CLI vůbec dostupný, přestože ho API vrací; jediné, co se dalo číst,
  byly `ish`/`ishSum`/`missImpressions`, které jsou u obsahových kampaní konstantní
  a nenesou informaci. **Existuje jen na sestavách** — kampaně, klíčová slova ani
  inzeráty ekvivalent nemají.
- **NOVÉ: `--granularity {total,daily,weekly,monthly,quarterly,yearly}`** u `campaign-stats`,
  `group-stats`, `keyword-stats` a `ad-stats`. Dvoukrokový report to uměl už dřív, ale
  CLI to nevystavovalo — denní řadu šlo dosud získat jen voláním po jednom dni.
  U ne-`total` granularity přibude v lidském výstupu datum období.
- **NOVÉ statistické sloupce** tam, kde je API pro danou entitu zná: `exhaustedBudgetShare`
  (podíl dne s vyčerpaným rozpočtem — jemnější než binární `exhaustedBudget`),
  `impressionMoney` / `clickMoney` (rozpad útraty), `avgCpt`, `underForestThreshold`,
  `stoppedBySchedule`.
- **NOVÉ: `adSelection` (rotace reklam) ve výpisu `campaigns`** — sloupec `Rotation`
  v lidském výstupu a klíč v `--json`. Nastavit ji šlo dosud přes `--ad-selection`,
  ale přečíst zpátky ne.
- **FIX: CTR se v lidském výstupu tisklo 100× menší.** API vrací `ctr` jako podíl
  (0,0073), CLI ho tisklo jako procento → `CTR: 0.01%` místo `0.73%` v `campaign-stats`,
  `group-stats`, `keyword-stats`, `ad-stats` a `search-queries`. `pulse` a `account`
  si CTR počítají samy, ty postižené nebyly. **`--json` výstup se nemění** (`ctr`
  zůstává podílem) — na jeho tvaru stojí navazující automatizace.
- **FIX: `avgCpt` se nepřevádělo z haléřů** na Kč jako ostatní peněžní sloupce.
- **FIX: `sitelinks` padalo na `TypeError`**, když měl odkaz prázdnou URL — API vrací `url: null`
  a `.get("url", "")` proti `None` nechrání (klíč existuje, default se nepoužije). Nalezeno při
  regresním testu této verze. ⚠️ Stejný vzorec je i v dalších výpisech (`campaigns`, `groups`,
  `keywords`, `retargeting`, `conversions`, `account`) — tam zatím pád nikdo nenahlásil, takže
  zůstávají beze změny; `banners` a `placements` už ošetřené byly.
- **Interně:** `STAT_COLUMNS` nahrazen funkcí `stat_columns(entity)`, protože sloupce
  povolené pro jednu entitu shodí `readReport` u jiné (`400 Bad arguments`). Původní
  název zůstává kvůli zpětné kompatibilitě. Kompletní mapa sloupců podle entit +
  poznámka, že **kampaňová frekvence zobrazení v API vůbec neexistuje** (a že
  **sestavový cap přebíjí kampaňový**), je v `docs/api-notes.md`.

## [1.7.2] — 2026-07-20 — Oprava jednotek hodnoty konverzí (100×) 🐛

- **FIX: `conversionValue` ze statistik se už nedělí stem.** API vrací sloupec
  `conversionValue` v reportech **přímo v Kč** (je to hodnota posílaná konverzním
  kódem), na rozdíl od ostatních peněžních sloupců (`totalMoney`, `avgCpc`,
  `clickMoney`, `impressionMoney`), které jsou v haléřích. CLI ho převádělo
  jako haléře → **100× podhodnocená hodnota konverzí** v `--json` výstupu
  `campaign-stats`, `group-stats`, `keyword-stats`, `ad-stats` a
  `search-queries`, a v `pulse` navíc **100× nadhodnocené PNO** (počítalo se
  z haléřových nákladů proti korunové hodnotě). Ověřeno živě proti sloupci
  `pno`, který počítá samo API. Nahlásil uživatel — díky!
- Audit všech ostatních peněžních míst (bidy, rozpočty, kredit, suggest CPC,
  konverzní definice) proti surovým odpovědím API: jednotky správně, beze změn.
- Z převodní tabulky odstraněn i mrtvý sloupec `conversionPrice` — API žádný
  takový report sloupec nemá (`readReport` ho odmítá) a CLI ho nikdy nežádalo.
- Quirk zdokumentován v `docs/api-notes.md` (tři jednotkové konvence API:
  haléře / Kč ve `sharedbudgets` + `getCredit` + stats `conversionValue`).

## [1.7.1] — 2026-07-20 — Čtení frekvenčního stropu sestavy 📖

- **`groups` nově vrací `maxUserDailyImpressions`** (frekvenční strop sestavy —
  max zobrazení na uživatele za den) v `--json` i v tabulkovém výpisu (sloupec
  `Freq/day`, `—` když není nastaven). Hodnotu šlo dosud jen **nastavit**
  (`--max-daily-impression` na create/update), ne přečíst — čtecí sloupec v API
  je plurál `maxUserDailyImpressions` (setter je singulár). Vytáhlo si to čtení
  nočního bid automatu (`ppc-automat`), který cíl zobrazení počítá z frekvence —
  ať ho bere z živé hodnoty, ne z předpokladu. Čistě aditivní, žádný nový příkaz.

## [1.7.0] — 2026-07-19 — Vizuální podpis + čitelný help 🎨

- **ASCII banner s barvami** („SKLIK" v seznamácké červené + verze a tagline) —
  vypíše se **jen člověku v terminálu** (stdout je TTY a neběží `--json`).
  Pipe, skripty a agentní tool-cally dostávají dál čistý výstup bez jediného
  znaku navíc. Respektuje `NO_COLOR`.
- **Seskupený `--help`**: místo jednoho plochého seznamu 88 příkazů přehled
  po doménách (Účet, Kampaně, Sestavy, Klíčová slova, Inzeráty, Výzkum,
  Sitelinky, Konverze, Retargeting, Bannery, Umístění, Cílení obsahovky,
  Rozpočty). Seznam se generuje ze skutečně registrovaných subparserů —
  nemůže se rozjet s realitou; nezařazený příkaz spadne viditelně do
  „Ostatní".
- **Doplněný chybějící soubor LICENSE (MIT)** — README licenci deklarovalo
  už dřív, ale bez souboru v repu nebyla právně platná (veřejné repo bez
  licence = všechna práva vyhrazena).

## [1.6.0] — 2026-07-19 — Kompletní pokrytí obsahovky + záchranná brzda 🚀

Největší rozšíření od začátku: 34 nových příkazů (54 → 88), postavené podle gap analýzy oficiální DRAK dokumentace. Všechno otestované živě na sandbox kampani (vytvořena → proklikána → smazána).

- **Remarketing konečně celý přes API: `retargeting-attach` / `retargeting-detach` / `retargeting-attached`.** Napojení publika na sestavu bylo dosud považované za „jen přes web UI" — ukázalo se, že žije v samostatném namespace `retargeting.group.lists.*`. Celý workflow (vytvoř publikum → napoj na sestavu → zkontroluj) teď jde bez klikání.
- **Negativní retargeting: `retargeting-exclude` / `retargeting-excluded` / `retargeting-exclude-remove`** — vyloučení publika z kampaně nebo sestavy (typicky „vyluč zákazníky z akviziční kampaně"); na rozdíl od napojení funguje i na search kampaních.
- **Vylučující umístění: `placement-exclude` / `placements-excluded` / `placement-exclude-remove` / `placement-exclude-restore`** — vyloučení webů z obsahových sestav (`patterns.negative.*`), základ optimalizace obsahovky. Pozor na dva quirky (API nevrací text vzoru; smazané vyloučení blokuje re-create → restore) — zdokumentováno v api-notes.
- **Cílení na zájmy / témata / úmysly: `targeting-categories` / `targeting` / `targeting-add` / `targeting-exclude` / `targeting-remove` / `targeting-restore`** s jednotným `--type interest/theme/intend` — tři dosud nedostupné dimenze cílení obsahové sítě, včetně vyloučení a CPC/CPT na kategorii. Výpis joinuje názvy kategorií z číselníku.
- **Sitelinky dotažené: `sitelink-update`, `sitelink-assign` (kampaň i sestava; nahrazuje celou sadu), `sitelinks-assigned`.** Dosud šly sitelinky jen vytvořit „do vzduchu" — teď jde celý životní cyklus. Přejmenování vytváří nové ID (server remove+create) — CLI ho vrací.
- **Sdílené rozpočty: `budgets` / `budget-create` / `budget-update` / `budget-remove`** — jeden denní rozpočet pro víc kampaní; přiřazení kampaní se řídí na rozpočtu. Quirk: částky v Kč, ne haléřích (jediný namespace bez konverze).
- **`*-restore` (undelete) pro kampaně, sestavy, klíčová slova, inzeráty a bannery** — záchranná brzda k `--confirm`; omylem smazané jde vrátit.
- **`keyword-set`** — deklarativní nastavení slov sestavy (upsert; `--remove-others` = plná synchronizace podle seznamu). **`banner-update`** — status/název/URL banneru bez remove+create.
- **`pulse` hlídá validitu dat**: přes `stats.status` zkontroluje, že statistiky za okno jsou kompletní, a když ne (dnešek bývá „preparing"), přidá varování — konec srovnávání s částečnými čísly. **`credit`** — zůstatek peněženky (i spravovaných účtů). **`regions`** — číselník ID pro `--regions`. **`autotagging` / `autotagging-update`** — správa UTM konfigurace.
- **Robustnost:** ne-JSON odpověď API (neznámá metoda, výpadek) už neshodí CLI tracebackem, ale vrátí strukturovanou chybu; `sitelinks` filtruje soft-smazané záznamy.
- **Tooling:** `scripts/check_docs_consistency.py` — mechanická kontrola CLI ↔ README ↔ CLAUDE.md ↔ skill (parita příkazů, počty, verze, fantomové příkazy). Spouštět před releasem.

## [1.5.0] — 2026-07-18 — Bezpečná výměna inzerátů + robustnost + chybějící funkce 🔧

Sada oprav z reálného nasazení — hlavně aby appka nikdy tiše nepoškodila účet a nemaskovala chyby:

- **`ad-replace` — bezpečná změna textu inzerátu.** Sklik neumí upravit text na místě; `ads.update` proto starý inzerát smaže a nový vytvoří v **jedné atomické serverové operaci** (vrací `newAdIds`) — takže když nový neprojde validací (typicky `ad_duplicate_in_db`), **původní zůstane nedotčený**. Nahrazuje nebezpečný ruční `ad-remove` + `ad-create`, kde selhaný create po removu tiše ztratil inzerát (reálně se stalo). Načte stávající inzerát, aplikuje jen zadaná pole, předvaliduje přes `ads.check`, pak provede výměnu.
- **Chyby jdou čitelně na stdout jako `{"error": …}`** (v `--json` režimu) — už se neschovávají za urllib3 `NotOpenSSLWarning`, který je navíc potlačený, takže stdout je vždy čistý JSON. Konec „záhad", kde se reálná chyba (duplicate) ztratila.
- **`group-update` / `group-create` `--max-daily-impression N`** — frekvenční limit (max. zobrazení na uživatele za den, `maxUserDailyImpression`).
- **`campaign-update` / `campaign-create` `--ad-selection {weighted,random,cpa,cos}`** — rotace inzerátů; `random` = rovnoměrně pro čistý A/B test kreativ.
- **`banner-download --group-id X --out DIR`** — stáhne obrázky bannerů sestavy na disk (čte `image.url`) pro verzování kreativ.
- **Interní přestavba (bez změny chování):** monolit `sklik_cli.py` rozdělen do balíku `sklik/` (engine `api.py`, `formatting`, `reports`, `images`, `commands/*`, `cli.py`); dokumentace srovnána — štíhlý `CLAUDE.md` signpost, hutná API reference v `docs/api-notes.md`, tenhle `CHANGELOG.md`, konec duplicit.
- **Drobnosti:** `ads --campaign-id` (filtr jako u `keywords`); `--description` jako alias k `--description1` (sjednocení s výstupním polem `description`); `negatives --campaign-id` reálně filtruje (přes sestavy kampaně — kampaňové vylučovačky jsou v API write-only, vypsat je nelze); opraveno zjištění, že přiřazení publika k sestavě v API **je** (`retargeting.group.lists.*`, zatím mimo CLI).

## [1.4.0] — 2026-06-23 — Respektování API limitů — ochrana účtu 🛡️

Aby se předešlo riziku **throttlingu nebo zablokování účtu** kvůli překračování limitů API (reálné riziko zvlášť u klientských účtů s vysokými spendy), appka teď API limity **aktivně hlídá**:

- Nový příkaz `api-limits` zjistí reálné per-account limity za běhu (`minuteRequestLimit`, `dayRequestLimit`, `statsDataLimit`, batch capy) a ukáže i živé lokální využití (requesty za posledních 60 s / 24 h).
- **Lokální request-budget napříč session.** Každé volání se počítá do per-account souboru `.rate_limit_<account>.json`, který přežívá restart i paralelní běhy, a kontroluje se *před* každým requestem: na 90 % minutového limitu počká do uvolnění okna, na denním limitu operaci **odmítne** (místo nekonečného mlácení do API). Limity se berou z `api.limits` (cache ~1×/den), ne natvrdo.
- `429` retry je nově **capovaný** (3× s back-offem, pak skončí); `413` (přetečení dávky) a doporučené limity počtu entit jsou zdokumentované ve skillu.

## [1.3.0] — 2026-06-20 — `pulse`: přehled účtu jedním voláním ⚡

Přibyl příkaz `pulse` — **account-wide souhrn jedním voláním**: totály, per-kampaň statistiky, delty vůči předchozímu stejně dlouhému období a top movery, vše předpočítané do kompaktního digestu (~400 tokenů). Nahrazuje řetězení `account` + `campaigns` + `campaign-stats`, takže analytický pull (i přes Claude Code) je výrazně levnější na tokeny a rychlejší. `--days N` (default 7), `--date-from/--date-to`, `--no-compare`, `--json`. Do granulárních `*-stats` se jde až na to, co `pulse` vypíchne.

## [1.2.0] — 2026-06-10 — Cílení na umístění (placementy) 🎯

Přibyly příkazy `placements`, `placement-create`, `placement-remove` — cílení obsahových sestav na konkrétní weby přes API (`patterns.*` namespace). Vzor je doména nebo cesta (`"forbes.cz"`, `"www.e15.cz/byznys"`), volitelně s vlastním CPC. Pozor: nová obsahová sestava bez umístění běží po **celé** obsahové síti — placementy přidávejte před aktivací kampaně.

## [1.1.0] — 2026-06-10 — Kombinovaná (nativní) reklama 🎉

Přibyl příkaz `combined-create` — vytváření **kombinované reklamy** přes API. To je formát, kterým se na obsahové síti Seznamu zobrazuje i **nativní reklama v článcích**: dodáš texty + obrázky a Sklik z nich sám skládá podobu pro nativní pozice v článcích i responzivní bannerové sloty. Výpis přes `ads` (`adType: combined`), statistiky přes `ad-stats`.
