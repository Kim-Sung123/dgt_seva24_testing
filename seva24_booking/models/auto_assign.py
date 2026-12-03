from odoo import fields, models

# Booking statuses in which a vendor is busy with a booking.
ACTIVE_VENDOR_STATES = ('vendor_assigned', 'technician_assigned', 'on_the_way',
                        'arrived', 'in_progress')


class SevaAutoAssignSetting(models.Model):
    """Engine switch and rules (guide p39-41: Auto-Assignment Status, Engine Rule & Tuning)."""
    _name = 'seva24.auto.assign.setting'
    _description = 'Seva24 Auto-Assignment Settings'

    name = fields.Char(default='Auto-Assignment', readonly=True)
    assignment_mode = fields.Selection([
        ('round_robin', 'Take turns (vendor 1, then vendor 2, then vendor 3 ...)'),
        ('priority', 'Priority rank (always the first vendor that fits)'),
    ], string='How to choose the vendor', default='round_robin', required=True)
    turn_counter = fields.Integer(default=0, readonly=True)
    enabled = fields.Boolean(
        string='Auto-Assignment Status',
        help="When on, a booking gets a vendor automatically as soon as it is confirmed.")
    check_capacity = fields.Boolean(
        string='Check Vendor Concurrency Limits', default=True,
        help="Skip vendors that already have their maximum number of active bookings.")
    require_technician = fields.Boolean(
        string='Require vendor to have technicians', default=True,
        help="Skip vendors that have no technician yet, because nobody could be assigned.")

    def _get(self):
        return self.search([], limit=1) or self.create({})


class SevaAutoAssignVendor(models.Model):
    """Priority list of vendors for auto-assignment (guide p40)."""
    _name = 'seva24.auto.assign.vendor'
    _description = 'Seva24 Auto-Assignment Vendor'
    _order = 'priority_rank, id'

    vendor_id = fields.Many2one(
        'res.partner', string='Vendor', required=True, ondelete='cascade',
        domain=[('is_seva_vendor', '=', True)])
    priority_rank = fields.Integer(
        string='Priority Rank', default=1,
        help="Lower number is tried first. Vendors with the same rank share bookings: "
             "the one with fewer active bookings gets the next one.")
    coverage_mode = fields.Selection([
        ('global', 'Global (All Services)'),
        ('category', 'Category-Based'),
        ('service', 'Service-Based'),
    ], string='Coverage Mode', default='global', required=True)
    category_ids = fields.Many2many(
        'product.category', 'seva24_auto_assign_category_rel', 'rule_id', 'category_id',
        string='Categories')
    product_ids = fields.Many2many(
        'product.product', 'seva24_auto_assign_product_rel', 'rule_id', 'product_id',
        string='Services')
    capacity = fields.Integer(
        string='Capacity', default=10,
        help="Maximum number of active bookings at the same time. 0 means no limit.")
    active = fields.Boolean(default=True)
    last_turn = fields.Integer(
        string='Last Turn', default=0, readonly=True,
        help="Counts the turns of the engine. The vendor with the oldest turn goes next.")

    _vendor_unique = models.Constraint(
        'UNIQUE(vendor_id)', 'This vendor is already in the auto-assignment list.')

    def _covers(self, order):
        """True if this vendor covers every service line of the booking."""
        self.ensure_one()
        if self.coverage_mode == 'global':
            return True
        products = order.order_line.filtered(
            lambda l: not l.display_type and l.product_id).mapped('product_id')
        if not products:
            return False
        if self.coverage_mode == 'service':
            return all(p in self.product_ids for p in products)
        categories = self.env['product.category'].search(
            [('id', 'child_of', self.category_ids.ids)])
        return all(p.categ_id in categories for p in products)

    def _active_load(self):
        self.ensure_one()
        return self.env['sale.order'].sudo().search_count([
            ('is_booking', '=', True),
            ('vendor_id', '=', self.vendor_id.id),
            ('booking_state', 'in', ACTIVE_VENDOR_STATES),
        ])

    def _pick_vendor(self, order, setting):
        """Return the best vendor (res.partner) for the booking, or an empty recordset."""
        candidates = []
        for rule in self.search([]):
            vendor = rule.vendor_id
            if not vendor.active:
                continue
            if setting.require_technician and not vendor.technician_ids:
                continue
            if not rule._covers(order):
                continue
            load = rule._active_load()
            if setting.check_capacity and rule.capacity and load >= rule.capacity:
                continue
            candidates.append((rule, load))
        if not candidates:
            return self.env['res.partner']
        if setting.assignment_mode == 'round_robin':
            # The vendor who waited longest goes next (never-used vendors first).
            rule, _load = min(
                candidates, key=lambda c: (c[0].last_turn, c[0].priority_rank, c[0].id))
            setting.turn_counter += 1
            rule.last_turn = setting.turn_counter
        else:
            rule, _load = min(
                candidates, key=lambda c: (c[0].priority_rank, c[1], c[0].id))
        return rule.vendor_id
