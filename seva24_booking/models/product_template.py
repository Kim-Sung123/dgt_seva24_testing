from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # Seva24 "Products & Services" fields (guide p26)
    seva_name_km = fields.Char(string='Name (Khmer)')
    seva_description_km = fields.Text(string='Description (KM)')
    seva_duration_min = fields.Integer(string='Est. Duration (min)')
    seva_technicians_needed = fields.Integer(string='Technicians Needed', default=1)
    seva_visible = fields.Boolean(string='Visible', default=True)
