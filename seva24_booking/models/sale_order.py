import urllib.parse
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Statuses from the Seva24 user guide: admin status bar (p19) and status table (p64).
BOOKING_STATES = [
    ('booked', 'Booked'),
    ('confirmed', 'Confirmed'),
    ('vendor_assigned', 'Vendor Assigned'),
    ('technician_assigned', 'Member Assigned'),
    ('on_the_way', 'On the Way'),
    ('arrived', 'Arrived'),
    ('in_progress', 'In Progress'),
    ('completed', 'Completed'),
    ('paid', 'Paid'),
    ('cancelled', 'Cancelled'),
]

# Staff can cancel until the technician is on the way (assumption, to confirm).
CANCELLABLE_STATES = ('booked', 'confirmed', 'vendor_assigned', 'technician_assigned')
# The date and time can no longer change once work has started.
LOCKED_FOR_RESCHEDULE = ('in_progress', 'completed', 'paid', 'cancelled')
# Guide p10: customers must cancel at least 24 hours before the booking.
CUSTOMER_CANCEL_HOURS = 24
# Booking status -> job card status.
JOB_CARD_STATE = {
    'technician_assigned': 'todo',
    'on_the_way': 'on_the_way',
    'arrived': 'arrived',
    'in_progress': 'in_progress',
    'completed': 'completed',
    'cancelled': 'cancelled',
}


