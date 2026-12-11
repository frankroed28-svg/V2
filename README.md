# v2: memecoin-bot (papirpenge)

Starter med $500 papirpenge og handler friske Solana-memecoins døgnet rundt. Ingen wallet, ingen nøgler, ingen rigtige køb.

- **Resultat nu:** [STATUS](../../blob/data/data/STATUS.md)
- **Stop:** Actions → v2 bot → menuen ••• → Disable workflow, og afbryd derefter kørslen med Cancel workflow
- **Start igen:** Enable workflow og derefter Run workflow
- **Ny runde med det samme:** ret teksten i `restart` i config.json.
- **Er saldoen under $25 uden åbne positioner**, er runden tabt, og en ny starter med $500. Tabet står i "Dag for dag".
- **Drift:** hver kørsel varer 5 timer og 40 minutter og starter selv den næste. Et ur hver 2. time er reserve. Saldo og positioner ligger på branch `data`.
- **Regler:** [config.json](config.json)

Købssignaler, der er slået fra, står under `off` i config.json. "frisk" blev slået fra 9/12, fordi 82 handler gav −$326.

Før et køb venter botten 2 minutter. Er kursen faldet mere end 3 % i mellemtiden, droppes købet. En mønt, der har givet tab, kræver en score på 0,99 i 7 dage. Mens botten ejer noget, tjekkes kursen hvert 5. sekund.

## De 10 agenter

| Vagter (0 er et veto) | Jægere (finder købet) |
|---|---|
| Lås: er likviditeten låst? | Volumen: 7x det normale? |
| Skjold: honeypot, mint/freeze, skat, kan folk sælge? | KOL Watch: ny omtale? |
| Holdere: hvor meget ejer top 10? | Hvaler: 3 store købere på 2 minutter? |
| Dev: har udvikleren stadig mønter? | Momentum: flere købere end sælgere? |
| Launch: insidere ved lanceringen? | Radar: tilbage over VWAP efter -35 %? |

Konsensus = 60 % vagter + 40 % bedste købssignal. Under 0,95 købes der ikke. Mangler sikkerhedsdata, købes der ikke.

En blokeret mønt tjekkes igen hvert 2. minut. Er den blokeret 5 gange, holder den pause i en time.

## Forskelle fra opslaget på X

- **KOL Watch** ser som standard, om en mønts betalte boosts på DexScreener stiger, ikke tweets. Med en xAI-nøgle i secret `XAI_API_KEY` søger Grok også på X. Det koster penge hos xAI, højst 60 kald pr. døgn.
- **Hvaler** er store købere lige nu, ikke wallets med en bevist god historik.
- Opslaget viser ikke sine grænser for trailing stop, gevinst og holdetid. De er valgt her.
- Hver handel betaler 1,5 % pr. vej, netværksgebyr og sin egen kurspåvirkning. Et stop fyldes til den kurs, der er, når botten ser den. Forsvinder puljen, er hele beløbet tabt.

Test: `python -m pytest -q`
