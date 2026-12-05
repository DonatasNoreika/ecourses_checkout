import logging
from urllib.parse import quote

from odoo import http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import single_email_re

from odoo.addons.auth_signup.models.res_users import SignupError
from odoo.addons.website_sale.controllers.main import WebsiteSale

_logger = logging.getLogger(__name__)

REGISTER_URL = '/shop/register'
AFTER_REGISTER_URL = '/shop/checkout?try_skip_step=true'
# Digitalioms prekėms sąskaitai užtenka šių laukų.
DIGITAL_BILLING_FIELDS = {'name', 'email', 'country_id'}


class EcoursesCheckout(WebsiteSale):

    # ------------------------------------------------------------------
    # 1. Naujas pirkėjas – į registraciją, ne į prisijungimą
    # ------------------------------------------------------------------

    def _check_cart(self, order_sudo):
        redirection = super()._check_cart(order_sudo)
        if (
            redirection is not None
            and '/web/login' in (redirection.location or '')
            and request.website._ecourses_quick_register_enabled()
        ):
            return request.redirect(REGISTER_URL)
        return redirection

    def _ecourses_login_url(self):
        return '/web/login?redirect=%s' % quote(AFTER_REGISTER_URL, safe='')

    def _ecourses_default_country(self):
        Country = request.env['res.country'].sudo()
        country = Country
        if request.geoip.country_code:
            country = Country.search([('code', '=', request.geoip.country_code)], limit=1)
        return country or request.website.company_id.country_id

    @http.route(
        REGISTER_URL, type='http', methods=['GET', 'POST'], auth='public', website=True, sitemap=False
    )
    def ecourses_register(self, **post):
        """Viena forma: vardas, el. paštas, šalis, slaptažodis → paskyra → apmokėjimas."""
        if not request.env.user._is_public():
            return request.redirect(AFTER_REGISTER_URL)

        order_sudo = request.website.sale_get_order()
        if not order_sudo or order_sudo.state != 'draft' or not order_sudo.order_line:
            return request.redirect('/shop/cart')

        if not request.website._ecourses_quick_register_enabled():
            # Registracija išjungta arba leidžiamas pirkimas be paskyros – standartinis kelias.
            if request.website.account_on_checkout == 'mandatory':
                return request.redirect(self._ecourses_login_url())
            return request.redirect(AFTER_REGISTER_URL)

        values = {
            'name': (post.get('name') or '').strip(),
            'email': (post.get('email') or '').strip().lower(),
            'country_id': post.get('country_id') or '',
        }
        errors = {}
        error_message = None

        if request.httprequest.method == 'POST':
            errors, error_message = self._ecourses_validate_register(values, post.get('password') or '')
            if not errors:
                try:
                    if not request.env['ir.http']._verify_request_recaptcha_token('signup'):
                        raise UserError(request.env._("Įtartina veikla. Bandykite dar kartą."))
                    self._ecourses_signup(values, post['password'])
                    return request.redirect(AFTER_REGISTER_URL)
                except UserError as e:
                    error_message = e.args[0]
                except (SignupError, AssertionError, ValueError) as e:
                    if self._ecourses_email_taken(values['email']):
                        errors['email'] = True
                        error_message = request.env._(
                            "Šiuo el. pašto adresu paskyra jau sukurta. Prisijunkite."
                        )
                    else:
                        _logger.warning("ecourses_checkout: nepavyko sukurti paskyros: %s", e)
                        error_message = request.env._("Nepavyko sukurti paskyros. Bandykite dar kartą.")

        country_id = values['country_id']
        country = (
            request.env['res.country'].sudo().browse(int(country_id))
            if str(country_id).isdigit() else self._ecourses_default_country()
        )
        render_values = {
            'website_sale_order': order_sudo,
            'values': values,
            'country': country,
            'countries': request.env['res.country'].sudo().search([]),
            'errors': errors,
            'error_message': error_message,
            'login_url': self._ecourses_login_url(),
            'reset_password_url': '/web/reset_password?login=%s' % quote(values['email'] or ''),
            'show_reset_password': (
                request.env['ir.config_parameter'].sudo().get_param('auth_signup.reset_password') == 'True'
            ),
            'password_minlength': int(
                request.env['ir.config_parameter'].sudo().get_param('auth_password_policy.minlength', 0) or 0
            ),
        }
        response = request.render('ecourses_checkout.register', render_values)
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
        return response

    def _ecourses_validate_register(self, values, password):
        errors = {}
        messages = []
        _ = request.env._
        if not values['name']:
            errors['name'] = True
        if not values['email'] or not single_email_re.match(values['email']):
            errors['email'] = True
            if values['email']:
                messages.append(_("Neteisingas el. pašto adresas."))
        if not str(values['country_id']).isdigit() or not request.env['res.country'].sudo().browse(
            int(values['country_id'])
        ).exists():
            errors['country_id'] = True
        if not password:
            errors['password'] = True
        if errors and not messages:
            messages.append(_("Užpildykite pažymėtus laukus."))
        if not errors and self._ecourses_email_taken(values['email']):
            errors['email'] = True
            messages.append(_("Šiuo el. pašto adresu paskyra jau sukurta. Prisijunkite."))
        return errors, ' '.join(messages) or None

    def _ecourses_email_taken(self, email):
        Users = request.env['res.users'].sudo().with_context(active_test=False)
        return bool(Users.search_count(['|', ('login', '=ilike', email), ('email', '=ilike', email)], limit=1))

    def _ecourses_signup(self, values, password):
        """Sukuria portalo naudotoją (kaip /web/signup) ir jį prijungia."""
        signup_values = {
            'login': values['email'],
            'email': values['email'],
            'name': values['name'],
            'password': password,
            'country_id': int(values['country_id']),
        }
        supported_langs = [code for code, _name in request.env['res.lang'].get_installed()]
        if request.lang.code in supported_langs:
            signup_values['lang'] = request.lang.code
        login, password = request.env['res.users'].sudo().signup(signup_values, None)
        # authenticate naudoja savo kursorių, todėl naudotojas turi būti įrašytas.
        request.env.cr.commit()
        request.session.authenticate(
            request.db, {'login': login, 'password': password, 'type': 'password'}
        )
        template = request.env.ref(
            'auth_signup.mail_template_user_signup_account_created', raise_if_not_found=False
        )
        user_sudo = request.env['res.users'].sudo().search([('login', '=', login)], limit=1)
        if template and user_sudo:
            template.sudo().send_mail(user_sudo.id)

    # ------------------------------------------------------------------
    # 2. Trumpas sąskaitos adresas skaitmeninėms prekėms
    # ------------------------------------------------------------------

    def _get_mandatory_billing_address_fields(self, country_sudo):
        if request.website._ecourses_is_digital_cart():
            return set(DIGITAL_BILLING_FIELDS)
        return super()._get_mandatory_billing_address_fields(country_sudo)

    def _get_mandatory_delivery_address_fields(self, country_sudo):
        # Forma „Jūsų adresas“ dažniausiai siunčiama su use_delivery_as_billing=True (vienas adresas
        # sąskaitai ir pristatymui), tada Odoo tikrina ir pristatymo laukus. Kursams pristatymo nėra.
        if request.website._ecourses_is_digital_cart():
            return set(DIGITAL_BILLING_FIELDS)
        return super()._get_mandatory_delivery_address_fields(country_sudo)

    def _prepare_address_form_values(self, order_sudo, partner_sudo, *args, **kwargs):
        values = super()._prepare_address_form_values(order_sudo, partner_sudo, *args, **kwargs)
        values['ecourses_short_address'] = bool(order_sudo.order_line) and order_sudo.only_services
        return values
