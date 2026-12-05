# Paprastas pirkimas (ecourses.lt) – Odoo 18 modulis `ecourses_checkout`

Modulis supaprastina kurso pirkimą ir pakeičia įsigytą trečiųjų šalių modulį, kuris ribojo adreso laukus.

## Ką daro

1. **Registracija vietoj prisijungimo.** Krepšelyje neprisijungęs pirkėjas mato mygtuką
   **„Tęsti į apmokėjimą“**, kuris veda į `/shop/register`: vienoje formoje vardas, el. paštas,
   slaptažodis ir šalis. Paskyra sukuriama, pirkėjas iškart prijungiamas ir nukreipiamas tiesiai
   į apmokėjimo puslapį (adreso žingsnis praleidžiamas). Esamiems klientams yra nuoroda
   „Jau turite paskyrą? Prisijunkite“. Jei el. paštas jau užregistruotas, rodoma nuoroda prisijungti
   ir atkurti slaptažodį.
2. **Trumpas sąskaitos adresas skaitmeninėms prekėms.** Kai krepšelyje tik paslaugos (kursai,
   projektai), privalomi tik vardas, el. paštas ir šalis; telefonas, gatvė, miestas, pašto kodas ir
   regionas nerodomi. Jei krepšelyje yra fizinė prekė, Odoo reikalauja pilno adreso kaip anksčiau.
   Žingsnis vadinasi „Jūsų duomenys“, ne „Pristatymas“.
3. **Prieiga iškart po apmokėjimo.**
   - Odoo 18 patvirtina užsakymą ir įrašo pirkėją į kursą, kai pirkėjas grįžta iš Stripe.
     Jei pirkėjas uždaro naršyklę anksčiau, Stripe webhook pažymi mokėjimą kaip atliktą, bet
     užsakymas buvo patvirtinamas tik kito cron paleidimo metu (iki 10 min.). Modulis paleidžia tą
     cron po ~1 min.
   - Jei patvirtinimo laiško nepavyksta paruošti (pvz. serveryje nėra `wkhtmltopdf` PDF priedui),
     standartinis Odoo atšaukia **visą** patvirtinimą: pinigai gauti, bet kursas neatsiveria, o Odoo
     bando iš naujo iki 4 dienų. Su šiuo moduliu užsakymas vis tiek patvirtinamas ir kursas
     atsiveria; laiško klaida įrašoma į serverio žurnalą ir užsakymo istoriją.

## Prielaidos

- Paskyra privaloma (kurso prieiga susieta su paskyra), todėl pirkimas be paskyros neįjungiamas.
- Mūsų forma veikia tik kai **Klientų paskyros = Privaloma** ir **įjungta laisva registracija**
  (žr. „Nustatymai“ žemiau). Kitaip paliekamas standartinis Odoo elgesys.
- Slaptažodis įvedamas vieną kartą (be pakartojimo). Minimalų ilgį nustato Odoo slaptažodžių politika.
- Paslėpti laukai lieka tušti. Jei įjungti B2B laukai (įmonė, PVM kodas), jie rodomi kaip neprivalomi.
- reCAPTCHA / Turnstile, jei įdiegti, saugo ir šią formą (kaip `/web/signup`).

## Diegimas

> Pirmiausia pasidarykite duomenų bazės kopiją: Nustatymai → Duomenų bazės (arba `pg_dump`).

1. Nukopijuokite katalogą `ecourses_checkout` į tą patį modulių (addons) katalogą, kur yra
   `ecourses_projektai`, pvz.:
   ```bash
   sudo cp -r ecourses_checkout /opt/odoo/custom-addons/
   sudo chown -R odoo:odoo /opt/odoo/custom-addons/ecourses_checkout
   sudo systemctl restart odoo
   ```
   (Kelias ir paslaugos pavadinimas gali skirtis: žr. `addons_path` Odoo konfigūracijoje,
   pvz. `/etc/odoo/odoo.conf`. Windows: kopijuoti į `server\odoo\addons` ir perkrauti Odoo paslaugą.)
2. **Išdiekite seną adreso modulį** (žr. skyrių žemiau).
3. Odoo: Nustatymai → Aktyvuoti kūrėjo režimą → Programos → **Atnaujinti programų sąrašą** →
   nuimkite filtrą „Programos“ → ieškokite „Paprastas pirkimas“ → **Aktyvuoti**.
