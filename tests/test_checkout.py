import json
import re
from unittest.mock import patch
from urllib.parse import urlparse

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestEcoursesCheckout(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.website.write({'account_on_checkout': 'mandatory', 'auth_signup_uninvited': 'b2c'})
        cls.env['ir.config_parameter'].sudo().set_param('auth_signup.invitation_scope', 'b2c')
        cls.lithuania = cls.env.ref('base.lt')

        cls.course_product = cls.env['product.product'].create({
            'name': 'Programavimas GLAUSTAI',
            'type': 'service',
            'service_tracking': 'course',
            'list_price': 30.0,
            'sale_ok': True,
            'website_published': True,
        })
        cls.channel = cls.env['slide.channel'].create({
            'name': 'Programavimas GLAUSTAI',
            'enroll': 'payment',
            'product_id': cls.course_product.id,
            'is_published': True,
        })
        cls.physical_product = cls.env['product.product'].create({
            'name': 'Knyga',
            'type': 'consu',
            'list_price': 20.0,
            'sale_ok': True,
            'website_published': True,
        })

    # ---------------------------------------------------------------- helpers

    def _add_to_cart(self, product):
        self.make_jsonrpc_request('/shop/cart/update_json', {'product_id': product.id, 'add_qty': 1})

    def _csrf(self, html):
        match = re.search(r'name="csrf_token" value="([^"]+)"', html)
        self.assertTrue(match, "Formoje nėra csrf_token")
        return match.group(1)

    def _register(self, **data):
        page = self.url_open('/shop/register')
        self.assertEqual(page.status_code, 200)
        payload = {
            'csrf_token': self._csrf(page.text),
            'name': 'Jonas Jonaitis',
            'email': 'jonas@example.com',
            'password': 'Labai-slaptas-123',
            'country_id': self.lithuania.id,
        }
        payload.update(data)
        return self.url_open('/shop/register', data=payload, allow_redirects=False)

    # ------------------------------------------------- 1. registracija krepšelyje

    def test_cart_button_leads_to_register(self):
        self._add_to_cart(self.course_product)
        cart = self.url_open('/shop/cart')
        self.assertIn('href="/shop/register"', cart.text)
        self.assertIn('Tęsti į apmokėjimą', cart.text)
        self.assertNotIn('/web/login?redirect=/shop/checkout?try_skip_step=true"', cart.text)

    def test_checkout_redirects_public_to_register(self):
        self._add_to_cart(self.course_product)
        res = self.url_open('/shop/checkout', allow_redirects=False)
        self.assertEqual(res.status_code, 303)
        self.assertEqual(urlparse(res.headers['Location']).path, '/shop/register')

    def test_register_page_has_login_link(self):
        self._add_to_cart(self.course_product)
        page = self.url_open('/shop/register')
        self.assertIn('/web/login?redirect=%2Fshop%2Fcheckout%3Ftry_skip_step%3Dtrue', page.text)
        self.assertIn('oe_signup_form', page.text)

    def test_register_without_cart_goes_to_cart(self):
        res = self.url_open('/shop/register', allow_redirects=False)
        self.assertEqual(urlparse(res.headers['Location']).path, '/shop/cart')

    def test_register_creates_account_and_goes_straight_to_payment(self):
        self._add_to_cart(self.course_product)
        res = self._register()
        self.assertEqual(res.status_code, 303, res.text[:500])
        self.assertTrue(res.headers['Location'].endswith('/shop/checkout?try_skip_step=true'))

        user = self.env['res.users'].search([('login', '=', 'jonas@example.com')])
        self.assertTrue(user, "Paskyra nesukurta")
        self.assertFalse(user._is_internal(), "Naudotojas turi būti portalo, ne vidinis")
        self.assertEqual(user.partner_id.country_id, self.lithuania)
        self.assertEqual(user.partner_id.email, 'jonas@example.com')

        # Krepšelis išlieka, adreso klausti nebereikia: iškart apmokėjimo puslapis.
        final = self.url_open('/shop/checkout?try_skip_step=true')
        self.assertEqual(urlparse(final.url).path, '/shop/payment', final.url)
        order = self.env['sale.order'].search([('partner_id', '=', user.partner_id.id)])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.order_line.product_id, self.course_product)
        self.assertEqual(order.partner_invoice_id, user.partner_id)

    def test_register_existing_email_shows_login(self):
        self.env['res.users'].create({
            'name': 'Esamas', 'login': 'esamas@example.com', 'email': 'esamas@example.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        self._add_to_cart(self.course_product)
        res = self._register(email='Esamas@Example.com')
        self.assertEqual(res.status_code, 200)
        self.assertIn('paskyra jau sukurta', res.text)
        self.assertEqual(self.env['res.users'].search_count([('login', '=ilike', 'esamas@example.com')]), 1)

    def test_register_validation(self):
        self._add_to_cart(self.course_product)
        res = self._register(name='', email='ne-el-pastas', password='')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Neteisingas el. pašto adresas', res.text)
        self.assertFalse(self.env['res.users'].search([('login', '=', 'ne-el-pastas')]))

    def test_register_disabled_signup_falls_back_to_login(self):
        self.website.auth_signup_uninvited = 'b2b'
        self._add_to_cart(self.course_product)
        res = self.url_open('/shop/checkout', allow_redirects=False)
        self.assertIn('/web/login', res.headers['Location'])

    # ------------------------------------------- 2. trumpas adresas skaitmeninėms

    def _portal_user_without_address(self):
        return self.env['res.users'].create({
            'name': 'Ona Onaitė', 'login': 'ona@example.com', 'email': 'ona@example.com',
            'password': 'Ona-slaptazodis-1',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })

    def test_existing_user_digital_cart_only_needs_country(self):
        user = self._portal_user_without_address()
        self.authenticate(user.login, 'Ona-slaptazodis-1')
        self._add_to_cart(self.course_product)

        res = self.url_open('/shop/checkout?try_skip_step=true', allow_redirects=False)
        self.assertIn('/shop/address', res.headers['Location'], "Be šalies turi paprašyti adreso")
        form = self.url_open(res.headers['Location'])
        self.assertRegex(form.text, r'id="div_street"\s+class="col-lg-12 mb-2 d-none"')
        self.assertRegex(form.text, r'id="div_city"\s+class="col-md-8 mb-2 d-none"')
        self.assertRegex(form.text, r'id="div_phone"\s+class="col-lg-6 mb-2 d-none"')

        country_info = self.make_jsonrpc_request(
            f'/shop/country_info/{self.lithuania.id}', {'address_type': 'billing'}
        )
        self.assertEqual(set(country_info['required_fields']), {'name', 'email', 'country_id'})

        submit = self.url_open('/shop/address/submit', data={
            'csrf_token': self._csrf(form.text),
            'name': 'Ona Onaitė', 'email': 'ona@example.com', 'country_id': self.lithuania.id,
            'address_type': 'billing', 'partner_id': user.partner_id.id,
            'required_fields': 'name,country_id',
            # Naršyklė siunčia ir šį paslėptą lauką (vienas adresas sąskaitai ir pristatymui).
            'use_delivery_as_billing': re.search(
                r'name="use_delivery_as_billing"\s+value="([^"]*)"', form.text).group(1),
        })
        result = json.loads(submit.text)
        self.assertNotIn('invalid_fields', result, result)
        final = self.url_open(result['redirectUrl'])
        self.assertEqual(urlparse(final.url).path, '/shop/payment', final.url)

    def test_physical_cart_still_requires_full_address(self):
        user = self._portal_user_without_address()
        self.authenticate(user.login, 'Ona-slaptazodis-1')
        self._add_to_cart(self.physical_product)
        res = self.url_open('/shop/checkout', allow_redirects=False)
        form = self.url_open(res.headers['Location'])
        self.assertRegex(form.text, r'id="div_street"\s+class="col-lg-12 mb-2 "')
        submit = self.url_open('/shop/address/submit', data={
            'csrf_token': self._csrf(form.text),
            'name': 'Ona Onaitė', 'email': 'ona@example.com', 'country_id': self.lithuania.id,
            'address_type': 'billing', 'partner_id': user.partner_id.id,
            'required_fields': 'name,country_id',
        })
        result = json.loads(submit.text)
        self.assertIn('street', result.get('invalid_fields', []))

    # ---------------------------------------- 3. prieiga iškart po apmokėjimo

    def _paid_order(self, reference):
        partner = self.env['res.partner'].create({
            'name': 'Petras', 'email': 'petras@example.com', 'country_id': self.lithuania.id,
        })
        order = self.env['sale.order'].create({
            'partner_id': partner.id,
            'website_id': self.website.id,
            'order_line': [(0, 0, {'product_id': self.course_product.id, 'product_uom_qty': 1})],
        })
        provider = self.env['payment.provider'].create({'name': 'Testas', 'state': 'test'})
        tx = self.env['payment.transaction'].create({
            'provider_id': provider.id,
            'payment_method_id': self.env.ref('payment.payment_method_unknown').id,
            'amount': order.amount_total,
            'currency_id': order.currency_id.id,
            'partner_id': partner.id,
            'reference': reference,
            'sale_order_ids': [(6, 0, order.ids)],
        })
        return partner, order, tx

    def test_mail_error_does_not_block_course_access(self):
        partner, order, tx = self._paid_order('TEST-ECOURSES-2')
        tx._set_done()
        SaleOrder = type(self.env['sale.order'])
        Tx = type(self.env['payment.transaction'])

        def broken_mail(self, mail_template):
            raise Exception("Nepavyko surasti Wkhtmltopdf")

        with patch.object(SaleOrder, '_send_order_notification_mail', broken_mail), \
                patch.object(Tx, '_create_payment', lambda self, **kw: self.env['account.payment']), \
                self.assertLogs('odoo.addons.ecourses_checkout.models.sale_order', level='ERROR'):
            tx._post_process()

        self.assertEqual(order.state, 'sale')
        self.assertIn(partner, self.channel.partner_ids)
        self.assertIn('patvirtinimo laiško išsiųsti nepavyko', order.message_ids[:3].mapped('body')[0])

    def test_paid_order_confirmed_and_enrolled(self):
        partner = self.env['res.partner'].create({
            'name': 'Petras', 'email': 'petras@example.com', 'country_id': self.lithuania.id,
        })
        order = self.env['sale.order'].create({
            'partner_id': partner.id,
            'website_id': self.website.id,
            'order_line': [(0, 0, {'product_id': self.course_product.id, 'product_uom_qty': 1})],
        })
        provider = self.env['payment.provider'].create({'name': 'Testas', 'state': 'test'})
        tx = self.env['payment.transaction'].create({
            'provider_id': provider.id,
            'payment_method_id': self.env.ref('payment.payment_method_unknown').id,
            'amount': order.amount_total,
            'currency_id': order.currency_id.id,
            'partner_id': partner.id,
            'reference': 'TEST-ECOURSES-1',
            'sale_order_ids': [(6, 0, order.ids)],
        })
        cron = self.env.ref('payment.cron_post_process_payment_tx')
        triggers_before = self.env['ir.cron.trigger'].search_count([('cron_id', '=', cron.id)])

        tx._set_done()  # taip daro Stripe (grįžimas arba webhook)

        self.assertGreater(
            self.env['ir.cron.trigger'].search_count([('cron_id', '=', cron.id)]), triggers_before,
            "Po apmokėjimo turi būti suplanuotas užsakymo patvirtinimas",
        )
        self.assertNotIn(partner, self.channel.partner_ids)

        # Buhalterinis mokėjimo įrašas (account.payment) čia nesvarbus – jį Odoo kuria pagal
        # tikro tiekėjo (Stripe) žurnalą, kurio testinėje bazėje nėra.
        Tx = type(self.env['payment.transaction'])
        with patch.object(Tx, '_create_payment', lambda self, **kw: self.env['account.payment']):
            tx._post_process()  # tai, ką padaro cron (arba /payment/status puslapis)

        self.assertEqual(order.state, 'sale', "Užsakymas turi būti patvirtintas automatiškai")
        self.assertIn(partner, self.channel.partner_ids, "Pirkėjas turi būti įrašytas į kursą")
