from odoo import api, fields, models

# Bookings in these statuses count as finished work for GMV and commission.
DONE_STATES = ('completed', 'paid')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Seva24 guide pages 33 and 35: commission is 10% of the base price
    # (the price before VAT). The rate will move to the vendor profile later.
    commission_rate = fields.Float(string='Commission %', default=10.0, copy=False)

    # The next five fields are stored so graphs and pivot tables can add them up.
    booking_gmv = fields.Monetary(
        string='GMV', compute='_compute_booking_figures', store=True,
        help='Price before VAT of finished bookings (Completed or Paid).')
    commission_amount = fields.Monetary(
        string='Commission', compute='_compute_booking_figures', store=True,
        help='Seva24 share of the GMV.')
    vendor_amount = fields.Monetary(
        string='Vendor Payable', compute='_compute_booking_figures', store=True,
        help='What Seva24 owes the vendor: GMV minus commission.')
    booking_count = fields.Integer(
        string='Bookings', compute='_compute_booking_figures', store=True,
        help='1 for every booking. Used to count bookings in pivot tables.')
    completed_count = fields.Integer(
        string='Completed Bookings', compute='_compute_booking_figures', store=True,
        help='1 for every Completed or Paid booking.')

    @api.depends('is_booking', 'booking_state', 'amount_untaxed', 'commission_rate')
    def _compute_booking_figures(self):
        for order in self:
            done = order.is_booking and order.booking_state in DONE_STATES
            gmv = order.amount_untaxed if done else 0.0
            commission = gmv * order.commission_rate / 100.0
            if order.currency_id:
                gmv = order.currency_id.round(gmv)
                commission = order.currency_id.round(commission)
            order.booking_gmv = gmv
            order.commission_amount = commission
            order.vendor_amount = gmv - commission
            order.booking_count = 1 if order.is_booking else 0
            order.completed_count = 1 if done else 0
