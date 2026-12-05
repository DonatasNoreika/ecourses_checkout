{
    'name': 'Paprastas pirkimas (ecourses.lt)',
    'summary': 'Registracija krepšelyje, trumpas adresas skaitmeninėms prekėms, prieiga iškart po apmokėjimo',
    'description': """
Supaprastina kursų pirkimą Odoo 18 svetainėje.

* Naujas pirkėjas iš krepšelio eina į vieną formą (vardas, el. paštas, slaptažodis, šalis): paskyra sukuriama, pirkėjas prijungiamas ir nukreipiamas į apmokėjimą. Esami klientai prisijungia per nuorodą „Prisijunkite“.
* Kai krepšelyje tik paslaugos (kursai, projektai), sąskaitai reikia tik vardo, el. pašto ir šalies.
* Po sėkmingo mokėjimo užsakymas patvirtinamas ir dalyvis įrašomas į kursą iškart, net jei pirkėjas uždarė naršyklę, o laiško klaida nebestabdo prieigos.
""",
    'version': '18.0.1.0.0',
    'category': 'Website/Website',
    'author': 'ecourses.lt',
    'license': 'LGPL-3',
    'depends': ['website_sale', 'auth_signup', 'website_sale_slides'],
    'data': [
        'views/templates.xml',
    ],
    'installable': True,
    'application': False,
}
