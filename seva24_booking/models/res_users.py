from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    seva_vendor_id = fields.Many2one(
        'res.partner', string='Vendor (Technician of)', domain=[('is_seva_vendor', '=', True)],
        help="The vendor this technician works for.")
    seva_staff_vendor_id = fields.Many2one(
        'res.partner', string='Vendor (Staff of)', domain=[('is_seva_vendor', '=', True)],
        help="The vendor this Vendor Admin / Vendor Operator works for. "
             "These users only see the bookings of their own vendor.")

    def _seva_add_groups(self):
        """Users linked to a vendor get the matching Seva24 role."""
        # The groups field is group_ids in newer Odoo and groups_id in older ones.
        field = 'group_ids' if 'group_ids' in self._fields else 'groups_id'
        technician = self.env.ref('seva24_booking.group_seva24_technician')
        staff = self.env.ref('seva24_booking.group_seva24_vendor')
        self.filtered('seva_vendor_id').sudo().write({field: [(4, technician.id)]})
        self.filtered('seva_staff_vendor_id').sudo().write({field: [(4, staff.id)]})

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._seva_add_groups()
        return users

    def write(self, vals):
        res = super().write(vals)
        if vals.get('seva_vendor_id') or vals.get('seva_staff_vendor_id'):
            self._seva_add_groups()
        return res
