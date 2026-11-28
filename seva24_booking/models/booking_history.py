from odoo import fields, models

from .sale_order import BOOKING_STATES


class SevaBookingHistory(models.Model):
    _name = 'seva24.booking.history'
    _description = 'Seva24 Booking History'
    _order = 'id'

    order_id = fields.Many2one('sale.order', required=True, ondelete='cascade', index=True)
    state = fields.Selection(BOOKING_STATES, string='Status', required=True)
    user_id = fields.Many2one('res.users', string='By', default=lambda self: self.env.uid)
    date = fields.Datetime(string='When', default=fields.Datetime.now)
    note = fields.Char(string='Note')