# Quotation status shown on Billing > Quotations (guide p30).
QUOTATION_STATES = [
    ('draft', 'Draft'),
    ('issued', 'Issued'),
    ('cancelled', 'Cancelled'),
]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    is_booking = fields.Boolean(string='Seva24 Booking', copy=False, tracking=True)
    booking_ref = fields.Char(string='Booking ID', copy=False, readonly=True, index=True)
    booking_state = fields.Selection(
        BOOKING_STATES, string='Booking Status', default='booked',
        copy=False, tracking=True, index=True)
    is_instant = fields.Boolean(string='Instant Booking', copy=False)
    scheduled_datetime = fields.Datetime(string='Scheduled For', copy=False, tracking=True)
    vendor_id = fields.Many2one(
        'res.partner', string='Vendor', copy=False, tracking=True,
        domain=[('is_seva_vendor', '=', True)])
    technician_ids = fields.Many2many(
        'res.users', 'seva24_booking_technician_rel', 'order_id', 'user_id',
        string='Assigned Members', copy=False)
    cancel_reason = fields.Text(string='Cancel Reason', copy=False, tracking=True)

    # Customer information (guide p19)
    customer_phone = fields.Char(related='partner_id.phone', string='Customer Phone')
    service_address = fields.Text(string='Service Address')
    maps_url = fields.Char(string='Google Maps', compute='_compute_maps_url')
    customer_note = fields.Text(string='Customer Note (visible to client)')
    internal_note = fields.Text(string='Internal Note (staff only)')
    customer_media_ids = fields.Many2many(
        'ir.attachment', 'seva24_booking_media_rel', 'order_id', 'attachment_id',
        string='Customer Uploaded Media')

    # Billing (guide p30): every booking has one quotation, e.g. QT/GEN/2026/000051
    quotation_ref = fields.Char(string='Quotation #', copy=False, index=True, readonly=True)
    quotation_state = fields.Selection(
        QUOTATION_STATES, string='Quotation Status', default='draft',
        copy=False, tracking=True)

    history_ids = fields.One2many('seva24.booking.history', 'order_id', string='Booking History')
    job_card_ids = fields.One2many('seva24.job.card', 'order_id', string='Job Cards')
    job_card_count = fields.Integer(compute='_compute_job_card_count')

    # ------------------------------------------------------------------
    # Computes and onchange
    # ------------------------------------------------------------------
    @api.depends('service_address')
    def _compute_maps_url(self):
        for order in self:
            if order.service_address:
                order.maps_url = 'https://www.google.com/maps/search/?api=1&query=' + \
                    urllib.parse.quote(order.service_address.replace('\n', ' '))
            else:
                order.maps_url = False

    @api.depends('job_card_ids')
    def _compute_job_card_count(self):
        for order in self:
            order.job_card_count = len(order.job_card_ids)

    @api.onchange('is_instant')
    def _onchange_is_instant(self):
        if self.is_instant:
            self.scheduled_datetime = fields.Datetime.now()

    @api.onchange('partner_id')
    def _onchange_partner_seva_address(self):
        if self.is_booking and self.partner_id and not self.service_address:
            address = self.partner_id._display_address(without_company=True) or ''
            self.service_address = address.replace('\n\n', '\n').strip()

    # ------------------------------------------------------------------
    # Create and write
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._assign_booking_refs()
        orders.filtered('is_booking')._log_history()
        return orders

    def write(self, vals):
        if 'scheduled_datetime' in vals:
            for order in self:
                if order.is_booking and order.booking_state in LOCKED_FOR_RESCHEDULE:
                    raise UserError(_(
                        "Booking %s cannot be rescheduled once the work has started "
                        "or the booking is finished or cancelled.", order.booking_ref))
        res = super().write(vals)
        if 'scheduled_datetime' in vals:
            self.mapped('job_card_ids').write({'scheduled_datetime': vals['scheduled_datetime']})
        if 'booking_state' in vals:
            self.filtered('is_booking')._log_history()
        if vals.get('is_booking'):
            self._assign_booking_refs()
            self.filtered(lambda o: o.is_booking and not o.history_ids)._log_history()
        return res

    def _assign_booking_refs(self):
        """Booking ID looks like SB/GEN/2026/000024 (guide p19)."""
        sequence = self.env['ir.sequence']
        year = fields.Date.today().year
        for order in self.filtered(lambda o: o.is_booking and not o.booking_ref):
            number = sequence.next_by_code('seva24.booking.number') or '000000'
            order.booking_ref = 'SB/GEN/%s/%s' % (year, number)
        # The quotation number is separate from the booking number (guide p30).
        for order in self.filtered(lambda o: o.is_booking and not o.quotation_ref):
            number = sequence.next_by_code('seva24.quotation.number') or '000000'
            order.quotation_ref = 'QT/GEN/%s/%s' % (year, number)

    @api.model
    def _backfill_quotation_refs(self):
        """Give a quotation number to bookings made before Billing existed."""
        self.sudo().search([('is_booking', '=', True), ('quotation_ref', '=', False)]
                           )._assign_booking_refs()

    def _log_history(self, note=False):
        history = self.env['seva24.booking.history']
        for order in self:
            history.create({
                'order_id': order.id,
                'state': order.booking_state,
                'user_id': self.env.uid,
                'note': note or False,
            })

    # ------------------------------------------------------------------
    # Status flow
    # ------------------------------------------------------------------
    def _booking_move(self, allowed_from, new_state):
        """Move bookings to new_state, only if they are in one of allowed_from."""
        for order in self:
            if not order.is_booking:
                raise UserError(_("%s is not a Seva24 booking.", order.name))
            if order.booking_state not in allowed_from:
                current = dict(BOOKING_STATES)[order.booking_state]
                raise UserError(_(
                    "Booking %(ref)s is '%(current)s', so this step is not allowed now.",
                    ref=order.booking_ref, current=current))
        self.write({'booking_state': new_state})
        if new_state in JOB_CARD_STATE:
            self.mapped('job_card_ids').sudo().write({'state': JOB_CARD_STATE[new_state]})
        if new_state == 'cancelled':
            self.write({'quotation_state': 'cancelled'})
        if new_state == 'completed':
            self._create_booking_invoice()

    # ------------------------------------------------------------------
    # Billing: quotation and invoice (guide p30-32)
    # ------------------------------------------------------------------
    def _create_booking_invoice(self):
        """When the work is completed, make and post the customer invoice.

        An invoice problem (for example no accounting setup) must never stop
        the technician from completing the job, so it is written in the
        booking history for staff to fix instead.
        """
        for order in self.filtered('is_booking').sudo():
            if order.invoice_ids.filtered(lambda m: m.state != 'cancel'):
                continue
            if not order.order_line.filtered(lambda l: not l.display_type):
                continue
            try:
                with self.env.cr.savepoint():
                    if order.state in ('draft', 'sent'):
                        order.action_confirm()
                    invoice = order._create_invoices()
                    invoice.action_post()
            except Exception as error:  # noqa: BLE001 - never block the technician
                reason = error.args[0] if error.args else error
                order._log_history(note=_("Invoice was not created: %s", reason))
            else:
                order._log_history(note=_("Invoice %s created.", invoice.name))

    def action_issue_quotation(self):
        for order in self:
            if order.quotation_state != 'draft':
                raise UserError(_("Only a draft quotation can be issued."))
        self.write({'quotation_state': 'issued'})

    def action_open_booking(self):
        """'Go to Booking details' link on the quotation screen (guide p32)."""
        self.ensure_one()
        form = self.env.ref('seva24_booking.view_seva24_booking_form')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Booking Detail'),
            'res_model': 'sale.order',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(form.id, 'form')],
        }

    def action_booking_confirm(self):
        """Booked -> Confirmed (Admin or Operator). Auto-assigns a vendor if the engine is on."""
        self._check_ready_to_confirm()
        self._booking_move(('booked',), 'confirmed')
        if self.env['seva24.auto.assign.setting'].sudo()._get().enabled:
            self._auto_assign_vendor()

    def _check_ready_to_confirm(self):
        """A booking needs a service and a date before staff can confirm it."""
        for order in self.filtered(lambda o: o.is_booking and o.booking_state == 'booked'):
            services = order.order_line.filtered(
                lambda l: not l.display_type and l.product_id and l.product_uom_qty > 0)
            if not services:
                raise UserError(_(
                    "Booking %s has no service. Add at least one product or service "
                    "in Quotation Details before you confirm.", order.booking_ref or order.name))
            if not order.scheduled_datetime:
                raise UserError(_(
                    "Booking %s has no date and time. Fill in 'Scheduled For' before "
                    "you confirm.", order.booking_ref or order.name))

    def _auto_assign_vendor(self):
        """Give each confirmed booking the best vendor from the auto-assignment list.

        If no vendor fits, the booking stays Confirmed and a note is written in the
        history so staff can assign a vendor by hand.
        """
        setting = self.env['seva24.auto.assign.setting'].sudo()._get()
        rules = self.env['seva24.auto.assign.vendor'].sudo()
        for order in self.filtered(lambda o: o.booking_state == 'confirmed' and not o.vendor_id):
            vendor = rules._pick_vendor(order, setting)
            if vendor:
                order.vendor_id = vendor
                order._booking_move(('confirmed',), 'vendor_assigned')
                order._log_history(note=_('Vendor auto-assigned: %s', vendor.display_name))
            else:
                order._log_history(note=_('No vendor matched. Assign a vendor by hand.'))

    def action_auto_assign_vendor(self):
        """Button for staff: run the auto-assignment engine for this booking now."""
        self._auto_assign_vendor()
        for order in self:
            if not order.vendor_id:
                raise UserError(_(
                    "No vendor in the auto-assignment list fits booking %s. "
                    "Choose a vendor by hand.", order.booking_ref))

    def action_assign_vendor(self):
        """Confirmed -> Vendor Assigned (Admin or Operator)."""
        for order in self:
            if not order.vendor_id:
                raise UserError(_("Choose a vendor first."))
        self._booking_move(('confirmed',), 'vendor_assigned')

    def action_assign_technicians(self):
        """Vendor Assigned -> Member Assigned. The job card is created here."""
        for order in self:
            if not order.technician_ids:
                raise UserError(_("Choose at least one member (technician) first."))
        self._booking_move(('vendor_assigned',), 'technician_assigned')
        self._create_job_card()

    def action_on_the_way(self):
        self._booking_move(('technician_assigned',), 'on_the_way')

    def action_arrived(self):
        self._booking_move(('on_the_way',), 'arrived')

    def action_start_work(self):
        self._booking_move(('technician_assigned', 'on_the_way', 'arrived'), 'in_progress')

    def action_complete_work(self):
        self._booking_move(('in_progress',), 'completed')

    def action_mark_paid(self):
        """Completed -> Paid. In Seva24 this happens when the customer pays."""
        self._booking_move(('completed',), 'paid')

    def action_cancel_booking(self):
        """Staff cancel. A reason is required."""
        for order in self:
            if not (order.cancel_reason or '').strip():
                raise UserError(_("Write the cancel reason first."))
        self._booking_move(CANCELLABLE_STATES, 'cancelled')

    # ------------------------------------------------------------------
    # Job card
    # ------------------------------------------------------------------
    def _create_job_card(self):
        JobCard = self.env['seva24.job.card'].sudo()
        for order in self.filtered(lambda o: not o.job_card_ids):
            tasks = [(0, 0, {
                'name': line.product_id.display_name or line.name,
                'quantity': line.product_uom_qty,
            }) for line in order.order_line if not line.display_type]
            JobCard.create({
                'order_id': order.id,
                'partner_id': order.partner_id.id,
                'customer_phone': order.customer_phone,
                'service_name': ', '.join(
                    line.product_id.display_name or line.name
                    for line in order.order_line if not line.display_type),
                'scheduled_datetime': order.scheduled_datetime,
                'address': order.service_address,
                'vendor_id': order.vendor_id.id,
                'technician_ids': [(6, 0, order.technician_ids.ids)],
                'task_ids': tasks,
                'state': 'todo',
            })

    def action_open_job_card(self):
        """Open the job card of this booking.

        One job card  -> open its detail (form) directly.
        More than one -> open the list so the user can pick one.
        """
        self.ensure_one()
        cards = self.env['seva24.job.card'].search([('order_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Job Card'),
            'res_model': 'seva24.job.card',
            'context': {'default_order_id': self.id},
        }
        if len(cards) == 1:
            action.update({'view_mode': 'form', 'res_id': cards.id})
        else:
            action.update({'view_mode': 'list,form',
                           'domain': [('order_id', '=', self.id)]})
        return action

    # ------------------------------------------------------------------
    # Reschedule and cancel dialogs (guide p22)
    # ------------------------------------------------------------------
    def action_open_reschedule(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reschedule Booking'),
            'res_model': 'seva24.reschedule.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id,
                        'default_new_datetime': self.scheduled_datetime},
        }

    def action_open_cancel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cancel Booking'),
            'res_model': 'seva24.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    # ------------------------------------------------------------------
    # Customer cancel (for the mobile app API later)
    # ------------------------------------------------------------------
    def _check_customer_cancel_window(self):
        now = fields.Datetime.now()
        for order in self:
            if order.scheduled_datetime and \
                    order.scheduled_datetime - now < timedelta(hours=CUSTOMER_CANCEL_HOURS):
                raise UserError(_(
                    "Bookings cannot be cancelled within %s hours of the scheduled time.",
                    CUSTOMER_CANCEL_HOURS))

    def customer_cancel(self, reason):
        """Customer cancel from the app: needs a reason and 24 hours notice."""
        self._check_customer_cancel_window()
        self.write({'cancel_reason': reason})
        self.action_cancel_booking()
