from odoo import _, fields, models


class SevaRescheduleWizard(models.TransientModel):
    _name = 'seva24.reschedule.wizard'
    _description = 'Reschedule Booking'

    order_id = fields.Many2one('sale.order', required=True)
    new_datetime = fields.Datetime(string='Select a new date and time for this booking',
                                   required=True)

    def action_confirm(self):
        self.ensure_one()
        order = self.order_id
        order.write({'scheduled_datetime': self.new_datetime})
        order._log_history(note=_('Rescheduled to %s', self.new_datetime))
        return {'type': 'ir.actions.act_window_close'}


class SevaCancelWizard(models.TransientModel):
    _name = 'seva24.cancel.wizard'
    _description = 'Cancel Booking'

    order_id = fields.Many2one('sale.order', required=True)
    reason = fields.Text(string='Cancel Reason', required=True)

    def action_confirm(self):
        self.ensure_one()
        self.order_id.write({'cancel_reason': self.reason})
        self.order_id.action_cancel_booking()
        return {'type': 'ir.actions.act_window_close'}
