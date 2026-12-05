from odoo import models
from odoo.http import request

REGISTER_TEMPLATE = 'ecourses_checkout.register'


class Website(models.Model):
    _inherit = 'website'

    def _ecourses_quick_register_enabled(self):
        """Ar neprisijungusį pirkėją vesti į mūsų registracijos formą.

        Tik kai svetainėje paskyra privaloma (Nustatymai → Klientų paskyros → Privaloma)
        ir leidžiama laisva registracija (Nustatymai → Kliento paskyra → Laisva registracija).
        Kitaip paliekamas standartinis Odoo elgesys.
        """
        self.ensure_one()
        return (
            self.account_on_checkout == 'mandatory'
            and self.is_public_user()
            and self.env['res.users'].sudo()._get_signup_invitation_scope() == 'b2c'
        )

    def _ecourses_is_digital_cart(self):
        """Krepšelyje tik paslaugos (kursai, projektai) – fizinio pristatymo nereikia."""
        self.ensure_one()
        if not request:
            return False
        order_sudo = self.sale_get_order()
        return bool(order_sudo.order_line) and order_sudo.only_services

    def _get_checkout_step_list(self):
        steps = super()._get_checkout_step_list()
        for templates, step in steps:
            if 'website_sale.cart' in templates and self._ecourses_quick_register_enabled():
                step['main_button'] = self.env._("Tęsti į apmokėjimą")
                step['main_button_href'] = '/shop/register'
            elif 'website_sale.address' in templates:
                if REGISTER_TEMPLATE not in templates:
                    templates.append(REGISTER_TEMPLATE)
                if self._ecourses_is_digital_cart():
                    step['name'] = self.env._("Jūsų duomenys")
            elif 'website_sale.payment' in templates and self._ecourses_is_digital_cart():
                step['back_button'] = self.env._("Atgal į duomenis")
        return steps
