from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    # Seva24 catalog fields (guide p24-25): names in English and Khmer, image, order, visible.
    seva_name_km = fields.Char(string='Name (KM)')
    seva_description = fields.Text(string='Description (English)')
    seva_description_km = fields.Text(string='Description (Khmer)')
    seva_image = fields.Image(string='Image', max_width=512, max_height=512)
    seva_sequence = fields.Integer(string='Order', default=1)
    seva_visible = fields.Boolean(string='Visible', default=True)
