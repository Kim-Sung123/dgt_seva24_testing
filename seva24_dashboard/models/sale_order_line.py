from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # Stored copies so the "Popular Services" chart can group booking lines.
    seva_categ_id = fields.Many2one(
        'product.category', string='Service Category',
        related='product_id.categ_id', store=True)
    seva_is_booking = fields.Boolean(
        string='Seva24 Booking', related='order_id.is_booking', store=True)
    seva_booking_state = fields.Selection(
        string='Booking Status', related='order_id.booking_state', store=True)
