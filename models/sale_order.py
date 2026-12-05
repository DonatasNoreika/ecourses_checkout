import logging

from odoo import models

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _send_order_confirmation_mail(self):
        """Laiško klaida neturi stabdyti užsakymo patvirtinimo ir prieigos prie kurso.

        Standartiškai, jei patvirtinimo laiško nepavyksta paruošti (pvz. serveryje nėra
        wkhtmltopdf PDF priedui, klaida laiško šablone), atšaukiamas visas užsakymo
        patvirtinimas: pinigai gauti, bet kursas neatsiveria, o Odoo bando iš naujo kas
        10 min. iki 4 dienų. Čia laiškas siunčiamas atskirai: klaida įrašoma į žurnalą ir
        užsakymo istoriją, o užsakymas lieka patvirtintas.
        """
        for order in self:
            try:
                with self.env.cr.savepoint():
                    super(SaleOrder, order)._send_order_confirmation_mail()
            except Exception as e:  # noqa: BLE001 – bet kokia laiško klaida
                _logger.exception("ecourses_checkout: nepavyko išsiųsti užsakymo %s patvirtinimo laiško", order.name)
                order.sudo().message_post(
                    body=self.env._(
                        "Užsakymas patvirtintas, bet patvirtinimo laiško išsiųsti nepavyko: %s", str(e)
                    ),
                )
