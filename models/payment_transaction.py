from datetime import timedelta

from odoo import fields, models


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _ecourses_schedule_post_processing(self):
        """Paleisti mokėjimų po-apdorojimą (užsakymo patvirtinimą) per ~1 min.

        Standartiškai Odoo patvirtina užsakymą, kai pirkėjas grįžta iš Stripe į /payment/status.
        Jei pirkėjas uždaro naršyklę anksčiau, Stripe webhook pažymi mokėjimą kaip atliktą,
        bet užsakymas patvirtinamas tik kai suveikia cron „Payment: Post-process transactions“
        (kas 10 min.). Čia tą cron paleidžiame iškart (su 1 min. atidėjimu, kad įprastas
        grįžimo kelias spėtų pirmas; cron apdoroja tik dar neapdorotus mokėjimus).
        """
        txs = self.filtered(
            lambda tx: tx.sale_order_ids and not tx.is_post_processed and tx.operation != 'validation'
        )
        if not txs:
            return
        cron = self.env.ref('payment.cron_post_process_payment_tx', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger(at=fields.Datetime.now() + timedelta(minutes=1))

    def _set_authorized(self, state_message=None, extra_allowed_states=()):
        txs = super()._set_authorized(state_message=state_message, extra_allowed_states=extra_allowed_states)
        txs._ecourses_schedule_post_processing()
        return txs

    def _set_done(self, state_message=None, extra_allowed_states=()):
        txs = super()._set_done(state_message=state_message, extra_allowed_states=extra_allowed_states)
        txs._ecourses_schedule_post_processing()
        return txs
