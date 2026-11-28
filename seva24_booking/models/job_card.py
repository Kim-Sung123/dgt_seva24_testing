from odoo import _, api, fields, models
from odoo.exceptions import UserError

JOB_CARD_STATES = [
    ('todo', 'To Do'),
    ('on_the_way', 'On the Way'),
    ('arrived', 'Arrived'),
    ('in_progress', 'In Progress'),
    ('completed', 'Completed'),
    ('cancelled', 'Cancelled'),
]


class SevaJobCard(models.Model):
    _name = 'seva24.job.card'
    _description = 'Seva24 Job Card'
    _inherit = ['mail.thread']
    _order = 'scheduled_datetime desc, id desc'

    name = fields.Char(string='Job Card', readonly=True, copy=False, default='New')
    order_id = fields.Many2one(
        'sale.order', string='Booking', required=True, ondelete='cascade', index=True)
    booking_ref = fields.Char(related='order_id.booking_ref', string='Booking ID')
    partner_id = fields.Many2one('res.partner', string='Customer')
    customer_phone = fields.Char(string='Phone')
    service_name = fields.Char(string='Service')
    scheduled_datetime = fields.Datetime(string='Schedule Date')
    address = fields.Text(string='Address')
    vendor_id = fields.Many2one('res.partner', string='Vendor')
    technician_ids = fields.Many2many(
        'res.users', 'seva24_job_card_technician_rel', 'job_card_id', 'user_id',
        string='Assignee')
    state = fields.Selection(JOB_CARD_STATES, string='Status', default='todo',
                             tracking=True, index=True)
    task_ids = fields.One2many('seva24.job.card.task', 'job_card_id',
                               string='Tasks / Items to Perform')
    photo_before_ids = fields.Many2many(
        'ir.attachment', 'seva24_job_card_before_rel', 'job_card_id', 'attachment_id',
        string='Photos Before')
    photo_after_ids = fields.Many2many(
        'ir.attachment', 'seva24_job_card_after_rel', 'job_card_id', 'attachment_id',
        string='Photos After')
    summary = fields.Text(string='Job Summary')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
                vendor = self.env['res.partner'].browse(vals.get('vendor_id'))
                vals['name'] = self._next_name(vendor)
        return super().create(vals_list)

    # Numbers look like JC/GPT/2026/000029 (guide p23).
    def _next_name(self, vendor):
        number = self.env['ir.sequence'].next_by_code('seva24.job.card.number') or '000000'
        return 'JC/%s/%s/%s' % (vendor.vendor_code or 'GEN', fields.Date.today().year, number)

    def _check_actor(self):
        """Only the assigned technicians (or staff) may move a job card."""
        if self.env.su or self.env.user.has_group('seva24_booking.group_seva24_operator'):
            return
        for card in self:
            if self.env.user not in card.technician_ids:
                raise UserError(_("Only the assigned technicians can update this job card."))

    def _move_booking(self, method):
        self._check_actor()
        for card in self:
            getattr(card.order_id.sudo(), method)()

    def action_on_the_way(self):
        self._move_booking('action_on_the_way')

    def action_arrived(self):
        self._move_booking('action_arrived')

    def action_start_job(self):
        self._move_booking('action_start_work')

    def action_complete_job(self):
        self._move_booking('action_complete_work')


class SevaJobCardTask(models.Model):
    _name = 'seva24.job.card.task'
    _description = 'Seva24 Job Card Task'
    _order = 'id'

    job_card_id = fields.Many2one('seva24.job.card', required=True, ondelete='cascade')
    name = fields.Char(string='Item / Work Task', required=True)
    quantity = fields.Float(string='Quantity', default=1.0)
