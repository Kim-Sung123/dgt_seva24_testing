from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    seva_vendor_id = fields.Many2one(
        'res.partner', string='Vendor (Seva24)', domain=[('is_seva_vendor', '=', True)],
        help="The vendor this technician works for.")

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        # A user created under a vendor becomes a Seva24 technician.
        technicians = users.filtered('seva_vendor_id')
        if technicians:
            group = self.env.ref('seva24_booking.group_seva24_technician')
            # The groups field is group_ids in newer Odoo and groups_id in older ones.
            field = 'group_ids' if 'group_ids' in self._fields else 'groups_id'
            technicians.sudo().write({field: [(4, group.id)]})
        return users