4. Patikrinkite nustatymus (žemiau) ir atlikite bandomąjį pirkimą.

## Seno (įsigyto) adreso modulio išdiegimas

1. Programos → nuimkite filtrą „Programos“ → raskite įsigytą modulį (pagal pavadinimą arba
   techninį pavadinimą, kurį matote modulio kortelėje).
2. Atidarykite jį → **Išdiegti**. Odoo parodys, kurie moduliai priklauso nuo jo: jei sąraše yra
   kas nors daugiau nei tas modulis, sustokite ir patikrinkite.
3. Išdiegus to modulio pridėti laukai ir nustatymai ištrinami; esami užsakymai ir kontaktai lieka.
4. Patį modulio katalogą iš serverio galima ištrinti vėliau, kai įsitikinsite, kad viskas veikia.

Šį (naują) modulį išdiegus, pirkimas grįžta į standartinį Odoo elgesį.

## Nustatymai, kuriuos reikia patikrinti

Svetainė → Konfigūracija → Nustatymai:
- **Klientų paskyros** (Customer Accounts): **Privaloma** (Mandatory).
- **Kliento paskyra / Registracija** (Sign up): **Laisva registracija** (Free sign up).

Svetainė → Konfigūracija → Mokėjimo tiekėjai → Stripe:
- Būsena **Įjungta**, paskelbta svetainėje.
- „Fiksuoti sumas rankiniu būdu“ (Capture Amount Manually) **išjungta**, kitaip pinigus reikės
  nurašyti rankiniu būdu.
- Jei įjungtas **banko pavedimas** (Wire Transfer), toks užsakymas laukia rankinio patvirtinimo:
  greičiausiai iš čia DUK teiginys apie „kelias valandas“. Siūlau jį išjungti arba palikti tik kaip
  atsarginį būdą.

Kita:
- Cron „Payment: Post-process transactions“ (Nustatymai → Techniniai → Suplanuoti veiksmai) turi būti
  aktyvus, o Odoo paleistas su cron gijomis (`max_cron_threads` > 0, numatytai 2).
- Serverio žurnale ieškokite `ecourses_checkout: nepavyko išsiųsti` arba `wkhtmltopdf`: jei yra,
  patvirtinimo laiškai nesiunčiami ir verta tai sutvarkyti (įdiegti `wkhtmltopdf`).

## Ryšys su `ecourses_projektai`

Nuo `ecourses_projektai` 18.0.1.0.1 projekto mygtukas „Pirkti“ neprisijungusiam lankytojui iškart įdeda
projektą į krepšelį (kai paskyra privaloma), o toliau veikia šis registracijos kelias. Atnaujinkite abu
modulius kartu.

## Bandomasis pirkimas

1. Naršyklės inkognito lange įdėkite kursą į krepšelį → **Tęsti į apmokėjimą**.
2. Užpildykite formą nauju el. paštu → turite atsidurti apmokėjimo puslapyje.
3. Apmokėkite (Stripe testiniu režimu kopijoje arba pigia testine preke) → patvirtinimo puslapyje
   „Jūs gavote prisijungimą prie šio kurso“, o Kursai rodo jį kaip pradėtą.
4. Užsakymas Pardavimuose turi būti būsenos „Pardavimo užsakymas“ (patvirtintas).

## Automatiniai testai (12)

```bash
./odoo-bin -d testine_baze --addons-path=...,/kelias/iki/modulio \
  -i ecourses_checkout --test-tags /ecourses_checkout --stop-after-init
```
Tikrinama: krepšelio mygtukas, nukreipimas į registraciją, paskyros sukūrimas ir perėjimas tiesiai
į apmokėjimą, esamas el. paštas, laukų tikrinimas, registracijos išjungimas, trumpas adresas
skaitmeninėms prekėms ir pilnas fizinėms, užsakymo patvirtinimas ir įrašymas į kursą po mokėjimo,
laiško klaida nestabdo prieigos.

## Nesutvarkyta šiame modulyje

- Krepšelyje kursui rodomas kiekio +/- (Odoo neleidžia daugiau nei 1, bet mygtukai matomi).
- Keli standartiniai Odoo užrašai lieka angliški („Billing“, „Payment Information“): tai Odoo vertimų klausimas.
